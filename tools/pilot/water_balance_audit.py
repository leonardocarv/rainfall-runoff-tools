"""Annual water-balance audit of observed discharge series (D004, D014, D016).

Usage (inside the project env):
    python tools/pilot/water_balance_audit.py TERRAIN_RUN OUT_NAME [--rain-dir DIR]

For every discharge series (INEA daily CSVs in data/processed/inea_daily_q and ANA
59240000 Parque Ribeira) and every calendar year with ERA5 forcing on disk
(2013-2018, 2023):
 * catchment: pour point = max D8 accumulation within 3 cells of the inventory
   coordinates, traced on TERRAIN_RUN. If the area ratio to the agency area is outside
   0.8-1.25, the cell within 10 cells whose accumulation is closest to the agency area is
   used instead and the series is marked "snapped_by_ref_area"; still-outside ratios are
   flagged. INEA Parque Ribeira (not in the INEA inventory) uses the ANA 59240000 position;
 * P_era5_mm and ET0_mm: mean over the valid days x days in year (>= 360 valid days);
 * Q_mm: mean observed discharge over the days with data x 365 d / delineated area;
   requires >= 330 observed days, otherwise not computed;
 * P_era5_mm and ET0_mm (FAO-56 PM from ERA5) area-weighted over the catchment;
 * P_gauge_mm: ERA5 annual total x (gauge / ERA5) over the UTC days with gauge data
   (INEA telemetric hourly rain, Thiessen re-weighted per day among gauges within 15 km,
   at least one inside; requires >= 200 such days), ONLY for --gauge-years (default 2023):
   the raw INEA telemetry before 2021 has gross errors (annual totals of 10^4-10^5 mm,
   hourly 10^4 mm, near-zero years) and is not used without a quality control. For the
   Parque Ribeira catchment, 2013-2018 gauge rain comes from the ANA conventional gauges
   (runs/rain_check_59240000_<year>, Thiessen, 07:00 convention);
 * indicators: runoff ratio Q/P and the residual (P - Q) / ET0, which approximates
   AE/ET0 plus storage change. Values far outside about 0.4-1.1 are hard to reconcile
   with a humid catchment over a full year and point to forcing, rating-curve or area
   problems. These limits are diagnostic, not acceptance thresholds.
Missing days are excluded, never set to zero. Calendar years; storage carry-over is not
removed.
"""

from __future__ import annotations

import argparse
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
from gauge_comparison import read_ana_daily, upstream_mask  # noqa: E402
from inea_rain_check import daily, inventory, norm, read_gauge  # noqa: E402

from rainfall_runoff.forcing.pet import (  # noqa: E402
    et0_hourly,
    net_radiation_era5,
    saturation_vapour_pressure,
    wind_2m,
)
from rainfall_runoff.forcing.weights import area_weights  # noqa: E402

YEAR_BLOCKS = [(2013, 2018), (2023, 2023)]
NEAR_KM = 15.0


def inea_areas() -> dict[str, float]:
    import openpyxl

    wb = openpyxl.load_workbook(
        ROOT / "data/raw/inea/Informações Estações/InventarioINEA2026.xlsx",
        read_only=True,
        data_only=True,
    )
    out: dict[str, float] = {}
    for ws in wb.worksheets:
        hdr: list[str] | None = None
        for r in ws.iter_rows(values_only=True):
            if hdr is None:
                if r and "Nome das estações" in r:
                    hdr = [str(x) for x in r]
                continue
            d = dict(zip(hdr, r, strict=False))
            n, a = d.get("Nome das estações"), d.get("Área de Drenagem (Km2)")
            if isinstance(n, str) and isinstance(a, (int, float)):
                out.setdefault(norm(n), float(a))
    return out


def forcing_daily(y0: int, y1: int) -> dict[str, Any]:
    try:  # the last day needs the hour ending at 00 UTC of the next year
        fc = dp.hourly_forcing(np.datetime64(f"{y0}-01-01T00"), np.datetime64(f"{y1 + 1}-01-01T00"))
    except (SystemExit, ValueError, IndexError):
        fc = dp.hourly_forcing(np.datetime64(f"{y0}-01-01T00"), np.datetime64(f"{y1}-12-31T23"))
    tp = np.clip(fc["tp"] * 1000.0, 0.0, None)
    ssrd, strd = fc["ssrd"] / 1e6, fc["strd"] / 1e6
    t_c = fc["t2m"] - 273.15
    et0 = et0_hourly(
        t_c,
        saturation_vapour_pressure(fc["d2m"] - 273.15),
        wind_2m(np.hypot(fc["u10"], fc["v10"])),
        net_radiation_era5(ssrd, strd, t_c),
        fc["sp"] / 1000.0,
        ssrd > 0,
    )
    et0 = np.clip(et0, 0.0, None)
    hours = fc["ends"].astype("datetime64[h]")
    days = np.arange(np.datetime64(f"{y0}-01-01"), np.datetime64(f"{y1 + 1}-01-01"))
    return {
        "days": days,
        "hours": hours,
        "tp": daily(hours, tp, days),
        "et0": daily(hours, et0, days),
        "lat": fc["lat"],
        "lon": fc["lon"],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("terrain_run")
    ap.add_argument("out_name")
    ap.add_argument("--rain-dir", type=Path, default=ROOT / "data/processed/inea_rain_hourly_v2")
    ap.add_argument("--gauge-years", type=int, nargs="*", default=[2023])
    a = ap.parse_args(argv)
    out = ROOT / "runs" / a.out_name
    out.mkdir(parents=True, exist_ok=True)

    tdir = ROOT / "data/processed" / a.terrain_run
    with rasterio.open(tdir / "d8_pointer.tif") as src:
        pointer, tr, crs = src.read(1), src.transform, src.crs
    with rasterio.open(tdir / "d8_accum_cells.tif") as src:
        acc = src.read(1)
    to_xy = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    cell_km2 = abs(tr.a * tr.e) / 1e6

    coords = inventory()
    areas = inea_areas()
    series: list[dict[str, Any]] = []
    for f in sorted((ROOT / "data/processed/inea_daily_q").glob("*.csv")):
        k = norm(f.stem)
        if k == norm("Parque Ribeira"):
            pr0 = next(
                s
                for s in json.loads((ROOT / "data/raw/ana/inventory_RJ.json").read_text())["items"]
                if s["codigoestacao"] == "59240000"
            )
            coords[k] = (float(pr0["Latitude"]), float(pr0["Longitude"]))
            areas.setdefault(k, float(pr0["Area_Drenagem"]))
        if k not in coords:
            print("no coordinates:", f.stem)
            continue
        series.append(
            {
                "id": f"INEA {f.stem}",
                "lat": coords[k][0],
                "lon": coords[k][1],
                "ref_area": areas.get(k),
                "q": read_ana_daily([f]),
            }
        )
    ana = json.loads((ROOT / "data/raw/ana/inventory_RJ.json").read_text())["items"]
    pr = next(s for s in ana if s["codigoestacao"] == "59240000")
    series.append(
        {
            "id": "ANA 59240000 Parque Ribeira",
            "lat": float(pr["Latitude"]),
            "lon": float(pr["Longitude"]),
            "ref_area": float(pr["Area_Drenagem"]),
            "q": read_ana_daily(
                sorted((ROOT / "data/raw/ana").glob("HidroSerieVazao_59240000_*.json"))
            ),
        }
    )

    # rain gauges (hourly UTC) and their projected positions
    rg: dict[str, tuple[np.ndarray, dict[str, float]]] = {}
    for f in sorted(a.rain_dir.glob("*.csv")):
        s = read_gauge(f)
        if s and norm(f.stem) in coords:
            la, lo = coords[norm(f.stem)]
            rg[f.stem] = (np.array(to_xy.transform(lo, la)), s)

    blocks = [forcing_daily(y0, y1) for y0, y1 in YEAR_BLOCKS]
    rows: list[dict[str, Any]] = []
    for s in series:
        x, y = to_xy.transform(s["lon"], s["lat"])
        r, c = rasterio.transform.rowcol(tr, x, y)
        win = acc[r - 3 : r + 4, c - 3 : c + 4]
        dr, dc = np.unravel_index(int(np.argmax(win)), win.shape)
        r0, c0 = r - 3 + int(dr), c - 3 + int(dc)
        ratio = float(acc[r0, c0] * cell_km2) / s["ref_area"] if s["ref_area"] else None
        by_ref = False
        if ratio is not None and not (0.8 <= ratio <= 1.25):
            win = acc[r - 10 : r + 11, c - 10 : c + 11] * cell_km2
            dr, dc = np.unravel_index(int(np.argmin(np.abs(win - s["ref_area"]))), win.shape)
            r0, c0, by_ref = r - 10 + int(dr), c - 10 + int(dc), True
        mask = upstream_mask(pointer, r0, c0)
        area = float(mask.sum() * cell_km2)
        ratio = area / s["ref_area"] if s["ref_area"] else None
        pr_catchment = "Parque Ribeira" in s["id"]
        lab = mask.astype(np.int16)
        rows_i, cols_i = np.nonzero(mask)
        cx = tr.a * (cols_i + 0.5) + tr.c
        cy = tr.e * (rows_i + 0.5) + tr.f
        # gauges near this catchment
        near: list[tuple[str, bool]] = []
        d2_cols = []
        for gname, (gxy, _) in rg.items():
            d2 = (cx - gxy[0]) ** 2 + (cy - gxy[1]) ** 2
            dmin = float(np.sqrt(d2.min())) / 1000.0
            if dmin <= NEAR_KM:
                near.append((gname, dmin < 0.5 * abs(tr.a) / 1000.0 + 1e-9))
                d2_cols.append(d2)
        d2m = np.column_stack(d2_cols) if d2_cols else None
        print(f"{s['id']:34s} area {area:8.1f} ref {s['ref_area']} rain gauges {len(near)}")
        for b in blocks:
            w = area_weights(lab, tuple(tr)[:6], str(crs), b["lat"], b["lon"], [1])[0]
            p_d = np.einsum("dij,ij->d", b["tp"], w)
            e_d = np.einsum("dij,ij->d", b["et0"], w)
            if near and any(int(str(d)[:4]) in a.gauge_years for d in b["days"]):
                gd = np.column_stack(
                    [
                        daily(
                            b["hours"],
                            np.array([rg[n][1].get(f"{h}:00", np.nan) for h in b["hours"]]),
                            b["days"],
                        )
                        for n, _ in near
                    ]
                )
            for yr in sorted({int(str(d)[:4]) for d in b["days"]}):
                ysel = b["days"].astype("datetime64[Y]") == np.datetime64(str(yr), "Y")
                qv = [s["q"][str(d)] for d in b["days"][ysel] if str(d) in s["q"]]
                row: dict[str, Any] = {
                    "series": s["id"],
                    "year": yr,
                    "area_km2": area,
                    "ref_area_km2": s["ref_area"],
                    "area_ratio": ratio,
                    "area_flag": ratio is None or not (0.8 <= ratio <= 1.25),
                    "snapped_by_ref_area": by_ref,
                    "q_days": len(qv),
                }
                ndy = int(ysel.sum())
                okp = np.isfinite(p_d[ysel])
                row["era5_days"] = int(okp.sum())
                row["P_era5_mm"] = float(np.nanmean(p_d[ysel]) * ndy) if okp.sum() >= 360 else None
                row["ET0_mm"] = float(np.nanmean(e_d[ysel]) * ndy) if okp.sum() >= 360 else None
                row["Q_mm"] = (
                    float(np.mean(qv)) * 86400 * 365 / (area * 1e6) * 1000
                    if len(qv) >= 330
                    else None
                )
                row["P_gauge_mm"] = row["gauge_to_era5"] = None
                row["gauge_days"] = 0
                if pr_catchment and yr <= 2018 and row["P_era5_mm"] is not None:
                    rc = ROOT / f"runs/rain_check_59240000_{yr}/summary.json"
                    if rc.exists():
                        rcs = json.loads(rc.read_text())
                        row["gauge_days"] = rcs["days_compared"]
                        row["gauge_to_era5"] = 1.0 / rcs["ratio_era5_to_gauges"]
                        row["P_gauge_mm"] = row["P_era5_mm"] * row["gauge_to_era5"]
                        row["gauge_source"] = "ANA conventional gauges"
                elif near and d2m is not None and yr in a.gauge_years:
                    gsum = esum = 0.0
                    nd = 0
                    cache: dict[tuple[int, ...], np.ndarray] = {}
                    for di in np.nonzero(ysel)[0]:
                        av = tuple(int(k) for k in np.nonzero(np.isfinite(gd[di]))[0])
                        if not av or not any(near[k][1] for k in av):
                            continue
                        if av not in cache:
                            nn = np.argmin(d2m[:, list(av)], axis=1)
                            cache[av] = np.bincount(nn, minlength=len(av)) / nn.size
                        if not np.isfinite(p_d[di]):
                            continue
                        gsum += float(gd[di, list(av)] @ cache[av])
                        esum += float(p_d[di])
                        nd += 1
                    row["gauge_days"] = nd
                    if nd >= 200 and esum > 0 and row["P_era5_mm"] is not None:
                        row["gauge_to_era5"] = gsum / esum
                        row["P_gauge_mm"] = row["P_era5_mm"] * gsum / esum
                        row["gauge_source"] = "INEA telemetry"
                for pk in ("era5", "gauge"):
                    p = row[f"P_{pk}_mm"]
                    q = row["Q_mm"]
                    ok = p is not None and q is not None
                    row[f"RR_{pk}"] = q / p if ok else None
                    row[f"resid_over_ET0_{pk}"] = (
                        (p - q) / row["ET0_mm"] if ok and row["ET0_mm"] else None
                    )
                rows.append(row)

    def f(v: Any, n: int = 0) -> str:
        return "" if v is None else (f"{v:.{n}f}" if isinstance(v, float) else str(v))

    cols = [
        "series",
        "year",
        "area_km2",
        "ref_area_km2",
        "area_ratio",
        "snapped_by_ref_area",
        "q_days",
        "Q_mm",
        "P_era5_mm",
        "P_gauge_mm",
        "gauge_days",
        "gauge_to_era5",
        "ET0_mm",
        "RR_era5",
        "RR_gauge",
        "resid_over_ET0_era5",
        "resid_over_ET0_gauge",
    ]
    with open(out / "water_balance.csv", "w", encoding="utf-8") as fh:
        fh.write(",".join(cols) + "\n")
        for r in rows:
            fh.write(
                ",".join(
                    f(r[c], 3 if "RR" in c or "ratio" in c or "resid" in c or "to_era5" in c else 1)
                    for c in cols
                )
                + "\n"
            )
    summary = {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "terrain_run": a.terrain_run,
        "rain_dir": str(a.rain_dir),
        "rows": rows,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), "utf-8")
    for r in rows:
        if r["Q_mm"] is not None:
            print(
                f"{r['series']:34s} {r['year']} Q {f(r['Q_mm'])} Pe {f(r['P_era5_mm'])} "
                f"Pg {f(r['P_gauge_mm'])} ET0 {f(r['ET0_mm'])} RRg {f(r['RR_gauge'], 2)} "
                f"res/ET0 e {f(r['resid_over_ET0_era5'], 2)} g {f(r['resid_over_ET0_gauge'], 2)}"
                f"{'  AREA?' if r['area_flag'] else ''}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
