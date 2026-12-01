"""Check ERA5 precipitation against ANA rain gauges for one catchment (D003, D014).

Usage (inside the project env):
    python tools/pilot/forcing_check.py CATCHMENT_TIF OUT_NAME YEAR CODE [CODE ...]

CATCHMENT_TIF  label raster (value > 0 = catchment), e.g. runs/<gauge run>/gauge_catchment.tif
CODE           ANA rain-gauge codes; daily series read from
               data/raw/ana/HidroSerieChuva_<CODE>_<YEAR>-01-01_<YEAR>-12-31.json

ANA conventional gauges are read once a day at 07:00 local time (UTC-3). Two
attributions of the 24 h total are tested: the 24 h ending at 07:00 of the
recorded day ("ending"), and the 24 h starting at 07:00 of the recorded day
("starting"). The one with the higher daily correlation is reported as the
working convention; both are kept in the summary.

Catchment rainfall from gauges uses Thiessen (nearest-gauge) weights over the
catchment cells. Missing gauge days are excluded, never zero. Gauge data with
consistency level 1 are raw (not consisted by ANA) and are reported as such.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "pilot"))
import discharge_pilot as dp  # noqa: E402

from rainfall_runoff.forcing.accumulation import deaccumulate  # noqa: E402
from rainfall_runoff.forcing.weights import area_weights  # noqa: E402

READ_HOUR_UTC = 10  # 07:00 local (UTC-3)


def gauge_daily(code: str, year: int) -> tuple[dict[str, float], list[int]]:
    f = ROOT / "data/raw/ana" / f"HidroSerieChuva_{code}_{year}-01-01_{year}-12-31.json"
    best: dict[str, tuple[int, dict[str, Any]]] = {}
    for rec in json.loads(f.read_text())["items"] or []:
        m = rec["Data_Hora_Dado"][:7]
        lv = int(rec["Nivel_Consistencia"])
        if m not in best or lv > best[m][0]:
            best[m] = (lv, rec)
    out: dict[str, float] = {}
    for m, (_, rec) in best.items():
        for d in range(1, 32):
            v = rec.get(f"Chuva_{d:02d}")
            if v not in (None, ""):
                out[f"{m}-{d:02d}"] = float(v)
    return dict(sorted(out.items())), sorted({lv for lv, _ in best.values()})


def era5_hourly_tp(year: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    vt, arr, lat, lon = dp.read_var("tp")
    t0 = np.datetime64(f"{year - 1}-12-31T00", "ns")
    t1 = np.datetime64(f"{year + 1}-01-01T23", "ns")
    sel = (vt > t0) & (vt <= t1)
    vt, arr = vt[sel], arr[sel]
    res = deaccumulate(vt - np.timedelta64(1, "h"), vt, arr)
    if np.any(res.flag != 0):
        raise SystemExit("de-accumulation flags present")
    mm = np.clip(res.depth * 1000.0, 0.0, None)  # rounding-level negatives only
    return vt, mm, lat, lon


def to_days(ends: np.ndarray, hourly: np.ndarray, days: list[str], shift_h: int) -> np.ndarray:
    """Sum of hourly values over the 24 h window ending at day 07:00 local + shift_h."""
    out = np.full((len(days),) + hourly.shape[1:], np.nan)
    for i, d in enumerate(days):
        end = np.datetime64(d, "h") + np.timedelta64(READ_HOUR_UTC + shift_h, "h")
        sel = (ends > end - np.timedelta64(24, "h")) & (ends <= end)
        if sel.sum() == 24:
            out[i] = hourly[sel].sum(axis=0)
    return out


def main(argv: list[str]) -> int:
    cat_tif, out_name, year, codes = argv[0], argv[1], int(argv[2]), argv[3:]
    out = ROOT / "runs" / out_name
    out.mkdir(parents=True, exist_ok=True)
    inv = {
        s["codigoestacao"]: s
        for s in json.loads((ROOT / "data/raw/ana/inventory_RJ.json").read_text())["items"]
    }
    with rasterio.open(cat_tif) as src:
        lab = (src.read(1) > 0).astype(np.int16)
        tr, crs = src.transform, src.crs
    ends, tp, lat, lon = era5_hourly_tp(year)
    w = area_weights(lab, tuple(tr)[:6], str(crs), lat, lon, [1])[0]
    p_cat = np.einsum("tij,ij->t", tp, w)

    series, levels = {}, {}
    for c in codes:
        series[c], levels[c] = gauge_daily(c, year)
    days = sorted(set.intersection(*(set(s) for s in series.values())))
    days = [d for d in days if d.startswith(str(year))]
    g = np.array([[series[c][d] for c in codes] for d in days])  # (D, G)

    # Thiessen weights over catchment cells
    fw = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    gxy = np.array(
        [fw.transform(float(inv[c]["Longitude"]), float(inv[c]["Latitude"])) for c in codes]
    )
    rows, cols = np.nonzero(lab)
    x = tr.a * (cols + 0.5) + tr.c
    y = tr.e * (rows + 0.5) + tr.f
    near = np.argmin((x[:, None] - gxy[None, :, 0]) ** 2 + (y[:, None] - gxy[None, :, 1]) ** 2, 1)
    th = np.bincount(near, minlength=len(codes)) / near.size
    g_cat = g @ th

    # ERA5 at each gauge's grid cell
    gi = [int(np.argmin(np.abs(lat - float(inv[c]["Latitude"])))) for c in codes]
    gj = [int(np.argmin(np.abs(lon - float(inv[c]["Longitude"])))) for c in codes]
    tp_g = tp[:, gi, gj]  # (T, G)

    conv: dict[str, Any] = {}
    for name, shift in (("ending", 0), ("starting", 24)):
        e_cat = to_days(ends, p_cat, days, shift)
        ok = ~np.isnan(e_cat)
        conv[name] = {
            "days": int(ok.sum()),
            "r_daily_catchment": float(np.corrcoef(e_cat[ok], g_cat[ok])[0, 1]),
            "e_cat": e_cat,
            "ok": ok,
            "shift": shift,
        }
    use = max(conv, key=lambda k: conv[k]["r_daily_catchment"])
    ok, e_cat, shift = conv[use]["ok"], conv[use]["e_cat"], conv[use]["shift"]
    e_g = to_days(ends, tp_g, days, shift)

    def wet_stats(v: np.ndarray) -> dict[str, float]:
        return {
            "total_mm": float(v.sum()),
            "wet_days_ge1mm": int((v >= 1).sum()),
            "p95_wet_mm": float(np.percentile(v[v >= 1], 95)) if (v >= 1).any() else 0.0,
            "max_mm": float(v.max()),
        }

    per_gauge = {}
    for k, c in enumerate(codes):
        okg = ok & ~np.isnan(e_g[:, k])
        per_gauge[c] = {
            "name": inv[c]["Estacao_Nome"],
            "altitude_m": float(inv[c]["Altitude"]) if inv[c].get("Altitude") else None,
            "operator": inv[c]["Operadora_Sigla"],
            "consistency_levels": levels[c],
            "thiessen_weight": float(th[k]),
            "gauge": wet_stats(g[okg, k]),
            "era5_cell": wet_stats(e_g[okg, k]),
            "r_daily": float(np.corrcoef(g[okg, k], e_g[okg, k])[0, 1]),
        }
    summary: dict[str, Any] = {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "catchment": str(cat_tif),
        "year": year,
        "convention_tested": {
            k: {"days": v["days"], "r": v["r_daily_catchment"]} for k, v in conv.items()
        },
        "convention_used": use,
        "days_compared": int(ok.sum()),
        "catchment_gauges_thiessen": wet_stats(g_cat[ok]),
        "catchment_era5": wet_stats(e_cat[ok]),
        "ratio_era5_to_gauges": float(e_cat[ok].sum() / g_cat[ok].sum()),
        "r_daily_catchment": conv[use]["r_daily_catchment"],
        "per_gauge": per_gauge,
        "note": "ANA consistency level 1 = raw data, not consisted.",
    }
    with open(out / "daily_rain.csv", "w", encoding="utf-8") as fh:
        fh.write("gauge_day," + ",".join(codes) + ",gauges_thiessen,era5_catchment\n")
        for i, d in enumerate(days):
            if ok[i]:
                fh.write(
                    d
                    + ","
                    + ",".join(f"{v:.1f}" for v in g[i])
                    + f",{g_cat[i]:.2f},{e_cat[i]:.2f}\n"
                )
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), "utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_gauge"}, indent=1))
    for c, v in per_gauge.items():
        print(
            c,
            v["name"],
            v["altitude_m"],
            "w",
            round(v["thiessen_weight"], 2),
            "gauge",
            round(v["gauge"]["total_mm"]),
            "era5",
            round(v["era5_cell"]["total_mm"]),
            "r",
            round(v["r_daily"], 2),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
