"""Calibrate GR4H (X2 free) at one gauge with a split-sample test (D004, D014).

Usage (inside the project env):
    python tools/pilot/calibrate_gauge.py TERRAIN_RUN OUT_NAME CODE LAT LON
        --obs FILE.json [...] [--start 2013-01-01T00 --cal 2014-01-01 2016-12-31
        --val 2017-01-01 2018-12-30]

Design
 * one continuous hourly simulation from --start (the first year is warm-up only);
 * objective: KGE of daily discharge (local day, UTC-3) over the calibration days
   with an observation; missing days are excluded, never zero;
 * optimiser: scipy differential evolution, vectorised over the population
   (every population is one ensemble run of GR4H), fixed seed;
 * parameter space: X1 10-3000 mm (log), X2 -2..1 mm/h, X3 5-1000 mm (log),
   X4 0.6-48 h;
 * every evaluated parameter set is stored; the "behavioural" set is all sets
   with calibration KGE within 0.05 of the best, used as an uncertainty band;
 * validation: the same parameters on the later, independent period.

The validation period is never seen by the optimiser.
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
from scipy.optimize import differential_evolution

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "pilot"))
import discharge_pilot as dp  # noqa: E402
from gauge_comparison import kge, nse, read_ana_daily, upstream_mask  # noqa: E402

from rainfall_runoff.forcing.pet import (  # noqa: E402
    et0_hourly,
    net_radiation_era5,
    saturation_vapour_pressure,
    wind_2m,
)
from rainfall_runoff.forcing.weights import area_weights  # noqa: E402
from rainfall_runoff.models.gr4h import mass_balance_residual, run_gr4h  # noqa: E402

BOUNDS = [(np.log(10.0), np.log(3000.0)), (-2.0, 1.0), (np.log(5.0), np.log(1000.0)), (0.6, 48.0)]
NAMES = ["X1_mm", "X2_mm_per_h", "X3_mm", "X4_h"]


def to_params(z: np.ndarray) -> tuple[np.ndarray, ...]:
    z = np.atleast_2d(z)
    return np.exp(z[:, 0]), z[:, 1], np.exp(z[:, 2]), z[:, 3]


def corrected_rain(
    a: argparse.Namespace, p_c: np.ndarray, ends: np.ndarray, mask: np.ndarray, tr: Any, crs: Any
) -> tuple[np.ndarray, dict[str, Any]]:
    """Hourly catchment rainfall after the requested correction (see --rain-mode)."""
    from pyproj import Transformer

    from rainfall_runoff.forcing import bias

    if not a.rain_gauges:
        raise SystemExit("--rain-gauges is required for this rain mode")
    inv = {
        s["codigoestacao"]: s
        for s in json.loads((ROOT / "data/raw/ana/inventory_RJ.json").read_text())["items"]
    }
    # gauge day: 24 h ending at 07:00 local (10 UTC) of the recorded day (D014 check)
    gday = (ends - np.timedelta64(11, "h")).astype("datetime64[D]") + np.timedelta64(1, "D")
    days = np.unique(gday)
    hidx = np.searchsorted(days, gday)
    # Thiessen weights over the catchment, renormalised over the gauges reporting each day
    fw = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    gxy = np.array(
        [fw.transform(float(inv[c]["Longitude"]), float(inv[c]["Latitude"])) for c in a.rain_gauges]
    )
    rows, cols = np.nonzero(mask)
    x = tr.a * (cols + 0.5) + tr.c
    y = tr.e * (rows + 0.5) + tr.f
    near = np.argmin((x[:, None] - gxy[None, :, 0]) ** 2 + (y[:, None] - gxy[None, :, 1]) ** 2, 1)
    th = np.bincount(near, minlength=len(a.rain_gauges)) / near.size
    g = np.full((days.size, len(a.rain_gauges)), np.nan)
    for j, c in enumerate(a.rain_gauges):
        for f in sorted((ROOT / "data/raw/ana").glob(f"HidroSerieChuva_{c}_*.json")):
            best: dict[str, tuple[int, dict[str, Any]]] = {}
            for rec in json.loads(f.read_text())["items"] or []:
                m = rec["Data_Hora_Dado"][:7]
                lv = int(rec["Nivel_Consistencia"])
                if m not in best or lv > best[m][0]:
                    best[m] = (lv, rec)
            for m, (_, rec) in best.items():
                for d in range(1, 32):
                    v = rec.get(f"Chuva_{d:02d}")
                    if v in (None, ""):
                        continue
                    k = np.searchsorted(days, np.datetime64(f"{m}-{d:02d}"))
                    if k < days.size and str(days[k]) == f"{m}-{d:02d}":
                        g[k, j] = float(v)
    have = np.isfinite(g)
    wsum = (have * th[None, :]).sum(1)
    gauge_daily = np.where(
        wsum > 0, np.nansum(g * th[None, :], 1) / np.where(wsum > 0, wsum, 1), np.nan
    )
    complete = np.bincount(hidx, minlength=days.size) == 24
    era_daily = np.bincount(hidx, weights=p_c, minlength=days.size)
    era_daily = np.where(complete, era_daily, np.nan)
    fit = (days >= np.datetime64(a.cal[0])) & (days <= np.datetime64(a.cal[1]))
    info: dict[str, Any] = {
        "mode": a.rain_mode,
        "gauges": list(a.rain_gauges),
        "thiessen_weights": [float(v) for v in th],
        "fit_period": list(a.cal),
        "gauge_day_convention": "24 h ending 07:00 local (10 UTC) of the recorded day",
    }
    if a.rain_mode == "gauges":
        use = np.isfinite(gauge_daily) & complete
        new_daily = np.where(use, gauge_daily, era_daily)
        out = bias.disaggregate(np.nan_to_num(new_daily), p_c, hidx)
        out = np.where(use[hidx], out, p_c)  # days without any gauge keep ERA5 (counted)
        info["days_without_gauges_kept_era5"] = int((~use & complete).sum())
    elif a.rain_mode == "monthly":
        mon = days.astype("datetime64[M]").astype(int) % 12 + 1
        sel = fit & complete
        f = bias.monthly_factors(era_daily[sel], gauge_daily[sel], mon[sel])
        out = p_c * f[mon[hidx] - 1]
        info["monthly_factors"] = [float(v) for v in f]
    else:  # seasonal empirical quantile mapping (ONDJFM / AMJJAS)
        mon = days.astype("datetime64[M]").astype(int) % 12 + 1
        wet = np.isin(mon, (10, 11, 12, 1, 2, 3))
        new_daily = np.full(days.size, np.nan)
        info["qm_tables"] = {}
        for name, season in (("ONDJFM", wet), ("AMJJAS", ~wet)):
            tab = bias.fit_quantile_map(
                era_daily[fit & season & complete], gauge_daily[fit & season & complete]
            )
            new_daily[season] = bias.apply_quantile_map(era_daily[season], tab)
            info["qm_tables"][name] = {
                "model_p50_p90_p99": [
                    float(np.interp(q, np.linspace(0, 1, tab[0].size), tab[0]))
                    for q in (0.5, 0.9, 0.99)
                ],
                "gauge_p50_p90_p99": [
                    float(np.interp(q, np.linspace(0, 1, tab[1].size), tab[1]))
                    for q in (0.5, 0.9, 0.99)
                ],
            }
        raw = np.bincount(hidx, weights=p_c, minlength=days.size)
        new_daily = np.where(complete, new_daily, raw)  # partial edge days: unchanged
        out = bias.rescale_hourly(p_c, hidx, raw, new_daily)
    if not np.all(np.isfinite(out)):
        raise SystemExit("corrected rainfall has missing values")
    info["total_mm_raw"] = float(p_c.sum())
    info["total_mm_corrected"] = float(out.sum())
    return np.asarray(out), info


def inea_rain(
    a: argparse.Namespace, p_c: np.ndarray, ends: np.ndarray, mask: np.ndarray, tr: Any, crs: Any
) -> tuple[np.ndarray, dict[str, Any]]:
    """Hourly catchment rainfall from INEA telemetric gauges (rain-mode inea).

    Thiessen weights over the catchment cells are recomputed for every hour from the gauges
    with a complete hour (missing is never zero); an hour needs at least one gauge inside the
    catchment, otherwise ERA5 is kept and counted."""
    from inea_rain_check import NEAR_KM, inventory, norm, read_gauge
    from pyproj import Transformer

    inv = inventory()
    excl = {norm(n) for n in a.exclude_gauges}
    fw = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    rows, cols = np.nonzero(mask)
    x = tr.a * (cols + 0.5) + tr.c
    y = tr.e * (rows + 0.5) + tr.f
    keys = [f"{t}:00" for t in ends.astype("datetime64[h]")]
    names, series, xy = [], [], []
    for f in sorted(a.inea_rain_dir.glob("*.csv")):
        k = norm(f.stem)
        if k in excl or k not in inv:
            continue
        gx, gy = fw.transform(inv[k][1], inv[k][0])
        if np.sqrt(((x - gx) ** 2 + (y - gy) ** 2).min()) / 1000.0 > NEAR_KM:
            continue
        s = read_gauge(f)
        names.append(f.stem)
        series.append(np.array([s.get(t, np.nan) for t in keys]))
        xy.append((gx, gy))
    if not names:
        raise SystemExit("no INEA gauge within reach of the catchment")
    g = np.column_stack(series)  # (T, G)
    # gross-error screen: a gauge-year (>= 20 % complete hours) whose mean rain per complete hour is
    # outside [1/r, r] x the median of the gauges in reach that year is set to missing
    years = ends.astype("datetime64[Y]")
    screened: dict[str, list[str]] = {}
    if a.screen_ratio > 0:
        for yy in np.unique(years):
            sel = years == yy
            cov = np.isfinite(g[sel]).mean(axis=0)
            mean_h = np.nansum(g[sel], 0) / np.maximum(np.isfinite(g[sel]).sum(0), 1)
            ann = np.where(cov >= 0.2, mean_h, np.nan)  # mean per complete hour
            ok = np.isfinite(ann)
            if ok.sum() < 3:
                continue
            ratio = ann / np.median(ann[ok])
            for j in np.nonzero(ok & ((ratio > a.screen_ratio) | (ratio < 1 / a.screen_ratio)))[0]:
                g[sel, j] = np.nan
                screened.setdefault(names[j], []).append(f"{yy} x{ratio[j]:.2f}")
    gxy = np.array(xy)
    d2 = (x[:, None] - gxy[None, :, 0]) ** 2 + (y[:, None] - gxy[None, :, 1]) ** 2
    inside = np.sqrt(d2.min(axis=0)) < 0.5 * abs(tr.a) + 1e-6
    out = p_c.copy()
    cache: dict[tuple[int, ...], np.ndarray] = {}
    used = np.zeros(p_c.size, bool)
    n_g = np.zeros(p_c.size, int)
    for t in range(p_c.size):
        av = tuple(int(j) for j in np.nonzero(np.isfinite(g[t]))[0])
        if not av or not inside[list(av)].any():
            continue
        if av not in cache:
            near = np.argmin(d2[:, list(av)], axis=1)
            cache[av] = np.bincount(near, minlength=len(av)) / near.size
        out[t] = g[t, list(av)] @ cache[av]
        used[t] = True
        n_g[t] = len(av)

    def share(d0: str, d1: str) -> dict[str, float]:
        sel = (ends > np.datetime64(d0)) & (ends <= np.datetime64(d1) + np.timedelta64(1, "D"))
        return {
            "hours": int(sel.sum()),
            "hours_gauges": int((used & sel).sum()),
            "hours_era5_kept": int((~used & sel).sum()),
            "median_gauges_per_hour": float(np.median(n_g[used & sel]))
            if (used & sel).any()
            else 0,
            "P_mm_gauge_series": float(out[sel].sum()),
            "P_mm_era5": float(p_c[sel].sum()),
        }

    near_all = np.argmin(d2, axis=1)
    info: dict[str, Any] = {
        "mode": "inea",
        "rain_dir": str(a.inea_rain_dir.relative_to(ROOT)),
        "excluded": list(a.exclude_gauges),
        "screen_ratio": a.screen_ratio,
        "screened_gauge_years": screened,
        "gauges": {
            n: {"inside": bool(inside[j]), "thiessen_weight_all": float(np.mean(near_all == j))}
            for j, n in enumerate(names)
        },
        "calibration": share(*a.cal),
        "validation": share(*a.val),
        "total_mm_raw": float(p_c.sum()),
        "total_mm_corrected": float(out.sum()),
    }
    return out, info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("terrain_run")
    ap.add_argument("out_name")
    ap.add_argument("code")
    ap.add_argument("lat", type=float)
    ap.add_argument("lon", type=float)
    ap.add_argument("--obs", type=Path, nargs="+", required=True)
    ap.add_argument("--start", default="2013-01-01T00")
    ap.add_argument("--end", default="2018-12-31T23")
    ap.add_argument("--cal", nargs=2, default=("2014-01-01", "2016-12-31"))
    ap.add_argument("--val", nargs=2, default=("2017-01-01", "2018-12-30"))
    ap.add_argument("--utc-offset-hours", type=int, default=-3)
    ap.add_argument("--snap-cells", type=int, default=3)
    ap.add_argument("--popsize", type=int, default=12)
    ap.add_argument("--maxiter", type=int, default=60)
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument(
        "--rain-mode",
        choices=("era5", "monthly", "qm", "gauges", "inea"),
        default="era5",
        help="era5: as delivered; monthly / qm: ERA5 corrected with factors or seasonal "
        "quantile mapping fitted on the calibration years only; gauges: daily Thiessen gauge "
        "rainfall with the ERA5 hourly pattern (hindcast reference); inea: hourly INEA "
        "telemetric gauges (corrected rain), Thiessen weights recomputed every hour from the "
        "gauges reporting within 15 km, at least one inside the catchment; other hours keep "
        "ERA5 (counted per period)",
    )
    ap.add_argument("--rain-gauges", nargs="*", default=[])
    ap.add_argument(
        "--inea-rain-dir",
        type=Path,
        default=ROOT / "data/processed/inea_rain_hourly_v3",
        help="hourly CSVs from tools/audit/inea_telemetry_rain.py (rain-mode inea)",
    )
    ap.add_argument(
        "--exclude-gauges",
        nargs="*",
        default=[],
        help="INEA station names left out (rain-mode inea), e.g. after the gross-error screen",
    )
    ap.add_argument(
        "--screen-ratio",
        type=float,
        default=2.0,
        help="rain-mode inea gross-error screen: gauge-years outside [1/r, r] x the yearly "
        "median of the gauges in reach are dropped (0 disables)",
    )
    ap.add_argument(
        "--catchment-tif",
        type=Path,
        help="label raster (value > 0) on the terrain grid used as the catchment instead of "
        "snapping LAT/LON, e.g. runs/inea_cedae_2023/gauge_catchment.tif",
    )
    a = ap.parse_args(argv)

    out = ROOT / "runs" / a.out_name
    out.mkdir(parents=True, exist_ok=True)
    tdir = ROOT / "data" / "processed" / a.terrain_run
    with rasterio.open(tdir / "d8_pointer.tif") as src:
        pointer, tr, crs = src.read(1), src.transform, src.crs
    with rasterio.open(tdir / "d8_accum_cells.tif") as src:
        acc = src.read(1)
    from pyproj import Transformer

    if a.catchment_tif:
        with rasterio.open(a.catchment_tif) as src:
            if src.transform != tr or src.shape != pointer.shape:
                raise SystemExit("--catchment-tif is not on the terrain grid")
            mask = src.read(1) > 0
    else:
        x, y = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(a.lon, a.lat)
        r, c = rasterio.transform.rowcol(tr, x, y)
        k = a.snap_cells
        win = acc[r - k : r + k + 1, c - k : c + k + 1]
        dr, dc = np.unravel_index(int(np.argmax(win)), win.shape)
        mask = upstream_mask(pointer, r - k + int(dr), c - k + int(dc))
    area = float(mask.sum() * abs(tr.a * tr.e) / 1e6)

    fc = dp.hourly_forcing(np.datetime64(a.start), np.datetime64(a.end))
    ends = fc["ends"]
    tp_mm = fc["tp"] * 1000.0
    if np.any(tp_mm < -1e-3):
        raise SystemExit("negative precipitation beyond 0.001 mm after de-accumulation")
    tp_mm = np.clip(tp_mm, 0.0, None)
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
    w = area_weights(mask.astype(np.int16), tuple(tr)[:6], str(crs), fc["lat"], fc["lon"], [1])
    p_c = np.einsum("tij,kij->tk", tp_mm, w)[:, 0]
    e_c = np.clip(np.einsum("tij,kij->tk", et0, w)[:, 0], 0.0, None)
    rain_info: dict[str, Any] = {"mode": a.rain_mode}
    if a.rain_mode == "inea":
        p_c, rain_info = inea_rain(a, p_c, ends, mask, tr, crs)
    elif a.rain_mode != "era5":
        p_c, rain_info = corrected_rain(a, p_c, ends, mask, tr, crs)

    # day index of each hourly interval (local day of the interval start)
    day = (ends - np.timedelta64(1, "h") + np.timedelta64(a.utc_offset_hours, "h")).astype(
        "datetime64[D]"
    )
    obs_all = read_ana_daily(a.obs)

    def period(d0: str, d1: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        days, idx, obs = [], [], []
        for d in np.arange(np.datetime64(d0), np.datetime64(d1) + np.timedelta64(1, "D")):
            sel = np.nonzero(day == d)[0]
            if sel.size == 24 and str(d) in obs_all:
                days.append(d)
                idx.append(sel)
                obs.append(obs_all[str(d)])
        return np.array(days), np.array(idx), np.array(obs)

    cal_d, cal_i, cal_o = period(*a.cal)
    val_d, val_i, val_o = period(*a.val)
    last = int(max(cal_i.max(), val_i.max())) + 1
    p_run, e_run = p_c[:last], e_c[:last]

    def daily(q_h: np.ndarray, idx: np.ndarray) -> np.ndarray:
        return np.asarray(q_h[idx].mean(axis=1))  # (D, M)

    history: list[np.ndarray] = []
    scores: list[np.ndarray] = []

    def objective(zt: np.ndarray) -> np.ndarray:
        z = zt.T  # (S, 4)
        x1, x2, x3, x4 = to_params(z)
        q = run_gr4h(p_run, e_run, x1, x2, x3, x4).q * area / 3.6
        f = kge(daily(q, cal_i), cal_o)
        f = np.where(np.isfinite(f), f, -1e3)
        history.append(z.copy())
        scores.append(f.copy())
        return -f

    res = differential_evolution(
        objective,
        BOUNDS,
        popsize=a.popsize,
        maxiter=a.maxiter,
        seed=a.seed,
        vectorized=True,
        updating="deferred",
        polish=False,
        tol=1e-4,
    )
    allz = np.concatenate(history)
    alls = np.concatenate(scores)
    best_z = allz[int(np.argmax(alls))]
    behav = allz[alls >= alls.max() - 0.05]
    if behav.shape[0] > 300:  # keep a reproducible subset for the band
        rng = np.random.default_rng(a.seed)
        behav = np.vstack([best_z, behav[rng.choice(behav.shape[0], 299, replace=False)]])
    ens = np.vstack([best_z, behav])
    x1, x2, x3, x4 = to_params(ens)
    run = run_gr4h(p_run, e_run, x1, x2, x3, x4)
    resid = mass_balance_residual(p_run, run)
    q = run.q * area / 3.6

    def metrics(qd: np.ndarray, o: np.ndarray) -> dict[str, float]:
        b = qd[:, :1]
        eps = 0.01 * o.mean()
        return {
            "NSE": float(nse(b, o)[0]),
            "NSE_log": float(nse(np.log(b + eps), np.log(o + eps))[0]),
            "KGE": float(kge(b, o)[0]),
            "bias_pct": float(100 * (b.mean() / o.mean() - 1)),
            "r": float(np.corrcoef(b[:, 0], o)[0, 1]),
            "band_10_90_coverage": float(
                np.mean((o >= np.percentile(qd, 10, 1)) & (o <= np.percentile(qd, 90, 1)))
            ),
            "KGE_behavioural_p10_p90": [
                float(v) for v in np.percentile(kge(qd[:, 1:], o), [10, 90])
            ],
        }

    q_cal, q_val = daily(q, cal_i), daily(q, val_i)
    exch_mm_yr = float(run.exchange[:, 0].sum() / (last / 8766.0))
    summary: dict[str, Any] = {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "CALIBRATED at one gauge (split-sample); validation period not seen by optimiser",
        "gauge": a.code,
        "area_km2": area,
        "periods": {
            "start": a.start,
            "calibration": list(a.cal),
            "validation": list(a.val),
            "cal_days": int(cal_d.size),
            "val_days": int(val_d.size),
        },
        "optimiser": {
            "method": "scipy differential_evolution (vectorised, deferred updating)",
            "popsize": a.popsize,
            "maxiter": a.maxiter,
            "seed": a.seed,
            "evaluations": int(alls.size),
            "converged": bool(res.success),
            "message": str(res.message),
        },
        "bounds": {
            n: ([float(np.exp(b[0])), float(np.exp(b[1]))] if i in (0, 2) else list(b))
            for i, (n, b) in enumerate(zip(NAMES, BOUNDS, strict=True))
        },
        "best_params": {n: float(v[0]) for n, v in zip(NAMES, to_params(best_z), strict=True)},
        "behavioural_sets": int(ens.shape[0] - 1),
        "behavioural_ranges": {
            n: [float(v[1:].min()), float(v[1:].max())]
            for n, v in zip(NAMES, (x1, x2, x3, x4), strict=True)
        },
        "calibration": metrics(q_cal, cal_o),
        "validation": metrics(q_val, val_o),
        "best_exchange_mm_per_year": exch_mm_yr,
        "mass_balance_abs_max_mm": float(np.abs(resid).max()),
        "accumulated_negatives_rounded_to_zero": fc.get("rounded_to_zero", {}),
        "rain": rain_info,
        "obs_mean_m3s": {"cal": float(cal_o.mean()), "val": float(val_o.mean())},
    }
    with open(out / "daily_split.csv", "w", encoding="utf-8") as fh:
        fh.write("local_day,period,obs_m3s,sim_best,sim_p10,sim_p90\n")
        for tag, dd, qd, o in (("cal", cal_d, q_cal, cal_o), ("val", val_d, q_val, val_o)):
            lo, hi = np.percentile(qd[:, 1:], [10, 90], axis=1)
            for i, d in enumerate(dd):
                fh.write(f"{d},{tag},{o[i]:.4f},{qd[i, 0]:.4f},{lo[i]:.4f},{hi[i]:.4f}\n")
    np.save(out / "evaluated_params.npy", np.column_stack([np.column_stack(to_params(allz)), alls]))
    (out / "summary.json").write_text(json.dumps(summary, indent=1), "utf-8")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
