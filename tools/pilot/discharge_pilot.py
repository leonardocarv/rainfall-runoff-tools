"""Illustrative, UNCALIBRATED discharge for the pilot catchments (D002, D003).

Usage (inside the project env):
    python tools/pilot/discharge_pilot.py TERRAIN_RUN OUT_NAME [options]

TERRAIN_RUN  sub-directory of data/processed with a terrain pilot run (e.g.
             terrain_pilot_v3_b10); its catchments are used as delivered
OUT_NAME     sub-directory of runs/ for the outputs

Steps:
 1. One label raster per outlet (shared mouths split at the tributary's own
    BC25 river outlet), written to OUT/catchments_by_outlet.tif.
 2. ERA5 hourly variables (data/raw/era5/hourly_8var): accumulated fields
    (tp, ssrd, strd) through ``deaccumulate`` (1 h windows); instantaneous
    fields (t2m, d2m, u10, v10, sp) averaged over each window's two ends.
 3. FAO-56 hourly Penman–Monteith ET0 per ERA5 cell, then fractional-area
    weighting to each catchment (precipitation and ET0). Negative ET0 (dew)
    is set to 0 for GR4H; its count and total are reported.
 4. GR4H ensemble: Latin-hypercube sample of X1, X3, X4 within trial ranges
    (X2 = 0, closed catchments). The same parameter set is used for every
    catchment in a member, so member totals are coherent.
 5. Warm-up period excluded from all statistics; outputs: hourly median and
    10/90 percentiles per outlet and for the bay total (CSV), summary JSON.

Nothing here is calibrated or validated.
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
import xarray as xr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "report"))
import make_figures as mf  # noqa: E402

from rainfall_runoff.forcing.accumulation import AccumulationFlag, deaccumulate  # noqa: E402
from rainfall_runoff.forcing.pet import (  # noqa: E402
    et0_hourly,
    net_radiation_era5,
    saturation_vapour_pressure,
    wind_2m,
)
from rainfall_runoff.forcing.weights import area_weights  # noqa: E402
from rainfall_runoff.models.gr4h import mass_balance_residual, run_gr4h  # noqa: E402
from rainfall_runoff.models.impervious import run_gr4h_impervious  # noqa: E402
from rainfall_runoff.terrain.flowpath import kirpich_tc_hours, longest_flow_path  # noqa: E402

ERA5_DIR = ROOT / "data" / "raw" / "era5" / "hourly_8var"
# Same ERA5 values from the time-series product (verified identical for Jan 2023, D014)
ERA5_TS_DIR = ROOT / "data" / "raw" / "era5" / "timeseries_8var"
ACCUM = ("tp", "ssrd", "strd")
# Negative 1-h totals within these magnitudes are encoding noise, set to 0 and counted
# (ERA5 has e.g. SSRD = -1.9 J m-2 at night on 2016-10-10 00 UTC). Precipitation keeps
# 0 here; its rounding-level negatives are handled and reported downstream.
NEG_TOLERANCE = {"tp": 0.0, "ssrd": 10.0, "strd": 10.0}
INST = ("t2m", "d2m", "u10", "v10", "sp")
GRIB_SHORT = {"t2m": "2t", "d2m": "2d", "u10": "10u", "v10": "10v"}  # GRIB shortName


def read_var(short: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return (valid_time, values (N, nlat, nlon), lat, lon) over all ERA5 files.

    Standard single-level GRIB files and time-series NetCDF files are merged;
    duplicated valid times keep one value (the products are identical, D014).
    Latitudes are returned descending, as in the GRIB files.
    """
    times, vals = [], []
    lat = lon = None
    for f in sorted(ERA5_TS_DIR.glob("era5ts_*.nc")):
        ds = xr.open_dataset(f)
        da = ds[short].sortby("latitude", ascending=False)
        if lat is not None and not (
            np.allclose(lat, da["latitude"].values) and np.allclose(lon, da["longitude"].values)
        ):
            raise SystemExit(f"{f.name}: grid differs from other ERA5 files")
        lat, lon = da["latitude"].values, da["longitude"].values
        times.append(ds["valid_time"].values)
        vals.append(da.values)
        ds.close()
    for f in sorted(ERA5_DIR.glob("era5_*.grib")):
        ds = xr.open_dataset(
            f,
            engine="cfgrib",
            backend_kwargs={
                "indexpath": "",
                "filter_by_keys": {"shortName": GRIB_SHORT.get(short, short)},
            },
        )
        if lat is not None and not (
            np.allclose(lat, ds["latitude"].values) and np.allclose(lon, ds["longitude"].values)
        ):
            raise SystemExit(f"{f.name}: grid differs from other ERA5 files")
        names = list(ds.data_vars)
        if len(names) != 1:
            raise SystemExit(f"{f.name}: expected one variable for {short}, got {names}")
        da = ds[names[0]]
        vt = ds["valid_time"].values
        arr = da.values
        if arr.ndim == 4:  # (time, step, lat, lon) for accumulated fields
            vt = vt.reshape(-1)
            arr = arr.reshape(-1, arr.shape[-2], arr.shape[-1])
        ok = ~np.isnat(vt)
        keep = ok & ~np.all(np.isnan(arr), axis=(1, 2))
        times.append(vt[keep])
        vals.append(arr[keep])
        lat, lon = ds["latitude"].values, ds["longitude"].values
        ds.close()
    t = np.concatenate(times)
    v = np.concatenate(vals)
    order = np.argsort(t)
    t, v = t[order], v[order]
    uniq, idx = np.unique(t, return_index=True)
    assert lat is not None and lon is not None
    return uniq, v[idx], lat, lon


def hourly_forcing(t0: np.datetime64, t1: np.datetime64) -> dict[str, Any]:
    """Interval forcing for windows ending t0+1h ... t1 (inclusive)."""
    ends = np.arange(
        t0 + np.timedelta64(1, "h"), t1 + np.timedelta64(1, "h"), np.timedelta64(1, "h")
    ).astype("datetime64[ns]")
    out: dict[str, Any] = {"ends": ends}
    for v in ACCUM:
        vt, arr, lat, lon = read_var(v)
        sel = np.isin(vt, ends)
        if sel.sum() != ends.size:
            missing = np.setdiff1d(ends, vt)
            raise SystemExit(f"{v}: {missing.size} interval(s) missing, e.g. {missing[:3]}")
        vt, arr = vt[sel], arr[sel]
        res = deaccumulate(
            vt - np.timedelta64(1, "h"), vt, arr, negative_tolerance=NEG_TOLERANCE[v]
        )
        hard = (res.flag != 0) & (res.flag != int(AccumulationFlag.ROUNDED))
        if np.any(hard):
            raise SystemExit(f"{v}: de-accumulation flags present ({int(hard.sum())})")
        out.setdefault("rounded_to_zero", {})[v] = int((res.flag != 0).sum())
        out[v] = res.depth
        out["lat"], out["lon"] = lat, lon
    for v in INST:
        vt, arr, _, _ = read_var(v)
        need = np.concatenate([[ends[0] - np.timedelta64(1, "h")], ends])
        pos = np.searchsorted(vt, need)
        if np.any(pos >= vt.size) or np.any(vt[np.minimum(pos, vt.size - 1)] != need):
            raise SystemExit(f"{v}: instantaneous values missing")
        a = arr[pos]
        out[v] = 0.5 * (a[:-1] + a[1:])
    return out


def lhs(n: int, rng: np.random.Generator) -> np.ndarray:
    u = (rng.permuted(np.tile(np.arange(n), (3, 1)), axis=1).T + rng.random((n, 3))) / n
    return np.asarray(u)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("terrain_run")
    ap.add_argument("out_name")
    ap.add_argument("--start", default="2023-01-01T00")
    ap.add_argument("--end", default="2024-01-31T23")
    ap.add_argument("--warmup-end", default="2023-09-01T00")
    ap.add_argument("--members", type=int, default=300)
    ap.add_argument("--x1", type=float, nargs=2, default=(100.0, 1200.0))
    ap.add_argument("--x3", type=float, nargs=2, default=(20.0, 300.0))
    ap.add_argument("--x4-hours", type=float, nargs=2, default=(1.1 * 24, 2.9 * 24))
    ap.add_argument(
        "--x4-tc-factors",
        type=float,
        nargs=2,
        default=None,
        help="per-catchment X4 bounds as factors of the Kirpich time of concentration",
    )
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument(
        "--impervious",
        type=Path,
        default=None,
        help="summary.json of tools/pilot/impervious_fraction.py on this run's labels: "
        "directly connected impervious fraction per member drawn uniformly between the GHSL "
        "and WorldCover built fractions of each catchment (D015)",
    )
    a = ap.parse_args(argv)

    out = ROOT / "runs" / a.out_name
    out.mkdir(parents=True, exist_ok=True)
    ctx = mf.Ctx()
    lab = ctx.catchment_labels(a.terrain_run)
    with rasterio.open(ROOT / "data/processed" / a.terrain_run / "catchments_outlets.tif") as src:
        prof = src.profile
        tr = src.transform
    prof.update(dtype="int16", nodata=0, compress="deflate")
    with rasterio.open(out / "catchments_by_outlet.tif", "w", **prof) as dst:
        dst.write(lab.astype(np.int16), 1)
    ids = ctx.ids
    area_km2 = np.array([(lab == ctx.num[k]).sum() * 0.0009 for k in ids])
    tdir = ROOT / "data/processed" / a.terrain_run
    with rasterio.open(tdir / "d8_pointer.tif") as src:
        pointer = src.read(1)
    with rasterio.open(tdir / "d8_accum_cells.tif") as src:
        acc = src.read(1)
    with rasterio.open(tdir / "dem_conditioned.tif") as src:
        dem = src.read(1)
    tc_h: dict[str, float] = {}
    for k in ids:
        m = lab == ctx.num[k]
        r0, c0 = np.unravel_index(int(np.argmax(np.where(m, acc, -1))), acc.shape)
        ptr_k = np.where(m, pointer, 0)  # trace only inside this outlet's label
        fp = longest_flow_path(ptr_k, dem, (int(r0), int(c0)), abs(tr.a))
        tc_h[k] = kirpich_tc_hours(fp.length_m, max(fp.slope, 1e-4))

    t0 = np.datetime64(a.start)
    t1 = np.datetime64(a.end)
    fc = hourly_forcing(t0, t1)
    ends = fc["ends"]
    tp_mm = fc["tp"] * 1000.0
    ssrd = fc["ssrd"] / 1e6  # J m-2 per hour -> MJ m-2 h-1
    strd = fc["strd"] / 1e6
    t_c = fc["t2m"] - 273.15
    ea = saturation_vapour_pressure(fc["d2m"] - 273.15)
    u2 = wind_2m(np.hypot(fc["u10"], fc["v10"]))
    p_kpa = fc["sp"] / 1000.0
    rn = net_radiation_era5(ssrd, strd, t_c)
    et0 = et0_hourly(t_c, ea, u2, rn, p_kpa, ssrd > 0)
    tiny = (tp_mm < 0) & (tp_mm >= -1e-3)
    if np.any(tp_mm < -1e-3):
        raise SystemExit("negative precipitation beyond 0.001 mm after de-accumulation")
    n_tiny = int(tiny.sum())
    tp_mm = np.where(tiny, 0.0, tp_mm)  # rounding-level negatives, counted and reported

    w = area_weights(lab, tuple(tr)[:6], mf.CRS, fc["lat"], fc["lon"], [ctx.num[k] for k in ids])
    p_c = np.einsum("tij,kij->tk", tp_mm, w)
    e_raw = np.einsum("tij,kij->tk", et0, w)
    neg = e_raw < 0
    e_c = np.where(neg, 0.0, e_raw)

    rng = np.random.default_rng(a.seed)
    u = lhs(a.members, rng)
    x1 = np.exp(np.log(a.x1[0]) + u[:, 0] * (np.log(a.x1[1]) - np.log(a.x1[0])))
    x3 = np.exp(np.log(a.x3[0]) + u[:, 1] * (np.log(a.x3[1]) - np.log(a.x3[0])))
    nk, nm = len(ids), a.members
    if a.x4_tc_factors:
        lo4 = np.array([max(a.x4_tc_factors[0] * tc_h[k], 0.6) for k in ids])
        hi4 = np.array([a.x4_tc_factors[1] * tc_h[k] for k in ids])
    else:
        lo4 = np.full(nk, a.x4_hours[0])
        hi4 = np.full(nk, a.x4_hours[1])
    x4_all = (lo4[:, None] + u[None, :, 2] * (hi4 - lo4)[:, None]).reshape(-1)
    P = np.repeat(p_c, nm, axis=1)  # (T, nk*nm), catchment-major
    E = np.repeat(e_c, nm, axis=1)
    f_info: dict[str, Any] = {}
    if a.impervious is None:
        res = run_gr4h(P, E, np.tile(x1, nk), 0.0, np.tile(x3, nk), x4_all)
    else:
        imp = json.loads(a.impervious.read_text())["per_label"]
        v = np.random.default_rng(a.seed + 1).random(nm)  # separate stream: LHS unchanged
        f_all = np.empty((nk, nm))
        for i, k in enumerate(ids):
            row = imp[str(ctx.num[k])]
            if abs(row["area_km2"] - area_km2[i]) > 0.01:
                raise SystemExit(f"impervious labels do not match this run ({k})")
            lo_f, hi_f = sorted((row["ghsl_built_fraction"], row["worldcover_built_fraction"]))
            f_all[i] = lo_f + v * (hi_f - lo_f)
            f_info[k] = [lo_f, hi_f]
        res = run_gr4h_impervious(
            P, E, np.tile(x1, nk), 0.0, np.tile(x3, nk), x4_all, f_all.reshape(-1)
        )
    resid = mass_balance_residual(P, res)
    q_mm = res.q.reshape(len(ends), nk, nm)
    q_m3s = q_mm * area_km2[None, :, None] / 3.6

    keep = ends > np.datetime64(a.warmup_end)
    pct = np.percentile(q_m3s[keep], [10, 50, 90], axis=2)  # (3, T', nk)
    tot = q_m3s[keep].sum(axis=1)  # (T', nm)
    tot_p = np.percentile(tot, [10, 50, 90], axis=1)
    stamp = [str(t)[:13] + ":00Z" for t in ends[keep].astype("datetime64[h]")]
    with open(out / "discharge_hourly_m3s.csv", "w", encoding="utf-8") as fh:
        cols = ["interval_end_utc"] + [f"{k}_{s}" for k in ids for s in ("p10", "p50", "p90")]
        cols += ["bay_total_p10", "bay_total_p50", "bay_total_p90"]
        fh.write(",".join(cols) + "\n")
        for i, s in enumerate(stamp):
            vals = [f"{pct[j, i, k]:.3f}" for k in range(nk) for j in range(3)]
            vals += [f"{tot_p[j, i]:.3f}" for j in range(3)]
            fh.write(s + "," + ",".join(vals) + "\n")
    with open(out / "catchment_forcing_hourly_mm.csv", "w", encoding="utf-8") as fh:
        fh.write("interval_end_utc," + ",".join(f"{k}_P,{k}_ET0" for k in ids) + "\n")
        for i, t in enumerate(ends.astype("datetime64[h]")):
            fh.write(
                str(t)
                + ":00Z,"
                + ",".join(f"{p_c[i, k]:.4f},{e_c[i, k]:.4f}" for k in range(nk))
                + "\n"
            )

    kp = keep
    ndays = kp.sum() / 24.0
    q_mean = q_m3s[kp].mean(axis=0)  # (nk, nm)
    ae_mm = res.ae.reshape(len(ends), nk, nm)[kp].sum(axis=0)
    summary: dict[str, Any] = {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "ILLUSTRATIVE, UNCALIBRATED; not validated",
        "terrain_run": a.terrain_run,
        "params": {
            k: (list(v) if isinstance(v, tuple) else str(v) if isinstance(v, Path) else v)
            for k, v in vars(a).items()
        },
        "period": {
            "start_interval_end": str(ends[0]),
            "end_interval_end": str(ends[-1]),
            "warmup_end": a.warmup_end,
            "analysis_hours": int(kp.sum()),
        },
        "precip_tiny_negatives_set_to_zero": n_tiny,
        "et0_negative_hours_set_to_zero": int(neg.sum()),
        "et0_negative_total_mm": float(-e_raw[neg].sum()),
        "mass_balance_abs_max_mm": float(np.abs(resid).max()),
        "weights_cells": {
            k: [[round(float(x), 4) for x in row] for row in w[i]] for i, k in enumerate(ids)
        },
        "outlets": {},
        "bay_total_mean_m3s": {
            "p10": float(np.percentile(q_mean.sum(axis=0), 10)),
            "p50": float(np.percentile(q_mean.sum(axis=0), 50)),
            "p90": float(np.percentile(q_mean.sum(axis=0), 90)),
        },
    }
    for i, k in enumerate(ids):
        ptot = float(p_c[kp, i].sum())
        summary["outlets"][k] = {
            "area_km2": float(area_km2[i]),
            "P_mm": ptot,
            "ET0_mm": float(e_c[kp, i].sum()),
            "AE_mm_p50": float(np.median(ae_mm[i])),
            "Q_mean_m3s": {f"p{p}": float(np.percentile(q_mean[i], p)) for p in (10, 50, 90)},
            "runoff_ratio_p50": float(np.median(q_mm[kp, i].sum(axis=0)) / ptot) if ptot else None,
            "analysis_days": ndays,
            "kirpich_tc_hours": tc_h[k],
            "x4_bounds_hours": [float(lo4[i]), float(hi4[i])],
            "impervious_fraction_bounds": f_info.get(k),
        }
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("weights_cells",)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
