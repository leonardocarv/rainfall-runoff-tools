"""Sensitivity of the river-temperature structure against INEA grab samples (D024).

Usage (inside the project env, from the repository root):
    python tools/ops/temperature_sensitivity.py CONFIG START END OUT_DIR

Runs GR4H + temperature from START (cold start; the first year is warm-up) to END with ERA5 for
three parameter tables (variants), in memory, without touching the operational states:
  V0  D019 production structure: slow-flow source = 1-year running mean, tau_factor 0.25-1
  V1  A2: source running mean 15-90 d, tau_factor 0.25-1
  V2  A2 + B: source running mean 15-90 d, tau_factor 0.5-5
Observations: ANA HidroSerieQA files in data/raw/ana/qa (INEA stations, field
21_Temperatura_Amostra_c, whole degrees; 22_Tempar_c air temperature; sampling hour unknown),
each station compared with the outlet whose catchment contains it (stations are upstream of the
mouths: a location mismatch, not only model error). Model value: daily mean and the mean of
09-15 local time of the sampling day. Writes OUT_DIR/summary.json and per-sample CSV.
"""

from __future__ import annotations

import csv
import glob
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer

from rainfall_runoff import operational as ops
from rainfall_runoff.config import load_config
from rainfall_runoff.providers import era5
from rainfall_runoff.temperature.heat import TemperatureParams

VARIANTS = {
    "V0_D019": {"tau_soil_days": (365.0, 365.0), "tau_factor": (0.25, 1.0)},
    "V1_A2": {"tau_soil_days": (15.0, 90.0), "tau_factor": (0.25, 1.0)},
    "V2_A2B": {"tau_soil_days": (15.0, 90.0), "tau_factor": (0.5, 5.0)},
    "V3_A2B_short": {"tau_soil_days": (15.0, 45.0), "tau_factor": (0.5, 5.0)},
}


def observations(case: ops.Case, t0: np.datetime64, t1: np.datetime64) -> list[dict]:
    inv = {
        s["codigoestacao"]: s for s in json.load(open("data/raw/ana/inventory_RJ.json"))["items"]
    }
    tr = Transformer.from_crs("EPSG:4326", case.crs, always_xy=True)
    out = []
    for f in sorted(glob.glob("data/raw/ana/qa/HidroSerieQA_59*.json")):
        code = Path(f).name.split("_")[1]
        s = inv[code]
        x, y = tr.transform(float(s["Longitude"]), float(s["Latitude"]))
        r, c = rasterio.transform.rowcol(rasterio.Affine(*case.transform), x, y)
        lab = (
            int(case.labels[r, c])
            if 0 <= r < case.labels.shape[0] and 0 <= c < case.labels.shape[1]
            else 0
        )
        if lab == 0:
            continue
        k = case.label_ids.index(lab)
        for it in json.load(open(f)).get("items") or []:
            tw = it.get("21_Temperatura_Amostra_c")
            if tw in (None, ""):
                continue
            day = np.datetime64(it["Data_Hora_Dado"][:10], "D")
            if not (t0 + np.timedelta64(365, "D") <= day.astype("datetime64[s]") < t1):
                continue
            ta = it.get("22_Tempar_c")
            out.append(
                {
                    "code": code,
                    "outlet": case.outlet_ids[k],
                    "k": k,
                    "day": day,
                    "t_obs": float(tw),
                    "t_air_obs": float(ta) if ta not in (None, "") else None,
                }
            )
    return out


def run_variant(cfg, name: str, ranges: dict, t0, t1, obs: list[dict]) -> dict:
    tmp = Path(sys.argv[4]) / f"{name}.csv"
    TemperatureParams.draw(200, seed=20261204, ranges=ranges).write(tmp)
    op = cfg.operational.model_copy(update={"temperature_parameter_table": tmp.resolve()})
    case = ops.load_case(cfg.model_copy(update={"operational": op}))
    want = {(o["k"], o["day"]) for o in obs}
    daily: dict[tuple[int, np.datetime64], list[np.ndarray]] = {}
    clim = np.zeros((12, len(case.outlet_ids)))
    cnt = np.zeros(12)
    state = None
    t = t0
    while t < t1:
        te = min(t + np.timedelta64(24 * 31, "h"), t1)
        g = era5.read_hours(ops.era5_dirs(case), t, te)
        r = ops.step(case, g, state)
        state = r.state
        assert r.temp is not None
        qs = r.q.sum(axis=2)
        tw = np.where(
            qs > 0, (r.q * r.temp).sum(axis=2) / np.where(qs > 0, qs, 1), r.temp.mean(axis=2)
        )
        loc = g.interval_end - np.timedelta64(30, "m") - np.timedelta64(3, "h")
        days = loc.astype("datetime64[D]")
        hours = (loc - days).astype("timedelta64[m]").astype(int) / 60
        if t >= t0 + np.timedelta64(365, "D"):
            mo = g.interval_end.astype("datetime64[M]").astype(int) % 12
            for m in np.unique(mo):
                clim[m] += tw[mo == m].sum(axis=0)
                cnt[m] += (mo == m).sum()
        for k, d in want:
            sel = days == d
            if sel.any():
                day_sel = sel & (hours >= 9) & (hours <= 15)
                daily.setdefault((k, d), []).append(
                    np.stack([r.temp[sel, k, :].mean(axis=0), r.temp[day_sel, k, :].mean(axis=0)])
                )
        t = te
    rows = []
    for o in obs:
        v = daily.get((o["k"], o["day"]))
        if not v:
            continue
        a = np.concatenate([x[:, None, :] for x in v], axis=1).mean(axis=1)  # (2, M)
        rows.append({**o, "m_daily": a[0], "m_day": a[1]})
    obs_t = np.array([x["t_obs"] for x in rows])
    res = {"n": len(rows), "params": {k: list(v) for k, v in ranges.items()}}
    for key in ("m_daily", "m_day"):
        mem = np.array([x[key] for x in rows])  # (N, M)
        ens = mem.mean(axis=1)
        mon = np.array([x["day"].astype("datetime64[M]").astype(int) % 12 + 1 for x in rows])
        summer, winter = np.isin(mon, (12, 1, 2, 3)), np.isin(mon, (6, 7, 8))
        res[key] = {
            "bias": float(np.mean(ens - obs_t)),
            "rmse": float(np.sqrt(np.mean((ens - obs_t) ** 2))),
            "r": float(np.corrcoef(ens, obs_t)[0, 1]),
            "summer_minus_winter_obs": float(obs_t[summer].mean() - obs_t[winter].mean()),
            "summer_minus_winter_model": float(ens[summer].mean() - ens[winter].mean()),
            "member_rmse": np.sqrt(np.mean((mem - obs_t[:, None]) ** 2, axis=0)).round(3).tolist(),
        }
    tp = TemperatureParams.read(tmp)
    res["members"] = {
        "tau_soil_days": tp.tau_soil_days.round(2).tolist(),
        "tau_factor": tp.tau_factor.round(3).tolist(),
        "shade": tp.shade.round(3).tolist(),
        "depth_coef": tp.depth_coef.round(3).tolist(),
    }
    res["climatology_bay_outlets"] = {
        o: (clim[:, k] / np.maximum(cnt, 1)).round(2).tolist()
        for k, o in enumerate(case.outlet_ids)
    }
    with open(Path(sys.argv[4]) / f"{name}_samples.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["code", "outlet", "day", "t_obs", "t_air_obs", "model_daily", "model_09_15"])
        for x in rows:
            w.writerow(
                [
                    x["code"],
                    x["outlet"],
                    str(x["day"]),
                    x["t_obs"],
                    x["t_air_obs"],
                    round(float(x["m_daily"].mean()), 2),
                    round(float(x["m_day"].mean()), 2),
                ]
            )
    return res


def main() -> int:
    cfg = load_config(sys.argv[1])
    t0 = np.datetime64(sys.argv[2], "s")
    t1 = np.datetime64(sys.argv[3], "s")
    out = Path(sys.argv[4])
    out.mkdir(parents=True, exist_ok=True)
    case = ops.load_case(cfg)
    obs = observations(case, t0, t1)
    print("samples", len(obs), "stations", len({o["code"] for o in obs}))
    only = sys.argv[5:] or list(VARIANTS)
    for name in only:
        res = run_variant(cfg, name, VARIANTS[name], t0, t1, obs)
        (out / f"{name}.json").write_text(json.dumps(res), "utf-8")
        print(
            name,
            {
                k: {kk: round(vv, 2) for kk, vv in res[k].items() if kk != "member_rmse"}
                for k in ("m_daily", "m_day")
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
