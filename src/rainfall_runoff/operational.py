"""Operational hindcast + forecast chain (D018, Roadmap Gate 6).

One cycle (``rrt ops-cycle CONFIG``):

1. **ERA5 update** — fetch missing days up to ``today - era5_latency_days`` from the CDS
   time-series product (a failure is logged; the chain continues with a longer bridge).
2. **Hindcast** — from the latest stored ERA5 state to the last complete ERA5 hour, in
   monthly chunks; ensemble statistics are stored per month and a new state is saved.
   Only ERA5-driven states are ever stored (``state_dir/era5_<time>.npz``).
3. **Forecast cycle** — the newest GFS cycle (00/06/12/18 UTC) whose leads 0..H are all
   published, searching back ``max_cycle_age_hours``; an older cycle is a ``degraded`` run.
4. **Bridge** — intervals from the ERA5 end to the cycle time come from leads 1–6 of each
   past cycle (fallback: leads 7–12 of the cycle before, flagged ``fallback_bridge``).
   Anything not covered stops the run. Bridge/forecast states are never saved.
5. **Product** — standard discharge product (``rrt-discharge-csv/1``; ``/2`` with river
   water temperature when ``temperature_parameter_table`` is configured, D019) with the last
   ``hindcast_days_in_product`` days of ERA5, the bridge and the forecast, labelled by
   ``forcing_kind``; ``status.json`` and a log file per run. Exit status: 0 ok,
   3 degraded (older cycle or fallback bridge), 2 failed, 4 another cycle holds the lock
   (``state_dir/.lock``; nothing done).

All times are naive UTC ``numpy.datetime64`` internally. Missing forcing is never zero.
"""

from __future__ import annotations

import csv
import fcntl
import hashlib
import json
import logging
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import rasterio

from rainfall_runoff.config import CaseConfig, OperationalConfig
from rainfall_runoff.export.discharge import T_NAMES, DischargeStats, iso, write_product
from rainfall_runoff.forcing.meteo import (
    CatchmentForcing,
    CatchmentMeteo,
    GriddedHours,
    catchment_forcing,
    catchment_meteo,
)
from rainfall_runoff.forcing.weights import area_weights
from rainfall_runoff.models.gr4h import GR4HState, mass_balance_residual
from rainfall_runoff.models.impervious import run_gr4h_impervious
from rainfall_runoff.parameters import read_table
from rainfall_runoff.providers import era5, gfs, ifs
from rainfall_runoff.temperature.heat import TemperatureParams, TemperatureState, run_temperature

log = logging.getLogger("rrt.ops")
H = np.timedelta64(1, "h")
CHUNK_HOURS = 24 * 31
MASS_TOL_MM = 1e-6
KEEP_STATES = 14


class OpsError(RuntimeError):
    pass


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _t(dt: datetime) -> np.datetime64:
    return np.datetime64(dt.astimezone(UTC).replace(tzinfo=None), "s")


def _dt(t: np.datetime64) -> datetime:
    return datetime.fromisoformat(str(np.datetime64(t, "s"))).replace(tzinfo=UTC)


@dataclass
class Case:
    cfg: CaseConfig
    op: OperationalConfig
    outlet_ids: list[str]
    outlet_rows: list[dict[str, str]]
    labels: npt.NDArray[np.int_]
    label_ids: list[int]
    transform: tuple[float, float, float, float, float, float]
    crs: str
    area_km2: npt.NDArray[np.float64]
    params: dict[str, npt.NDArray[np.float64]]  # (K, M)
    members: int
    fingerprint: dict[str, str]
    temperature: TemperatureParams | None = None  # (M,) per member, D019
    tc_hours: npt.NDArray[np.float64] | None = None  # (K,)
    withdrawal_m3s: npt.NDArray[np.float64] | None = None  # (K,) D020; None if none configured
    outlet_flags: dict[str, list[str]] = field(default_factory=dict)
    _weights: dict[tuple[float, ...], npt.NDArray[np.float64]] = field(default_factory=dict)

    def path(self, p: Path) -> Path:
        return self.cfg.resolve(p)

    def weights(self, g: GriddedHours) -> npt.NDArray[np.float64]:
        key = (*g.lat.round(4).tolist(), -999.0, *g.lon.round(4).tolist())
        if key not in self._weights:
            self._weights[key] = area_weights(
                self.labels, self.transform, self.crs, g.lat, g.lon, self.label_ids
            )
        return self._weights[key]


def load_case(cfg: CaseConfig) -> Case:
    if cfg.operational is None:
        raise OpsError("configuration has no 'operational' section")
    op = cfg.operational
    if cfg.region.outlet_inventory is None:
        raise OpsError("region.outlet_inventory is required")
    with open(cfg.resolve(cfg.region.outlet_inventory), newline="", encoding="utf-8") as fh:
        inv = {r["outlet_id"]: r for r in csv.DictReader(fh)}
    tab_path = cfg.resolve(op.catchments_table)
    with open(tab_path, newline="", encoding="utf-8") as fh:
        cat = list(csv.DictReader(fh))
    ids = [r["outlet_id"] for r in cat]
    missing = [k for k in ids if k not in inv]
    if missing:
        raise OpsError(f"outlets not in the inventory: {missing}")
    rows = [{**inv[r["outlet_id"]], **r} for r in cat]
    with rasterio.open(cfg.resolve(op.catchments_raster)) as src:
        labels = src.read(1)
        a_, b_, c_, d_, e_, f_ = tuple(src.transform)[:6]
        transform = (a_, b_, c_, d_, e_, f_)
        crs = str(src.crs)
        cell_km2 = abs(src.transform.a * src.transform.e) / 1e6
    label_ids = [int(r["label"]) for r in cat]
    area = np.array([(labels == lid).sum() * cell_km2 for lid in label_ids])
    table_area = np.array([float(r["area_km2"]) for r in cat])
    if np.any(np.abs(area - table_area) > 0.01 * table_area + 0.01):
        raise OpsError("catchment raster and table areas disagree")
    ptab_path = cfg.resolve(op.parameter_table)
    table = read_table(ptab_path)
    params = table.for_outlets(
        [float(r["tc_kirpich_h"]) for r in cat],
        [float(r["imp_lo"]) for r in cat],
        [float(r["imp_hi"]) for r in cat],
    )
    fp = {
        "parameter_table_sha256": _sha(ptab_path),
        "catchments_table_sha256": _sha(tab_path),
        "catchments_raster_sha256": _sha(cfg.resolve(op.catchments_raster)),
    }
    for oid, rel in sorted(op.outlet_parameter_tables.items()):  # D021
        if oid not in ids:
            raise OpsError(f"outlet parameter table for unknown outlet {oid}")
        opath = cfg.resolve(rel)
        own = read_table(opath)
        if own.size != table.size:
            raise OpsError(
                f"{oid}: outlet parameter table has {own.size} members, not {table.size}"
            )
        j = ids.index(oid)
        r = cat[j]
        one = own.for_outlets(
            [float(r["tc_kirpich_h"])], [float(r["imp_lo"])], [float(r["imp_hi"])]
        )
        for key in params:
            params[key][j] = one[key][0]
        fp[f"outlet_parameter_table_sha256:{oid}"] = _sha(opath)
    withdrawal = None
    flags: dict[str, list[str]] = {}
    if op.withdrawals:
        withdrawal = np.zeros(len(ids))
        for wd in op.withdrawals:
            if wd.outlet_id not in ids:
                raise OpsError(f"withdrawal {wd.name} on unknown outlet {wd.outlet_id}")
            withdrawal[ids.index(wd.outlet_id)] += wd.rate_m3s
            flags.setdefault(wd.outlet_id, ["net_of_withdrawal"])
        fp["withdrawals"] = json.dumps(
            [w.model_dump(include={"outlet_id", "name", "rate_m3s"}) for w in op.withdrawals],
            sort_keys=True,
        )
    tparams = None
    if op.temperature_parameter_table is not None:
        tpath = cfg.resolve(op.temperature_parameter_table)
        tparams = TemperatureParams.read(tpath)
        if tparams.size != table.size:
            raise OpsError("temperature and discharge parameter tables differ in members")
        fp["temperature_parameter_table_sha256"] = _sha(tpath)
    tc = np.array([float(r["tc_kirpich_h"]) for r in cat])
    return Case(
        cfg,
        op,
        ids,
        rows,
        labels,
        label_ids,
        transform,
        crs,
        area,
        params,
        table.size,
        fp,
        temperature=tparams,
        tc_hours=tc,
        withdrawal_m3s=withdrawal,
        outlet_flags=flags,
    )


# ---------------------------------------------------------------- model and states


def forcing_for(case: Case, g: GriddedHours) -> CatchmentForcing:
    cf = catchment_forcing(g, case.weights(g))
    bad = ~np.isfinite(cf.precip_mm) | ~np.isfinite(cf.pet_mm)
    if np.any(bad):
        first = g.interval_end[np.nonzero(bad.any(axis=1))[0][0]]
        raise OpsError(f"{g.source}: {int(bad.any(axis=1).sum())} hour(s) missing from {first}")
    return cf


def meteo_for(case: Case, g: GriddedHours) -> CatchmentMeteo:
    cm = catchment_meteo(g, case.weights(g))
    for name in ("t_air_c", "t_dew_c", "wind_ms", "sw_wm2", "lw_wm2", "p_kpa"):
        if not np.all(np.isfinite(getattr(cm, name))):
            raise OpsError(f"{g.source}: {name} missing for a catchment")
    return cm


@dataclass(frozen=True)
class ModelState:
    gr4h: GR4HState
    temp: TemperatureState | None = None


@dataclass(frozen=True)
class StepResult:
    q: npt.NDArray[np.float64]  # (T, K, M) m³/s
    temp: npt.NDArray[np.float64] | None  # (T, K, M) °C
    state: ModelState
    limited: npt.NDArray[np.bool_] | None = None  # (T, K) some member below the withdrawal


def step(case: Case, g: GriddedHours, state: ModelState | None) -> StepResult:
    """Discharge and (if configured) water temperature for the hours of ``g``."""
    cf = forcing_for(case, g)
    q, q_slow, st = simulate(case, cf, state.gr4h if state else None)
    limited = None
    if case.withdrawal_m3s is not None:  # D020: abstraction, floored at zero
        w = case.withdrawal_m3s[None, :, None]
        limited = np.any((q < w) & (w > 0), axis=2)
        short = np.maximum(w - q, 0.0)
        if np.any(short > 0):
            log.info(
                "%s: withdrawal limited in %d member-hours, shortfall %.0f m3",
                g.source,
                int((short > 0).sum()),
                float(short.sum() * 3600.0),
            )
        q_net = np.maximum(q - w, 0.0)
        q_slow = np.minimum(q_slow, q_net)
        q = q_net
    if case.temperature is None:
        return StepResult(q, None, ModelState(st), limited)
    if state is not None and state.temp is None:
        raise OpsError("stored state has no temperature state; spin up again (new state_dir)")
    cm = meteo_for(case, g)
    k, m = len(case.outlet_ids), case.members
    nt = q.shape[0]

    def rep(a: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
        return np.repeat(a, m, axis=1)  # (T, K) -> (T, K*M), outlet-major

    assert case.tc_hours is not None
    tp = case.temperature
    res = run_temperature(
        rep(cm.t_air_c),
        rep(cm.t_dew_c),
        rep(cm.wind_ms),
        rep(cm.sw_wm2),
        rep(cm.lw_wm2),
        rep(cm.p_kpa),
        rep(cf.precip_mm),
        q.reshape(nt, k * m),
        q_slow.reshape(nt, k * m),
        np.repeat(case.tc_hours, m),
        case.params["x4"].ravel(),
        TemperatureParams(
            *(
                np.tile(getattr(tp, n), k)
                for n in ("shade", "tau_factor", "depth_coef", "tau_soil_days")
            )
        ),
        state=state.temp if state else None,
    )
    return StepResult(q, res.t_mean.reshape(nt, k, m), ModelState(st, res.state_end), limited)


def simulate(
    case: Case, cf: CatchmentForcing, state: GR4HState | None
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], GR4HState]:
    """Discharge and its slow (routing-store) part, (T, K, M) in m³/s, and the end state."""
    k, m = len(case.outlet_ids), case.members
    p = np.repeat(cf.precip_mm, m, axis=1)  # (T, K*M), outlet-major
    e = np.repeat(cf.pet_mm, m, axis=1)
    pr = case.params
    res = run_gr4h_impervious(
        p,
        e,
        pr["x1"].ravel(),
        pr["x2"].ravel(),
        pr["x3"].ravel(),
        pr["x4"].ravel(),
        pr["f_imp"].ravel(),
        state=state,
    )
    resid = np.abs(mass_balance_residual(p, res)).max()
    if not resid < MASS_TOL_MM * max(1.0, float(p.sum(axis=0).max())):
        raise OpsError(f"mass-balance residual {resid:.3g} mm")
    scale = case.area_km2[None, :, None] / 3.6
    q = res.q.reshape(-1, k, m) * scale
    assert res.state_end is not None and res.q_routed is not None
    return q, res.q_routed.reshape(-1, k, m) * scale, res.state_end


def _state_files(case: Case) -> list[Path]:
    return sorted(
        f for f in case.path(case.op.state_dir).glob("era5_*.npz") if f.name.count(".") == 1
    )


def _temp_file(f: Path) -> Path:
    return f.with_name(f.stem + ".temp.npz")


def latest_state(case: Case) -> tuple[np.datetime64, ModelState | None]:
    for f in reversed(_state_files(case)):
        if not f.with_suffix(".json").exists():
            raise OpsError(f"{f.name}: state without metadata")
        meta = json.loads(f.with_suffix(".json").read_text("utf-8"))
        if {k: meta.get(k) for k in case.fingerprint} != case.fingerprint:
            raise OpsError(f"{f.name}: state made with other parameters or catchments")
        temp = None
        if case.temperature is not None:
            if not _temp_file(f).exists():
                raise OpsError(f"{f.name}: no temperature state")
            temp = TemperatureState.load(_temp_file(f))
        return np.datetime64(meta["time_utc"].rstrip("Z"), "s"), ModelState(GR4HState.load(f), temp)
    return _t(case.op.spinup_start_utc), None


def save_state(case: Case, t: np.datetime64, st: ModelState) -> Path:
    d = case.path(case.op.state_dir)
    d.mkdir(parents=True, exist_ok=True)
    stem = "era5_" + str(np.datetime64(t, "h")).replace("-", "").replace(":", "")
    f = d / f"{stem}.npz"
    meta = {"time_utc": iso(t), "forcing": "era5", "members": case.members, **case.fingerprint}
    tmp = f.with_suffix(".json.part")
    tmp.write_text(json.dumps(meta, indent=1), "utf-8")
    tmp.replace(f.with_suffix(".json"))  # metadata first: an .npz never exists without it
    if st.temp is not None:
        st.temp.save(_temp_file(f))  # before the GR4H file, which marks the state complete
    st.gr4h.save(f)
    for old in _state_files(case)[:-KEEP_STATES]:
        old.unlink()
        old.with_suffix(".json").unlink(missing_ok=True)
        _temp_file(old).unlink(missing_ok=True)
    return f


# ---------------------------------------------------------------- hindcast statistics


def _month_file(case: Case, month: np.datetime64) -> Path:
    return (
        case.path(case.op.output_dir) / "hindcast" / f"era5_stats_{str(month).replace('-', '')}.npz"
    )


def _fp_text(case: Case) -> str:
    return json.dumps(case.fingerprint, sort_keys=True)


def _check_stats_fingerprint(case: Case, f: Path, z: Any) -> None:
    """Statistics from other parameter/catchment/temperature tables are never mixed."""
    if "fingerprint" not in z.files or str(z["fingerprint"]) != _fp_text(case):
        raise OpsError(f"{f.name}: hindcast statistics made with other tables; new output_dir")


def store_hindcast(case: Case, st: DischargeStats) -> None:
    months = st.interval_end.astype("datetime64[M]")
    for mo in np.unique(months):
        sel = months == mo
        f = _month_file(case, mo)
        f.parent.mkdir(parents=True, exist_ok=True)
        names = ("mean", "p10", "p50", "p90") + (T_NAMES if st.has_temperature else ())
        names += ("limited",) if st.limited is not None else ()
        new = {n: getattr(st, n)[sel] for n in names}
        ends = st.interval_end[sel]
        if f.exists():
            with np.load(f) as z:
                _check_stats_fingerprint(case, f, z)
                if set(new) != set(z.files) - {"ends", "n_members", "fingerprint"}:
                    raise OpsError(f"{f.name}: stored statistics have other variables")
                keep = ~np.isin(z["ends"], ends)
                ends = np.concatenate([z["ends"][keep], ends])
                new = {n: np.concatenate([z[n][keep], new[n]]) for n in new}
            order = np.argsort(ends)
            ends = ends[order]
            new = {n: v[order] for n, v in new.items()}
        tmp = f.with_suffix(".part.npz")
        np.savez(tmp, ends=ends, n_members=st.n_members, fingerprint=_fp_text(case), **new)
        tmp.replace(f)


def load_hindcast(case: Case, t0: np.datetime64, t1: np.datetime64) -> DischargeStats | None:
    """Stored ERA5 statistics for intervals ending in (t0, t1]; None if incomplete."""
    want = np.arange(t0 + H, t1 + H, H)
    if want.size == 0:
        return None
    names = ("ends", "mean", "p10", "p50", "p90") + (T_NAMES if case.temperature else ())
    names += ("limited",) if case.withdrawal_m3s is not None else ()
    parts: dict[str, list[np.ndarray]] = {n: [] for n in names}
    nm = None
    for mo in np.unique(want.astype("datetime64[M]")):
        f = _month_file(case, mo)
        if not f.exists():
            return None
        with np.load(f) as z:
            _check_stats_fingerprint(case, f, z)
            if set(names) - set(z.files):
                return None
            sel = np.isin(z["ends"], want)
            for n in parts:
                parts[n].append(z[n][sel])
            nm = int(z["n_members"])
    ends = np.concatenate(parts["ends"])
    if ends.size != want.size:
        return None
    return DischargeStats(
        interval_end=ends,
        mean=np.concatenate(parts["mean"]),
        p10=np.concatenate(parts["p10"]),
        p50=np.concatenate(parts["p50"]),
        p90=np.concatenate(parts["p90"]),
        n_members=int(nm or 0),
        forcing_kind=["era5"] * ends.size,
        reference_time=[None] * ends.size,
        flags=[""] * ends.size,
        limited=np.concatenate(parts["limited"]) if "limited" in names else None,
        **{n: np.concatenate(parts[n]) for n in names if n in T_NAMES},
    )


def era5_dirs(case: Case) -> list[Path]:
    dirs = [case.path(d) for d in case.op.era5_dirs]
    up = case.path(case.op.era5_update_dir)
    return dirs if up in dirs else [*dirs, up]


def update_era5(case: Case, now: datetime) -> str:
    """Fetch ERA5 days after the last complete hour on disk, up to now - latency."""
    t_state, _ = latest_state(case)
    end = era5.available_end(era5_dirs(case), t_state) or t_state
    # whole days are requested; a partly delivered day is requested again (duplicate hours
    # resolve to the complete record, providers/era5.py)
    first = (end + H).astype("datetime64[D]")
    last = np.datetime64(_t(now), "D") - np.timedelta64(case.op.era5_latency_days, "D")
    if last < first:
        return f"ERA5 up to date on disk ({iso(end)})"
    try:
        f = era5.fetch_timeseries(
            case.path(case.op.era5_update_dir), str(first), str(last), case.op.bbox_nwse
        )
    except Exception as exc:  # logged, not fatal: the bridge covers the gap if possible
        log.warning("ERA5 fetch %s..%s failed: %s", first, last, exc)
        return f"ERA5 fetch failed ({type(exc).__name__})"
    return f"ERA5 fetched {first}..{last} -> {f.name if f else 'exists'}"


def run_hindcast(case: Case) -> np.datetime64:
    """Advance the stored ERA5 state to the last complete ERA5 hour; returns that hour."""
    t, state = latest_state(case)
    end = era5.available_end(era5_dirs(case), t)
    if end is None or end <= t:
        log.info("hindcast: no new ERA5 after %s", iso(t))
        return t
    log.info("hindcast: %s -> %s", iso(t), iso(end))
    while t < end:
        t1 = min(t + np.timedelta64(CHUNK_HOURS, "h"), end)
        g = era5.read_hours(era5_dirs(case), t, t1)
        r = step(case, g, state)
        state = r.state
        n = g.interval_end.size
        store_hindcast(
            case,
            DischargeStats.from_members(
                g.interval_end, r.q, ["era5"] * n, [None] * n, temp=r.temp, limited=r.limited
            ),
        )
        save_state(case, t1, state)  # after the statistics: a restart never skips stored hours
        t = t1
    return end


# ---------------------------------------------------------------- GFS cycle and bridge


def _floor6(t: np.datetime64) -> np.datetime64:
    h = np.datetime64(t, "h")
    out: np.datetime64 = (h - np.timedelta64(int(str(h)[11:13]) % 6, "h")).astype("datetime64[s]")
    return out


def _provider_root(case: Case, provider: str) -> Path:
    if provider == "ifs":
        if case.op.ifs_dir is None:
            raise OpsError("forecast_provider ifs needs operational.ifs_dir")
        return case.path(case.op.ifs_dir)
    return case.path(case.op.gfs_dir)


def _complete(case: Case, cycle: datetime, leads: range, provider: str = "gfs") -> bool:
    root = _provider_root(case, provider)
    if provider == "ifs":  # D022: 3-hourly steps bracketing the hourly leads
        try:
            rep = ifs.fetch_cycle(root, cycle, ifs.steps_for_leads(leads), _box(case))
        except Exception as exc:  # any IFS problem: treat as missing, so GFS can stand in
            log.warning("IFS %s unusable: %s", gfs.cycle_tag(cycle), exc)
            return False
    else:
        rep = gfs.fetch_cycle(root, cycle, leads, _box(case))
    gfs.write_cycle_report(root, rep)
    if rep.missing:
        log.info("%s %s: missing %s", provider, gfs.cycle_tag(cycle), rep.missing[:5])
    return rep.complete


def _read(case: Case, provider: str, cycle: datetime, leads: range) -> GriddedHours:
    root = _provider_root(case, provider)
    if provider == "ifs":
        return ifs.read_cycle(root, cycle, leads)
    return gfs.read_cycle(root, cycle, leads)


def _providers(case: Case) -> list[str]:
    """Preferred forecast provider first, GFS as fallback (D022)."""
    return ["ifs", "gfs"] if case.op.forecast_provider == "ifs" else ["gfs"]


def _box(case: Case) -> gfs.BBox:
    return gfs.BBox(*case.op.bbox_nwse)


def choose_cycle(case: Case, now: datetime) -> tuple[datetime, bool]:
    """(cycle, degraded) — newest cycle with leads 0..H published (first provider)."""
    c, degraded, _ = choose_forecast(case, now)
    return c, degraded


PUBLICATION_DELAY_H = {"gfs": 3.5, "ifs": 7.0}  # IFS 12 UTC complete by 20:27 UTC (D022)


def choose_forecast(case: Case, now: datetime) -> tuple[datetime, bool, str]:
    """(cycle, old, provider): newest complete cycle of the preferred provider, else GFS.
    ``old`` is True when the cycle is older than the provider's normal publication delay."""
    leads = range(0, case.op.forecast_hours + 1)
    provs = _providers(case)
    for p in provs:
        cands = gfs.latest_cycles(
            now, back_hours=case.op.max_cycle_age_hours, delay_hours=PUBLICATION_DELAY_H[p]
        )
        for i, c in enumerate(cands):
            if _complete(case, c, leads, p):
                # the newest or the one before is the normal publication delay
                return c, i > 1, p
        if p != provs[-1]:
            log.warning("no complete %s cycle; trying %s", p, provs[-1])
    raise OpsError(
        f"no complete {'/'.join(provs).upper()} cycle within {case.op.max_cycle_age_hours} h"
    )


@dataclass(frozen=True)
class Segment:
    cycle: datetime
    leads: range
    kind: str
    flag: str
    provider: str = "gfs"


def plan_bridge(case: Case, t_era5: np.datetime64, cycle: datetime) -> list[Segment]:
    """Segments covering intervals ending t_era5+1h ... cycle (inclusive)."""
    tc = _t(cycle)
    if t_era5 > tc:
        raise OpsError(f"ERA5 end {iso(t_era5)} is after the GFS cycle {iso(tc)}")
    if tc - t_era5 > np.timedelta64(case.op.bridge_max_days, "D"):
        raise OpsError(
            f"bridge longer than {case.op.bridge_max_days} days ({iso(t_era5)} to {iso(tc)})"
        )
    segs = []
    b = _floor6(t_era5)
    while b < tc:
        first = int((max(b, t_era5) - b) / H) + 1
        last = int((min(b + np.timedelta64(6, "h"), tc) - b) / H)
        bdt = _dt(b)
        prev = bdt - timedelta(hours=6)
        provs = _providers(case)
        for p in provs:
            extra = [] if p == provs[0] else ["gfs_fallback"]
            if _complete(case, bdt, range(first - 1, last + 1), p):
                flag = ";".join(extra)
                segs.append(Segment(bdt, range(first, last + 1), f"{p}_bridge", flag, p))
                break
            if _complete(case, prev, range(first + 5, last + 7), p):
                flag = ";".join(["fallback_bridge", *extra])
                segs.append(Segment(prev, range(first + 6, last + 7), f"{p}_bridge", flag, p))
                break
        else:
            raise OpsError(f"bridge cycle {gfs.cycle_tag(bdt)} and its fallback are missing")
        b = b + np.timedelta64(6, "h")
    return segs


def run_forecast(
    case: Case, t_era5: np.datetime64, cycle: datetime, provider: str = "gfs"
) -> tuple[DischargeStats, list[str]]:
    t_state, state = latest_state(case)
    if state is None:
        raise OpsError("no ERA5 state; run the hindcast first")
    if t_state != t_era5:
        raise OpsError("latest ERA5 state does not match the ERA5 end")
    segs = plan_bridge(case, t_era5, cycle)
    fflag = "gfs_fallback" if provider != _providers(case)[0] else ""
    fleads = range(1, case.op.forecast_hours + 1)
    segs.append(Segment(cycle, fleads, f"{provider}_forecast", fflag, provider))
    parts = []
    notes = []
    for s in segs:
        g = _read(case, s.provider, s.cycle, s.leads)
        r = step(case, g, state)
        state = r.state  # bridge/forecast states are never saved
        n = g.interval_end.size
        ref = _t(s.cycle)
        parts.append(
            DischargeStats.from_members(
                g.interval_end,
                r.q,
                [s.kind] * n,
                [ref] * n,
                [s.flag] * n,
                temp=r.temp,
                limited=r.limited,
            )
        )
        span = f"f{s.leads.start:03d}-f{s.leads.stop - 1:03d}"
        notes.append(f"{s.kind} {gfs.cycle_tag(s.cycle)} {span} {s.flag}".strip())
    return DischargeStats.concat(parts), notes


# ---------------------------------------------------------------- the cycle


def _git_revision(root: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "describe", "--always", "--dirty"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return out.stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def _setup_log(case: Case, run_id: str) -> Path:
    d = case.path(case.op.log_dir)
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"ops_{run_id}.log"
    h = logging.FileHandler(f, encoding="utf-8")
    fmt = logging.Formatter("%(asctime)sZ %(levelname)s %(message)s")
    fmt.converter = time.gmtime  # this handler only; global logging is untouched
    h.setFormatter(fmt)
    log.addHandler(h)
    log.setLevel(logging.INFO)
    return f


def _model_text(case: Case) -> str:
    text = "GR4H + directly connected impervious fraction (D002, D015)"
    if case.temperature is not None:
        text += "; water temperature: lumped heat budget, unvalidated (D019)"
    for w in case.op.withdrawals:
        text += f"; minus {w.name} {w.rate_m3s:g} m3/s at {w.outlet_id} (D020)"
    for oid in sorted(case.op.outlet_parameter_tables):
        text += f"; own parameter table at {oid} (D021)"
    return text


def _decisions(case: Case) -> list[str]:
    out = ["D002", "D003", "D015", "D018"] + (["D019"] if case.temperature else [])
    tsoil = case.temperature.tau_soil_days if case.temperature is not None else None
    out += ["D024"] if tsoil is not None and float(tsoil.max()) < 365.0 else []
    out += ["D020"] if case.op.withdrawals else []
    out += ["D021"] if case.op.outlet_parameter_tables else []
    out += ["D022"] if case.op.forecast_provider == "ifs" else []
    return out


def ops_cycle(cfg: CaseConfig, now: datetime | None = None, fetch_era5: bool = True) -> int:
    now = now or datetime.now(UTC)
    run_id = now.strftime("%Y%m%dT%H%M%SZ")
    case = load_case(cfg)
    lock_path = case.path(case.op.state_dir) / ".lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock = open(lock_path, "w")  # noqa: SIM115 - held for the whole cycle
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        print("another operational cycle is running; nothing done", file=sys.stderr)
        return 4
    try:
        return _ops_cycle_locked(cfg, case, now, run_id, fetch_era5)
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


def _ops_cycle_locked(
    cfg: CaseConfig, case: Case, now: datetime, run_id: str, fetch_era5: bool
) -> int:
    logf = _setup_log(case, run_id)
    out_root = case.path(case.op.output_dir)
    status: dict[str, Any] = {"run_id": run_id, "started_utc": iso(_t(now)), "log": str(logf)}
    code = 0
    try:
        if fetch_era5:
            msg = update_era5(case, now)
            log.info(msg)
            status["era5_fetch"] = msg
        t_era5 = run_hindcast(case)
        status["era5_end_utc"] = iso(t_era5)
        cycle, old, provider = choose_forecast(case, now)
        if provider == "gfs":
            status["gfs_cycle_utc"] = iso(_t(cycle))  # key kept for compatibility
        status["forecast_provider"] = provider
        status["forecast_cycle_utc"] = iso(_t(cycle))
        fc, notes = run_forecast(case, t_era5, cycle, provider)
        degraded = old or provider != _providers(case)[0]
        if old:  # an older cycle than normal: say so on every forecast row
            for i, kind in enumerate(fc.forcing_kind):
                if kind.endswith("_forecast"):
                    fc.flags[i] = ";".join(x for x in (fc.flags[i], "old_cycle") if x)
        degraded = degraded or any("fallback" in n for n in notes)
        parts = []
        nd = case.op.hindcast_days_in_product
        if nd:
            hc = load_hindcast(case, t_era5 - np.timedelta64(nd, "D"), t_era5)
            if hc is None:
                raise OpsError("stored ERA5 statistics incomplete for the product window")
            parts.append(hc)
        stats = DischargeStats.concat([*parts, fc])
        prod = out_root / "cycles" / gfs.cycle_tag(cycle)
        meta = {
            "case_id": cfg.case_id,
            "run_id": run_id,
            "created_utc": iso(np.datetime64(datetime.now(UTC).replace(tzinfo=None), "s")),
            "model": _model_text(case),
            "parameters": "regional ensemble, D018 item 4; all outlets unvalidated unless listed",
            "forcing": {
                "era5_end_utc": iso(t_era5),
                **({"gfs_cycle_utc": iso(_t(cycle))} if provider == "gfs" else {}),
                "forecast_provider": provider,
                "forecast_cycle_utc": iso(_t(cycle)),
                "segments": notes,
            },
            "decisions": _decisions(case),
            "git_revision": _git_revision(Path(__file__).resolve().parents[2]),
            **case.fingerprint,
            "degraded": degraded,
        }
        outlets = [
            {**r, "area_km2_model": f"{a:.4f}"}
            for r, a in zip(case.outlet_rows, case.area_km2, strict=True)
        ]
        paths = write_product(
            prod,
            stats,
            case.outlet_ids,
            outlets,
            meta,
            validated=set(case.op.validated_outlets),
            outlet_flags=case.outlet_flags,
        )
        status["product"] = {k: str(v) for k, v in paths.items()}
        code = 3 if degraded else 0
        status["status"] = "degraded" if degraded else "ok"
        log.info("product %s (%s)", prod, status["status"])
    except Exception as exc:
        log.exception("cycle failed")
        status["status"] = "failed"
        status["error"] = f"{type(exc).__name__}: {exc}"
        code = 2
    status["finished_utc"] = iso(np.datetime64(datetime.now(UTC).replace(tzinfo=None), "s"))
    out_root.mkdir(parents=True, exist_ok=True)
    tmp = out_root / "status.json.part"
    tmp.write_text(json.dumps(status, indent=1), "utf-8")
    tmp.replace(out_root / "status.json")
    for h in list(log.handlers):
        log.removeHandler(h)
        h.close()
    return code


def export_hindcast(cfg: CaseConfig, start: datetime, end: datetime, out: Path) -> dict[str, Path]:
    """Standard product from stored ERA5 statistics for intervals ending in (start, end]."""
    case = load_case(cfg)
    st = load_hindcast(case, _t(start), _t(end))
    if st is None:
        raise OpsError("stored ERA5 statistics do not cover the requested period")
    outlets = [
        {**r, "area_km2_model": f"{a:.4f}"}
        for r, a in zip(case.outlet_rows, case.area_km2, strict=True)
    ]
    meta = {
        "case_id": cfg.case_id,
        "model": _model_text(case),
        "parameters": "regional ensemble, D018 item 4",
        "decisions": _decisions(case),
        **case.fingerprint,
    }
    return write_product(
        out,
        st,
        case.outlet_ids,
        outlets,
        meta,
        validated=set(case.op.validated_outlets),
        outlet_flags=case.outlet_flags,
    )


def clean_local(cfg: CaseConfig, keep_days: int, now: datetime | None = None) -> list[Path]:
    """Delete local cycle products and GFS/IFS cycle caches older than ``keep_days`` (by the
    cycle time in the folder name). Hindcast statistics, states and ERA5 are never touched."""
    case_op = cfg.operational
    if case_op is None:
        raise OpsError("configuration has no 'operational' section")
    now = now or datetime.now(UTC)
    roots = [cfg.resolve(case_op.output_dir) / "cycles", cfg.resolve(case_op.gfs_dir)]
    if case_op.ifs_dir is not None:
        roots.append(cfg.resolve(case_op.ifs_dir))
    removed = []
    for root in roots:
        if not root.is_dir():
            continue
        for d in sorted(root.iterdir()):
            try:
                t = datetime.strptime(d.name, "%Y%m%d%H").replace(tzinfo=UTC)
            except ValueError:
                continue
            if d.is_dir() and now - t > timedelta(days=keep_days):
                import shutil

                shutil.rmtree(d)
                removed.append(d)
    return removed
