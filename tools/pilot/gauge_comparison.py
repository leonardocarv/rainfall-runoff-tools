"""Compare the UNCALIBRATED GR4H ensemble with observed daily discharge at one gauge.

Usage (inside the project env):
    python tools/pilot/gauge_comparison.py TERRAIN_RUN OUT_NAME CODE LAT LON AREA_KM2
        --obs FILE.json [FILE.json ...] --start ... --end ... --warmup-end ...

Steps:
 1. Pour point: the cell of maximum D8 accumulation within ``--snap-cells`` of
    the gauge coordinates (ANA inventory). The delineated area is reported
    next to the ANA drainage area; the ANA area is NOT used to choose the cell.
 2. Upstream catchment traced on the WhiteboxTools D8 pointer of TERRAIN_RUN.
 3. ERA5 forcing, hourly FAO-56 ET0 and fractional-area weighting exactly as in
    discharge_pilot.py; GR4H ensemble from the same Latin hypercube and ranges.
 4. Model hourly discharge averaged to the gauge day. ANA conventional daily
    discharge refers to local civil days; a fixed UTC-3 offset is used (the
    1 h daylight-saving shift of Jan-Feb and Nov-Dec 2018 is not applied).
 5. Observed days that are missing are excluded, never set to zero. Metrics
    per member and for the ensemble median: NSE, NSE(log), KGE, percent bias,
    plus coverage of the observations by the 10-90 % band.

The parameters are not fitted to the observations: this is an evaluation of an
uncalibrated ensemble against independent data, not a calibration.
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "pilot"))
import discharge_pilot as dp  # noqa: E402

from rainfall_runoff.forcing.pet import (  # noqa: E402
    et0_hourly,
    net_radiation_era5,
    saturation_vapour_pressure,
    wind_2m,
)
from rainfall_runoff.forcing.weights import area_weights  # noqa: E402
from rainfall_runoff.models.gr4h import mass_balance_residual, run_gr4h  # noqa: E402
from rainfall_runoff.terrain.flowpath import kirpich_tc_hours, longest_flow_path  # noqa: E402

# WhiteboxTools D8 pointer codes -> (drow, dcol) of the receiving cell
WBT_D8 = {
    1: (-1, 1),
    2: (0, 1),
    4: (1, 1),
    8: (1, 0),
    16: (1, -1),
    32: (0, -1),
    64: (-1, -1),
    128: (-1, 0),
}


def upstream_mask(pointer: np.ndarray, r0: int, c0: int) -> np.ndarray:
    """Cells draining to (r0, c0) through the D8 pointer, including it."""
    nr, nc = pointer.shape
    mask = np.zeros(pointer.shape, dtype=bool)
    mask[r0, c0] = True
    stack = [(r0, c0)]
    while stack:
        r, c = stack.pop()
        for code, (dr, dc) in WBT_D8.items():
            rr, cc = r - dr, c - dc  # neighbour that would point into (r, c)
            if 0 <= rr < nr and 0 <= cc < nc and not mask[rr, cc] and pointer[rr, cc] == code:
                mask[rr, cc] = True
                stack.append((rr, cc))
    return mask


def read_ana_daily(files: list[Path]) -> dict[str, float]:
    """Daily discharge from ANA HidroSerieVazao JSON (highest consistency level wins)
    or from INEA CSV ``date,discharge_m3s,...`` (tools/audit/inea_daily_discharge.py)."""
    best: dict[str, tuple[int, float]] = {}
    for f in files:
        if f.suffix == ".csv":
            for line in f.read_text("utf-8").splitlines()[1:]:
                day, q = line.split(",")[:2]
                best.setdefault(day, (0, float(q)))
            continue
        for rec in json.loads(f.read_text())["items"] or []:
            month = rec["Data_Hora_Dado"][:7]
            level = int(rec["Nivel_Consistencia"])
            for d in range(1, 32):
                v = rec.get(f"Vazao_{d:02d}")
                if v in (None, ""):
                    continue
                day = f"{month}-{d:02d}"
                if day not in best or level > best[day][0]:
                    best[day] = (level, float(v))
    return {k: v for k, (_, v) in sorted(best.items())}


def nse(sim: np.ndarray, obs: np.ndarray) -> np.ndarray:
    return np.asarray(1 - ((sim - obs[:, None]) ** 2).sum(0) / ((obs - obs.mean()) ** 2).sum())


def kge(sim: np.ndarray, obs: np.ndarray) -> np.ndarray:
    r = np.array([np.corrcoef(sim[:, j], obs)[0, 1] for j in range(sim.shape[1])])
    alpha = sim.std(0) / obs.std()
    beta = sim.mean(0) / obs.mean()
    return np.asarray(1 - np.sqrt((r - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("terrain_run")
    ap.add_argument("out_name")
    ap.add_argument("code")
    ap.add_argument("lat", type=float)
    ap.add_argument("lon", type=float)
    ap.add_argument("ana_area_km2", type=float)
    ap.add_argument("--obs", type=Path, nargs="+", required=True)
    ap.add_argument("--start", default="2017-01-01T00")
    ap.add_argument("--end", default="2018-12-31T23")
    ap.add_argument("--warmup-end", default="2018-01-01T03")
    ap.add_argument("--utc-offset-hours", type=int, default=-3)
    ap.add_argument("--snap-cells", type=int, default=3)
    ap.add_argument("--members", type=int, default=300)
    ap.add_argument("--x1", type=float, nargs=2, default=(100.0, 1200.0))
    ap.add_argument("--x3", type=float, nargs=2, default=(20.0, 300.0))
    ap.add_argument("--x4-hours", type=float, nargs=2, default=(1.1 * 24, 2.9 * 24))
    ap.add_argument(
        "--x4-tc-factors",
        type=float,
        nargs=2,
        default=None,
        help="X4 bounds as factors of the Kirpich time of concentration (overrides --x4-hours)",
    )
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument(
        "--params-from",
        type=Path,
        default=None,
        help="evaluated_params.npy of a calibrate_gauge.py run: use its best set plus the "
        "behavioural sets (KGE within 0.05 of the best, at most 300) instead of the "
        "uncalibrated hypercube (parameter-transfer test)",
    )
    a = ap.parse_args(argv)

    out = ROOT / "runs" / a.out_name
    out.mkdir(parents=True, exist_ok=True)
    tdir = ROOT / "data" / "processed" / a.terrain_run
    with rasterio.open(tdir / "d8_pointer.tif") as src:
        pointer = src.read(1)
        tr, crs, prof = src.transform, src.crs, src.profile
    with rasterio.open(tdir / "d8_accum_cells.tif") as src:
        acc = src.read(1)
    from pyproj import Transformer

    x, y = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(a.lon, a.lat)
    r, c = rasterio.transform.rowcol(tr, x, y)
    k = a.snap_cells
    win = acc[r - k : r + k + 1, c - k : c + k + 1]
    dr, dc = np.unravel_index(int(np.argmax(win)), win.shape)
    r0, c0 = r - k + int(dr), c - k + int(dc)
    mask = upstream_mask(pointer, r0, c0)
    cell_km2 = abs(tr.a * tr.e) / 1e6
    area = float(mask.sum() * cell_km2)
    acc_area = float(acc[r0, c0] * cell_km2)
    lab = mask.astype(np.int16)
    with rasterio.open(tdir / "dem_conditioned.tif") as src:
        fp = longest_flow_path(pointer, src.read(1), (r0, c0), abs(tr.a))
    tc_h = kirpich_tc_hours(fp.length_m, fp.slope)
    x4_bounds = (
        (max(a.x4_tc_factors[0] * tc_h, 0.6), a.x4_tc_factors[1] * tc_h)
        if a.x4_tc_factors
        else tuple(a.x4_hours)
    )
    prof.update(dtype="int16", nodata=0, compress="deflate")
    with rasterio.open(out / "gauge_catchment.tif", "w", **prof) as dst:
        dst.write(lab, 1)

    t0, t1 = np.datetime64(a.start), np.datetime64(a.end)
    fc = dp.hourly_forcing(t0, t1)
    ends = fc["ends"]
    tp_mm = fc["tp"] * 1000.0
    ssrd, strd = fc["ssrd"] / 1e6, fc["strd"] / 1e6
    t_c = fc["t2m"] - 273.15
    ea = saturation_vapour_pressure(fc["d2m"] - 273.15)
    u2 = wind_2m(np.hypot(fc["u10"], fc["v10"]))
    rn = net_radiation_era5(ssrd, strd, t_c)
    et0 = et0_hourly(t_c, ea, u2, rn, fc["sp"] / 1000.0, ssrd > 0)
    if np.any(tp_mm < -1e-3):
        raise SystemExit("negative precipitation beyond 0.001 mm after de-accumulation")
    n_tiny = int(((tp_mm < 0) & (tp_mm >= -1e-3)).sum())
    tp_mm = np.clip(tp_mm, 0.0, None)
    w = area_weights(lab, tuple(tr)[:6], str(crs), fc["lat"], fc["lon"], [1])
    p_c = np.einsum("tij,kij->tk", tp_mm, w)[:, 0]
    e_raw = np.einsum("tij,kij->tk", et0, w)[:, 0]
    e_c = np.clip(e_raw, 0.0, None)

    rng = np.random.default_rng(a.seed)
    if a.params_from is None:
        u = dp.lhs(a.members, rng)
        x1 = np.exp(np.log(a.x1[0]) + u[:, 0] * (np.log(a.x1[1]) - np.log(a.x1[0])))
        x3 = np.exp(np.log(a.x3[0]) + u[:, 1] * (np.log(a.x3[1]) - np.log(a.x3[0])))
        x4 = x4_bounds[0] + u[:, 2] * (x4_bounds[1] - x4_bounds[0])
        x2: np.ndarray | float = 0.0
    else:
        ev = np.load(a.params_from)  # columns X1, X2 (mm/h), X3, X4 (h), calibration KGE
        ev = ev[np.argsort(-ev[:, 4], kind="stable")]
        beh = ev[ev[:, 4] >= ev[0, 4] - 0.05]
        if beh.shape[0] > 300:
            beh = np.vstack([beh[:1], beh[1:][rng.choice(beh.shape[0] - 1, 299, replace=False)]])
        x1, x2, x3, x4 = beh[:, 0], beh[:, 1], beh[:, 2], beh[:, 3]
        x4_bounds = (float(x4.min()), float(x4.max()))
    res = run_gr4h(p_c, e_c, x1, x2, x3, x4)
    resid = mass_balance_residual(p_c, res)
    q = res.q * area / 3.6  # (T, M) m3/s, hourly mean over each interval

    # local day of each interval (interval [end-1h, end) belongs to the day of its start)
    start_local = ends - np.timedelta64(1, "h") + np.timedelta64(a.utc_offset_hours, "h")
    day = start_local.astype("datetime64[D]")
    keep = ends > np.datetime64(a.warmup_end)
    obs_all = read_ana_daily(a.obs)
    days = np.unique(day[keep])
    sim_d, obs_d, p_d, used = [], [], [], []
    for d in days:
        sel = keep & (day == d)
        if sel.sum() != 24:
            continue
        key = str(d)
        if key not in obs_all:
            continue  # missing observation: excluded, never zero
        used.append(key)
        sim_d.append(q[sel].mean(0))
        obs_d.append(obs_all[key])
        p_d.append(p_c[sel].sum())
    sim = np.array(sim_d)
    obs = np.array(obs_d)
    med = np.median(sim, axis=1)
    lo, hi = np.percentile(sim, [10, 90], axis=1)

    m_nse = nse(sim, obs)
    m_lnse = nse(np.log(sim + 0.01 * obs.mean()), np.log(obs + 0.01 * obs.mean()))
    m_kge = kge(sim, obs)
    m_bias = 100 * (sim.mean(0) / obs.mean() - 1)
    med2 = med[:, None]

    def stats(v: np.ndarray) -> dict[str, float]:
        return {f"p{p}": float(np.percentile(v, p)) for p in (10, 50, 90)} | {
            "min": float(v.min()),
            "max": float(v.max()),
        }

    summary: dict[str, Any] = {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": (
            "UNCALIBRATED ensemble evaluated against independent observations"
            if a.params_from is None
            else "parameters TRANSFERRED from another gauge's calibration; not fitted here"
        ),
        "members": int(np.size(x1)),
        "gauge": {"code": a.code, "lat": a.lat, "lon": a.lon, "ana_area_km2": a.ana_area_km2},
        "pour_point_rowcol": [int(r0), int(c0)],
        "snap_offset_cells": [int(r0 - r), int(c0 - c)],
        "delineated_area_km2": area,
        "accumulation_area_km2": acc_area,
        "area_ratio_model_to_ana": area / a.ana_area_km2,
        "longest_flow_path": {"length_m": fp.length_m, "drop_m": fp.drop_m},
        "kirpich_tc_hours": tc_h,
        "x4_bounds_hours": list(x4_bounds),
        "ae_mm_median": float(np.median(res.ae[keep].sum(axis=0))),
        "et0_mm": float(e_c[keep].sum()),
        "params": {
            kk: (str(v) if isinstance(v, Path) else v) for kk, v in vars(a).items() if kk != "obs"
        },
        "obs_files": [p.name for p in a.obs],
        "days_compared": len(used),
        "first_day": used[0],
        "last_day": used[-1],
        "precip_tiny_negatives_set_to_zero": n_tiny,
        "et0_negative_hours_set_to_zero": int((e_raw < 0).sum()),
        "mass_balance_abs_max_mm": float(np.abs(resid).max()),
        "obs_mean_m3s": float(obs.mean()),
        "obs_max_m3s": float(obs.max()),
        "sim_mean_m3s_members": stats(sim.mean(0)),
        "P_mm_compared_days": float(np.sum(p_d)),
        "metrics_members": {
            "NSE": stats(m_nse),
            "NSE_log": stats(m_lnse),
            "KGE": stats(m_kge),
            "bias_pct": stats(m_bias),
        },
        "metrics_ensemble_median": {
            "NSE": float(nse(med2, obs)[0]),
            "NSE_log": float(
                nse(np.log(med2 + 0.01 * obs.mean()), np.log(obs + 0.01 * obs.mean()))[0]
            ),
            "KGE": float(kge(med2, obs)[0]),
            "bias_pct": float(100 * (med.mean() / obs.mean() - 1)),
        },
        "band_10_90_coverage": float(np.mean((obs >= lo) & (obs <= hi))),
        # Pearson r between observed day t and the ensemble median of day t + lag;
        # a maximum at lag = +1 means the simulation is about one day late
        "lag_correlation_median": {
            str(lag): float(np.corrcoef(obs[3:-3], np.roll(med, -lag)[3:-3])[0, 1])
            for lag in range(-3, 4)
        },
        "runoff_depth_mm": {
            "obs": float(obs.sum() * 86.4 / area),
            "sim_median": float(med.sum() * 86.4 / area),
        },
        "share_members_KGE_above_mean_flow_benchmark": float(np.mean(m_kge > 1 - np.sqrt(2))),
    }
    with open(out / "daily_comparison.csv", "w", encoding="utf-8") as fh:
        fh.write("local_day,obs_m3s,sim_p10,sim_p50,sim_p90,P_mm\n")
        for i, d in enumerate(used):
            fh.write(f"{d},{obs[i]:.4f},{lo[i]:.4f},{med[i]:.4f},{hi[i]:.4f},{p_d[i]:.3f}\n")
    np.save(out / "daily_sim_members.npy", sim)
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
