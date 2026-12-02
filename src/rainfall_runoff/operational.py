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
5. **Product** — standard discharge product (``rrt-discharge-csv/1``) with the last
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
from rainfall_runoff.export.discharge import DischargeStats, iso, write_product
from rainfall_runoff.forcing.meteo import CatchmentForcing, GriddedHours, catchment_forcing
from rainfall_runoff.forcing.weights import area_weights
from rainfall_runoff.models.gr4h import GR4HState, mass_balance_residual
from rainfall_runoff.models.impervious import run_gr4h_impervious
from rainfall_runoff.parameters import read_table
from rainfall_runoff.providers import era5, gfs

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
    return Case(cfg, op, ids, rows, labels, label_ids, transform, crs, area, params, table.size, fp)


# ---------------------------------------------------------------- model and states


def forcing_for(case: Case, g: GriddedHours) -> CatchmentForcing:
    cf = catchment_forcing(g, case.weights(g))
    bad = ~np.isfinite(cf.precip_mm) | ~np.isfinite(cf.pet_mm)
    if np.any(bad):
        first = g.interval_end[np.nonzero(bad.any(axis=1))[0][0]]
        raise OpsError(f"{g.source}: {int(bad.any(axis=1).sum())} hour(s) missing from {first}")
    return cf


def simulate(
    case: Case, cf: CatchmentForcing, state: GR4HState | None
) -> tuple[npt.NDArray[np.float64], GR4HState]:
    """Discharge (T, K, M) in m³/s and the end state."""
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
    q = res.q.reshape(-1, k, m) * case.area_km2[None, :, None] / 3.6
    assert res.state_end is not None
    return q, res.state_end


def _state_files(case: Case) -> list[Path]:
    return sorted(case.path(case.op.state_dir).glob("era5_*.npz"))


def latest_state(case: Case) -> tuple[np.datetime64, GR4HState | None]:
    for f in reversed(_state_files(case)):
        if not f.with_suffix(".json").exists():
            raise OpsError(f"{f.name}: state without metadata")
        meta = json.loads(f.with_suffix(".json").read_text("utf-8"))
        if {k: meta.get(k) for k in case.fingerprint} != case.fingerprint:
            raise OpsError(f"{f.name}: state made with other parameters or catchments")
        return np.datetime64(meta["time_utc"].rstrip("Z"), "s"), GR4HState.load(f)
    return _t(case.op.spinup_start_utc), None


def save_state(case: Case, t: np.datetime64, st: GR4HState) -> Path:
    d = case.path(case.op.state_dir)
    d.mkdir(parents=True, exist_ok=True)
    stem = "era5_" + str(np.datetime64(t, "h")).replace("-", "").replace(":", "")
    f = d / f"{stem}.npz"
    meta = {"time_utc": iso(t), "forcing": "era5", "members": case.members, **case.fingerprint}
    tmp = f.with_suffix(".json.part")
    tmp.write_text(json.dumps(meta, indent=1), "utf-8")
    tmp.replace(f.with_suffix(".json"))  # metadata first: an .npz never exists without it
    st.save(f)
    for old in _state_files(case)[:-KEEP_STATES]:
        old.unlink()
        old.with_suffix(".json").unlink(missing_ok=True)
    return f


# ---------------------------------------------------------------- hindcast statistics


def _month_file(case: Case, month: np.datetime64) -> Path:
    return (
        case.path(case.op.output_dir) / "hindcast" / f"era5_stats_{str(month).replace('-', '')}.npz"
    )


def store_hindcast(case: Case, st: DischargeStats) -> None:
    months = st.interval_end.astype("datetime64[M]")
    for mo in np.unique(months):
        sel = months == mo
        f = _month_file(case, mo)
        f.parent.mkdir(parents=True, exist_ok=True)
        new = {n: getattr(st, n)[sel] for n in ("mean", "p10", "p50", "p90")}
        ends = st.interval_end[sel]
        if f.exists():
            with np.load(f) as z:
                keep = ~np.isin(z["ends"], ends)
                ends = np.concatenate([z["ends"][keep], ends])
                new = {n: np.concatenate([z[n][keep], new[n]]) for n in new}
            order = np.argsort(ends)
            ends = ends[order]
            new = {n: v[order] for n, v in new.items()}
        tmp = f.with_suffix(".part.npz")
        np.savez(tmp, ends=ends, n_members=st.n_members, **new)
        tmp.replace(f)


def load_hindcast(case: Case, t0: np.datetime64, t1: np.datetime64) -> DischargeStats | None:
    """Stored ERA5 statistics for intervals ending in (t0, t1]; None if incomplete."""
    want = np.arange(t0 + H, t1 + H, H)
    if want.size == 0:
        return None
    parts: dict[str, list[np.ndarray]] = {n: [] for n in ("ends", "mean", "p10", "p50", "p90")}
    nm = None
    for mo in np.unique(want.astype("datetime64[M]")):
        f = _month_file(case, mo)
        if not f.exists():
            return None
        with np.load(f) as z:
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
        cf = forcing_for(case, g)
        q, state = simulate(case, cf, state)
        n = cf.interval_end.size
        store_hindcast(
            case, DischargeStats.from_members(cf.interval_end, q, ["era5"] * n, [None] * n)
        )
        save_state(case, t1, state)  # after the statistics: a restart never skips stored hours
        t = t1
    return end


# ---------------------------------------------------------------- GFS cycle and bridge


def _floor6(t: np.datetime64) -> np.datetime64:
    h = np.datetime64(t, "h")
    out: np.datetime64 = (h - np.timedelta64(int(str(h)[11:13]) % 6, "h")).astype("datetime64[s]")
    return out


def _complete(case: Case, cycle: datetime, leads: range) -> bool:
    root = case.path(case.op.gfs_dir)
    rep = gfs.fetch_cycle(root, cycle, leads, _box(case))
    gfs.write_cycle_report(root, rep)
    if rep.missing:
        log.info("GFS %s: missing leads %s", gfs.cycle_tag(cycle), rep.missing[:5])
    return rep.complete


def _box(case: Case) -> gfs.BBox:
    return gfs.BBox(*case.op.bbox_nwse)


def choose_cycle(case: Case, now: datetime) -> tuple[datetime, bool]:
    """(cycle, degraded) — newest cycle with leads 0..H published."""
    leads = range(0, case.op.forecast_hours + 1)
    cands = gfs.latest_cycles(now, back_hours=case.op.max_cycle_age_hours)
    for i, c in enumerate(cands):
        if _complete(case, c, leads):
            return c, i > 1  # the newest or the one before (normal publication delay)
    raise OpsError(f"no complete GFS cycle within {case.op.max_cycle_age_hours} h")


@dataclass(frozen=True)
class Segment:
    cycle: datetime
    leads: range
    kind: str
    flag: str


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
        if _complete(case, bdt, range(first - 1, last + 1)):
            segs.append(Segment(bdt, range(first, last + 1), "gfs_bridge", ""))
        else:
            prev = bdt - timedelta(hours=6)
            if not _complete(case, prev, range(first + 5, last + 7)):
                raise OpsError(f"bridge cycle {gfs.cycle_tag(bdt)} and its fallback are missing")
            segs.append(Segment(prev, range(first + 6, last + 7), "gfs_bridge", "fallback_bridge"))
        b = b + np.timedelta64(6, "h")
    return segs


def run_forecast(
    case: Case, t_era5: np.datetime64, cycle: datetime
) -> tuple[DischargeStats, list[str]]:
    t_state, state = latest_state(case)
    if state is None:
        raise OpsError("no ERA5 state; run the hindcast first")
    if t_state != t_era5:
        raise OpsError("latest ERA5 state does not match the ERA5 end")
    segs = plan_bridge(case, t_era5, cycle)
    segs.append(Segment(cycle, range(1, case.op.forecast_hours + 1), "gfs_forecast", ""))
    root = case.path(case.op.gfs_dir)
    parts = []
    notes = []
    for s in segs:
        g = gfs.read_cycle(root, s.cycle, s.leads)
        cf = forcing_for(case, g)
        q, state = simulate(case, cf, state)  # bridge/forecast states are never saved
        n = cf.interval_end.size
        ref = _t(s.cycle)
        parts.append(
            DischargeStats.from_members(cf.interval_end, q, [s.kind] * n, [ref] * n, [s.flag] * n)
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
        cycle, degraded = choose_cycle(case, now)
        status["gfs_cycle_utc"] = iso(_t(cycle))
        fc, notes = run_forecast(case, t_era5, cycle)
        if degraded:  # an older cycle than normal: say so on every forecast row
            for i, kind in enumerate(fc.forcing_kind):
                if kind == "gfs_forecast":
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
            "model": "GR4H + directly connected impervious fraction (D002, D015)",
            "parameters": "regional ensemble, D018 item 4; all outlets unvalidated unless listed",
            "forcing": {
                "era5_end_utc": iso(t_era5),
                "gfs_cycle_utc": iso(_t(cycle)),
                "segments": notes,
            },
            "decisions": ["D002", "D003", "D015", "D018"],
            "git_revision": _git_revision(Path(__file__).resolve().parents[2]),
            **case.fingerprint,
            "degraded": degraded,
        }
        outlets = [
            {**r, "area_km2_model": f"{a:.4f}"}
            for r, a in zip(case.outlet_rows, case.area_km2, strict=True)
        ]
        paths = write_product(
            prod, stats, case.outlet_ids, outlets, meta, validated=set(case.op.validated_outlets)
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
        "model": "GR4H + directly connected impervious fraction (D002, D015)",
        "parameters": "regional ensemble, D018 item 4",
        "decisions": ["D002", "D003", "D015", "D018"],
        **case.fingerprint,
    }
    return write_product(
        out, st, case.outlet_ids, outlets, meta, validated=set(case.op.validated_outlets)
    )
