"""Compare ERA5 hourly precipitation with INEA telemetric rain gauges (D003, D016).

Usage (inside the project env):
    python tools/pilot/inea_rain_check.py OUT_NAME START_DAY END_DAY CATCHMENT_TIF [...]

  hourly gauge series: data/processed/inea_rain_hourly_v2/<station>.csv
      (tools/audit/inea_telemetry_rain.py; INEA corrected rain, UTC hour ending)
  coordinates: INEA inventory 2026 (active and deactivated sheets)
  CATCHMENT_TIF: label rasters (value > 0) for catchment-mean comparisons, e.g.
      runs/inea_cedae_2023/gauge_catchment.tif

Comparisons, all on UTC days with 24 complete gauge hours (missing never zero):
 * per gauge: gauge vs the ERA5 cell containing it (nearest 0.25 deg centre);
 * per catchment: gauge Thiessen mean vs ERA5 area-weighted mean. Thiessen weights are
   recomputed for each day from the gauges available that day (gauges within 15 km of the
   catchment); a day needs at least one gauge inside the catchment.
Statistics: totals and ratio ERA5/gauge, daily Pearson r, wet days (>= 1 mm), 95th percentile
of wet days, daily maximum, and monthly totals.
"""

from __future__ import annotations

import json
import sys
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
import rasterio
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "pilot"))
import discharge_pilot as dp  # noqa: E402

from rainfall_runoff.forcing.accumulation import deaccumulate  # noqa: E402
from rainfall_runoff.forcing.weights import area_weights  # noqa: E402

RAIN_DIR = ROOT / "data/processed/inea_rain_hourly_v2"
INVENTORY = ROOT / "data/raw/inea/Informações Estações/InventarioINEA2026.xlsx"
NEAR_KM = 15.0


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return "".join(ch for ch in s if ch.isalnum())


def inventory() -> dict[str, tuple[float, float]]:
    wb = openpyxl.load_workbook(INVENTORY, read_only=True, data_only=True)
    out: dict[str, tuple[float, float]] = {}
    for ws in wb.worksheets:
        hdr: list[str] | None = None
        for r in ws.iter_rows(values_only=True):
            if hdr is None:
                if r and "Nome das estações" in r:
                    hdr = [str(x) for x in r]
                continue
            d = dict(zip(hdr, r, strict=False))
            name, la, lo = d.get("Nome das estações"), d.get("Latitude"), d.get("Longitude")
            if isinstance(name, str) and isinstance(la, float) and isinstance(lo, float):
                out.setdefault(norm(name), (la, lo))
    return out


def read_gauge(f: Path) -> dict[str, float]:
    out = {}
    for line in f.read_text("utf-8").splitlines()[1:]:
        t, c = line.split(",")[:2]
        if c != "":
            out[t] = float(c)
    return out


def daily(hours: np.ndarray, values: np.ndarray, days: np.ndarray) -> np.ndarray:
    """UTC-day totals from hour-ending values; NaN unless all 24 hours are finite."""
    day = (hours - np.timedelta64(1, "h")).astype("datetime64[D]")
    out = np.full((days.size,) + values.shape[1:], np.nan)
    pos = np.searchsorted(days, day)
    ok = (pos < days.size) & (days[np.minimum(pos, days.size - 1)] == day)
    for i in range(days.size):
        sel = ok & (pos == i)
        if sel.sum() == 24:
            out[i] = values[sel].sum(axis=0)  # NaN propagates
    return out


def stats(g: np.ndarray, e: np.ndarray) -> dict[str, Any]:
    def one(v: np.ndarray) -> dict[str, float]:
        wet = v[v >= 1]
        return {
            "total_mm": float(v.sum()),
            "wet_days_ge1mm": int(wet.size),
            "p95_wet_mm": float(np.percentile(wet, 95)) if wet.size else 0.0,
            "max_mm": float(v.max()) if v.size else 0.0,
        }

    return {
        "days": int(g.size),
        "gauge": one(g),
        "era5": one(e),
        "ratio_era5_to_gauge": float(e.sum() / g.sum()) if g.sum() > 0 else None,
        "r_daily": float(np.corrcoef(g, e)[0, 1]) if g.size > 2 else None,
    }


def main(argv: list[str]) -> int:
    out = ROOT / "runs" / argv[0]
    d0, d1 = np.datetime64(argv[1]), np.datetime64(argv[2])
    cats = [Path(p) for p in argv[3:]]
    out.mkdir(parents=True, exist_ok=True)
    days = np.arange(d0, d1 + np.timedelta64(1, "D"))

    vt, arr, lat, lon = dp.read_var("tp")
    sel = (vt > np.datetime64(d0, "h")) & (vt <= np.datetime64(d1 + np.timedelta64(1, "D"), "h"))
    vt, arr = vt[sel], arr[sel]
    res = deaccumulate(vt - np.timedelta64(1, "h"), vt, arr)
    if np.any(res.flag != 0):
        raise SystemExit("de-accumulation flags present")
    tp = np.clip(res.depth * 1000.0, 0.0, None)
    era5_d = daily(vt.astype("datetime64[h]"), tp, days)  # (D, ny, nx)

    inv = inventory()
    gauges: dict[str, dict[str, Any]] = {}
    unmatched = []
    hours_axis = vt.astype("datetime64[h]")
    for f in sorted(RAIN_DIR.glob("*.csv")):
        s = read_gauge(f)
        if not s:
            continue
        key = norm(f.stem)
        if key not in inv:
            unmatched.append(f.stem)
            continue
        la, lo = inv[key]
        v = np.array([s.get(f"{h}:00", np.nan) for h in hours_axis])
        gauges[f.stem] = {"lat": la, "lon": lo, "daily": daily(hours_axis, v, days)}

    per_gauge: dict[str, Any] = {}
    monthly: dict[str, dict[str, list[float]]] = {}
    months = days.astype("datetime64[M]")
    for name, g in gauges.items():
        i = int(np.argmin(np.abs(lat - g["lat"])))
        j = int(np.argmin(np.abs(lon - g["lon"])))
        e = era5_d[:, i, j]
        ok = np.isfinite(g["daily"]) & np.isfinite(e)
        per_gauge[name] = {
            "lat": g["lat"],
            "lon": g["lon"],
            "era5_cell": [float(lat[i]), float(lon[j])],
        }
        per_gauge[name] |= stats(g["daily"][ok], e[ok])
        monthly[name] = {}
        for m in np.unique(months):
            mm = ok & (months == m)
            monthly[name][str(m)] = [int(mm.sum()), float(g["daily"][mm].sum()), float(e[mm].sum())]

    per_cat: dict[str, Any] = {}
    names = list(gauges)
    for cat in cats:
        with rasterio.open(cat) as src:
            lab = (src.read(1) > 0).astype(np.int16)
            tr, crs = src.transform, src.crs
        w = area_weights(lab, tuple(tr)[:6], str(crs), lat, lon, [1])[0]
        e_cat = np.einsum("dij,ij->d", era5_d, w)
        fw = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        gxy = np.array([fw.transform(gauges[n]["lon"], gauges[n]["lat"]) for n in names])
        rows, cols = np.nonzero(lab)
        x = tr.a * (cols + 0.5) + tr.c
        y = tr.e * (rows + 0.5) + tr.f
        d2 = (x[:, None] - gxy[None, :, 0]) ** 2 + (y[:, None] - gxy[None, :, 1]) ** 2
        dmin_km = np.sqrt(d2.min(axis=0)) / 1000.0
        inside = dmin_km < 0.5 * abs(tr.a) / 1000.0 + 1e-9
        use = np.nonzero(dmin_km <= NEAR_KM)[0]
        gd = np.column_stack([gauges[names[k]]["daily"] for k in use])  # (D, U)
        g_cat = np.full(days.size, np.nan)
        cache: dict[tuple[int, ...], np.ndarray] = {}
        n_used = np.zeros(days.size, int)
        for di in range(days.size):
            av = tuple(int(k) for k in np.nonzero(np.isfinite(gd[di]))[0])
            if not av or not any(inside[use[k]] for k in av) or not np.isfinite(e_cat[di]):
                continue
            if av not in cache:
                near = np.argmin(d2[:, use[list(av)]], axis=1)
                cache[av] = np.bincount(near, minlength=len(av)) / near.size
            g_cat[di] = gd[di, list(av)] @ cache[av]
            n_used[di] = len(av)
        ok = np.isfinite(g_cat)
        full = tuple(range(len(use)))
        if full not in cache:
            near = np.argmin(d2[:, use], axis=1)
            cache[full] = np.bincount(near, minlength=len(use)) / near.size
        per_cat[cat.parent.name] = {
            "catchment": str(cat),
            "area_km2": float(lab.sum() * abs(tr.a * tr.e) / 1e6),
            "gauges_used": {
                names[k]: {
                    "inside": bool(inside[k]),
                    "distance_km": float(dmin_km[k]),
                    "thiessen_weight_all_available": float(cache[full][n]),
                }
                for n, k in enumerate(use)
            },
            "gauges_per_day_median": float(np.median(n_used[ok])) if ok.any() else 0.0,
            **stats(g_cat[ok], e_cat[ok]),
            "monthly": {
                str(m): [
                    int((ok & (months == m)).sum()),
                    float(g_cat[ok & (months == m)].sum()),
                    float(e_cat[ok & (months == m)].sum()),
                ]
                for m in np.unique(months)
            },
        }
        with open(out / f"daily_{cat.parent.name}.csv", "w", encoding="utf-8") as fh:
            fh.write("utc_day,gauges_thiessen_mm,era5_mm,gauges_used\n")
            for di in np.nonzero(ok)[0]:
                fh.write(f"{days[di]},{g_cat[di]:.2f},{e_cat[di]:.2f},{n_used[di]}\n")

    summary = {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "period": [str(d0), str(d1)],
        "note": "UTC days, 24 complete hours; INEA corrected rain; ERA5 cell = nearest centre",
        "unmatched_stations": unmatched,
        "per_catchment": per_cat,
        "per_gauge": per_gauge,
        "monthly_per_gauge_days_gauge_era5": monthly,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), "utf-8")
    for name, v in per_gauge.items():
        if v["days"]:
            print(
                f"{name:26s} days {v['days']:4d} gauge {v['gauge']['total_mm']:7.0f} "
                f"era5 {v['era5']['total_mm']:7.0f} ratio {v['ratio_era5_to_gauge']:.2f} "
                f"r {v['r_daily']:.2f}"
            )
    for name, v in per_cat.items():
        print(
            name,
            {
                k: v[k]
                for k in (
                    "area_km2",
                    "days",
                    "ratio_era5_to_gauge",
                    "r_daily",
                    "gauges_per_day_median",
                )
            },
        )
        print("  gauges", v["gauge"], "\n  era5  ", v["era5"])
    print("unmatched", unmatched)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
