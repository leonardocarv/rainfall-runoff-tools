"""Daily delivery of the operational product to object storage (D023).

Layout under ``publish.prefix`` (one folder per forecast cycle, as the WRF deliveries in the
same bucket)::

    <prefix>/<YYYYMMDDHH>/discharge.csv, outlets.csv, metadata.json, README.txt
    <prefix>/<YYYYMMDDHH>/hindcast/discharge.csv, outlets.csv, metadata.json
    <prefix>/<YYYYMMDDHH>/_READY.json          (written last: file list with sizes and SHA-256)

``hindcast/`` is the ERA5-only product from ``publish.hindcast_start_utc`` to the ERA5 end of
the cycle. A cycle whose ``_READY.json`` exists is not uploaded again. Retention deletes only
run folders under the prefix whose cycle time is older than ``retention_days``.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from rainfall_runoff.config import CaseConfig
from rainfall_runoff.publish.s3 import S3Client

log = logging.getLogger("rrt.publish")

README = """{case_id}: river discharge and water temperature - rainfall-runoff-tools (rrt)

Folder = one forecast cycle (YYYYMMDDHH, UTC). _READY.json is written last; use a folder only
when it exists and check the SHA-256 of each file.

discharge.csv   hourly product rrt-discharge-csv/1 or /2 (see metadata.json "schema"):
                last days of ERA5 hindcast, bridge (ERA5 latency, ifs_bridge/gfs_bridge) and
                forecast (ifs_forecast or gfs_forecast), all outlets, parameter ensemble.
hindcast/       ERA5-only product from the start in metadata.json to the ERA5 end of the cycle.
outlets.csv     outlet inventory (model boundary names, coordinates, areas).

Times UTC; values are means over [interval_start_utc, interval_end_utc). q_mean_m3s is
additive; p10/p50/p90 are not. t_mean_c (schema /2) is the discharge-weighted mean water
temperature; mix outlets by discharge. Every outlet is "unvalidated" (no independent
observations at the mouths); the river temperature is a lumped heat budget, not validated.
Flags: fallback_bridge, gfs_fallback, old_cycle, net_of_withdrawal, withdrawal_limited.
Documentation: docs/MANUAL.md and docs/DATA_CONTRACTS.md of rainfall-runoff-tools.
"""


@dataclass(frozen=True)
class Published:
    run_id: str
    keys: list[str]
    skipped: bool


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def client(cfg: CaseConfig) -> S3Client:
    op = cfg.operational
    if op is None or op.publish is None:
        raise ValueError("configuration has no operational.publish section")
    return S3Client.from_env_file(Path(op.publish.env_file).expanduser())


def latest_cycle_dir(cfg: CaseConfig) -> Path:
    """Product folder of the last successful cycle (status.json of the output folder)."""
    assert cfg.operational is not None
    out = cfg.resolve(cfg.operational.output_dir)
    status = json.loads((out / "status.json").read_text("utf-8"))
    if status.get("status") not in ("ok", "degraded"):
        raise RuntimeError(f"last cycle status is {status.get('status')}: nothing to publish")
    return Path(status["product"]["discharge"]).parent


def publish_cycle(
    cfg: CaseConfig,
    cycle_dir: Path,
    s3: S3Client | None = None,
    now: datetime | None = None,
    replace: bool = False,
) -> Published:
    from rainfall_runoff import operational as ops

    assert cfg.operational is not None and cfg.operational.publish is not None
    pub = cfg.operational.publish
    s3 = s3 or client(cfg)
    run_id = cycle_dir.name
    base = f"{pub.prefix.strip('/')}/{run_id}"
    existing, _ = s3.list(base + "/")
    if any(o.key == f"{base}/_READY.json" for o in existing):
        if not replace:
            log.info("%s already published", run_id)
            return Published(run_id, [], True)
        s3.delete(f"{base}/_READY.json")  # consumers stop using the folder while it changes
        log.info("%s: replacing the published cycle", run_id)
    meta = json.loads((cycle_dir / "metadata.json").read_text("utf-8"))
    era5_end = meta["forcing"]["era5_end_utc"]
    hc_dir = cycle_dir / "hindcast"
    if replace or not (hc_dir / "_DONE").exists() or (hc_dir / "_DONE").read_text() != era5_end:
        ops.export_hindcast(
            cfg,
            pub.hindcast_start_utc,
            datetime.fromisoformat(era5_end.replace("Z", "+00:00")),
            hc_dir,
        )
        (hc_dir / "_DONE").write_text(era5_end, "utf-8")
    (cycle_dir / "README.txt").write_text(README.format(case_id=cfg.case_id), "utf-8")
    files = [cycle_dir / n for n in ("discharge.csv", "outlets.csv", "metadata.json", "README.txt")]
    files += [hc_dir / n for n in ("discharge.csv", "outlets.csv", "metadata.json")]
    entries: list[dict[str, Any]] = []
    for f in files:
        key = f"{base}/{f.relative_to(cycle_dir).as_posix()}"
        s3.put_file(key, f)
        entries.append(
            {
                "key": key,
                "name": f.relative_to(cycle_dir).as_posix(),
                "bytes": f.stat().st_size,
                "sha256": _sha(f),
            }
        )
    now = now or datetime.now(UTC)
    ready = {
        "run_id": run_id,
        "experiment": f"{cfg.case_id}_rivers",
        "created": now.isoformat(timespec="seconds"),
        "schema": meta.get("schema"),
        "forecast_provider": meta["forcing"].get("forecast_provider", "gfs"),
        "forecast_cycle_utc": meta["forcing"].get("forecast_cycle_utc")
        or meta["forcing"].get("gfs_cycle_utc"),
        "era5_end_utc": era5_end,
        "period_start": meta["period"][0],
        "period_end": meta["period"][1],
        "hindcast_period_start": pub.hindcast_start_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "degraded": meta.get("degraded", False),
        "files": entries,
    }
    s3.put(f"{base}/_READY.json", json.dumps(ready, indent=1).encode(), "application/json")
    log.info("published %s (%d files)", run_id, len(entries))
    return Published(run_id, [e["key"] for e in entries] + [f"{base}/_READY.json"], False)


def retention(
    cfg: CaseConfig, s3: S3Client | None = None, now: datetime | None = None
) -> list[str]:
    """Delete run folders under the prefix whose cycle is older than ``retention_days``."""
    assert cfg.operational is not None and cfg.operational.publish is not None
    pub = cfg.operational.publish
    s3 = s3 or client(cfg)
    now = now or datetime.now(UTC)
    prefix = pub.prefix.strip("/") + "/"
    _, runs = s3.list(prefix, "/")
    deleted = []
    for run in runs:
        tag = run[len(prefix) :].strip("/")
        try:
            t = datetime.strptime(tag, "%Y%m%d%H").replace(tzinfo=UTC)
        except ValueError:
            log.warning("retention: %s is not a run folder; left alone", run)
            continue
        if now - t <= timedelta(days=pub.retention_days):
            continue
        objs, _ = s3.list(run)
        ready = [o for o in objs if o.key.endswith("_READY.json")]
        for o in [o for o in objs if o not in ready] + ready:  # _READY.json last
            s3.delete(o.key)
            deleted.append(o.key)
    return deleted
