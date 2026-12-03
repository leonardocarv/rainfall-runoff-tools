"""Standard discharge product ``rrt-discharge-csv/1`` (D018 item 2) and
``rrt-discharge-csv/2`` (/1 plus river water temperature, D019).

One product = three files in one directory:

* ``discharge.csv`` — long format, one row per outlet and hourly interval::

    outlet_id, interval_start_utc, interval_end_utc, forcing_kind,
    forecast_reference_time_utc, lead_time_h, q_mean_m3s, q_p10_m3s, q_p50_m3s,
    q_p90_m3s, n_members, quality_flag

  - discharge is the **mean over the interval** [start, end) in m³ s⁻¹, inflow ≥ 0;
  - ``forcing_kind``: ``era5`` (reanalysis), ``gfs_bridge`` (GFS leads 1–6 of past
    cycles covering ERA5 latency), ``gfs_forecast``, and with IFS as forecast provider (D022)
    ``ifs_bridge``/``ifs_forecast``; forecast fields empty for ``era5``; flag ``gfs_fallback``
    marks GFS rows used because IFS was missing;
  - ``q_mean_m3s`` is the ensemble mean (additive across outlets and in time, so
    volumes are conserved); p10/p50/p90 are per-outlet quantiles and are **not** additive;
  - ``quality_flag``: ``;``-separated tokens, always including ``unvalidated`` for
    outlets without independent observed discharge; ``net_of_withdrawal`` on outlets with a
    configured abstraction and ``withdrawal_limited`` on hours where at least one member had
    less discharge than the abstraction (floored at zero, D020);
  - schema /2 only: ``t_mean_c, t_p10_c, t_p50_c, t_p90_c`` after ``q_p90_m3s``: water
    temperature at the outlet (°C, interval mean). ``t_mean_c`` is the **discharge-weighted**
    ensemble mean, so ``q_mean * t_mean`` is the ensemble-mean heat flux (rho c omitted);
    mixing across outlets must weight by discharge. Percentiles are per outlet;
* ``outlets.csv`` — the configured outlet inventory plus area and catchment label;
* ``metadata.json`` — schema, units, time semantics, provenance and decisions.

Times are UTC with a ``Z`` suffix. Converters to Delft3D-4 or ROMS read this product;
they are not part of this package.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

SCHEMA = "rrt-discharge-csv/1"
COLUMNS = (
    "outlet_id",
    "interval_start_utc",
    "interval_end_utc",
    "forcing_kind",
    "forecast_reference_time_utc",
    "lead_time_h",
    "q_mean_m3s",
    "q_p10_m3s",
    "q_p50_m3s",
    "q_p90_m3s",
    "n_members",
    "quality_flag",
)
KINDS = ("era5", "gfs_bridge", "gfs_forecast", "ifs_bridge", "ifs_forecast")
SCHEMA_V2 = "rrt-discharge-csv/2"
T_COLUMNS = ("t_mean_c", "t_p10_c", "t_p50_c", "t_p90_c")
COLUMNS_V2 = COLUMNS[:10] + T_COLUMNS + COLUMNS[10:]
T_NAMES = ("t_mean", "t_p10", "t_p50", "t_p90")


def iso(t: np.datetime64) -> str:
    return str(np.datetime64(t, "s")) + "Z"


@dataclass(frozen=True)
class DischargeStats:
    """Ensemble statistics for T hourly intervals and K outlets."""

    interval_end: npt.NDArray[np.datetime64]  # (T,)
    mean: npt.NDArray[np.float64]  # (T, K)
    p10: npt.NDArray[np.float64]
    p50: npt.NDArray[np.float64]
    p90: npt.NDArray[np.float64]
    n_members: int
    forcing_kind: list[str]  # (T,)
    reference_time: list[np.datetime64 | None]  # (T,) GFS cycle or None
    flags: list[str]  # (T,) extra tokens ("" if none)
    t_mean: npt.NDArray[np.float64] | None = None  # (T, K) °C, discharge-weighted (D019)
    t_p10: npt.NDArray[np.float64] | None = None
    t_p50: npt.NDArray[np.float64] | None = None
    t_p90: npt.NDArray[np.float64] | None = None
    limited: npt.NDArray[np.bool_] | None = None  # (T, K) a withdrawal was limited (D020)

    @property
    def has_temperature(self) -> bool:
        return self.t_mean is not None

    def __post_init__(self) -> None:
        t = self.interval_end.size
        present = [getattr(self, n) is not None for n in T_NAMES]
        if any(present) and not all(present):
            raise ValueError("temperature statistics must be all present or all absent")
        if self.limited is not None and self.limited.shape != self.mean.shape:
            raise ValueError("limited: wrong shape")
        if all(present):
            for n in T_NAMES:
                a = getattr(self, n)
                if a.shape != self.mean.shape or not np.all(np.isfinite(a)):
                    raise ValueError(f"{n}: wrong shape or missing values")
        for name in ("mean", "p10", "p50", "p90"):
            a = getattr(self, name)
            if a.shape[0] != t:
                raise ValueError(f"{name}: wrong time length")
            if np.any(~np.isfinite(a)) or np.any(a < 0):
                raise ValueError(f"{name}: discharge must be finite and >= 0")
        if not (len(self.forcing_kind) == len(self.reference_time) == len(self.flags) == t):
            raise ValueError("per-interval labels must have the time length")
        bad = set(self.forcing_kind) - set(KINDS)
        if bad:
            raise ValueError(f"unknown forcing kinds {bad}")
        for k, ref in zip(self.forcing_kind, self.reference_time, strict=True):
            if (k == "era5") != (ref is None):
                raise ValueError("era5 rows have no reference time; GFS rows need one")

    @classmethod
    def from_members(
        cls,
        interval_end: npt.NDArray[np.datetime64],
        q: npt.NDArray[np.float64],
        forcing_kind: list[str],
        reference_time: list[np.datetime64 | None],
        flags: list[str] | None = None,
        temp: npt.NDArray[np.float64] | None = None,
        limited: npt.NDArray[np.bool_] | None = None,
    ) -> DischargeStats:
        """``q`` (and optional water temperature ``temp``) have shape (T, K, M)."""
        p10, p50, p90 = np.percentile(q, [10, 50, 90], axis=2)
        tk: dict[str, npt.NDArray[np.float64]] = {}
        if temp is not None:
            if temp.shape != q.shape:
                raise ValueError("temperature and discharge shapes differ")
            qs = q.sum(axis=2)
            weighted = (q * temp).sum(axis=2) / np.where(qs > 0, qs, 1.0)
            tk["t_mean"] = np.where(qs > 0, weighted, temp.mean(axis=2))
            tk["t_p10"], tk["t_p50"], tk["t_p90"] = np.percentile(temp, [10, 50, 90], axis=2)
        return cls(
            interval_end=interval_end,
            mean=q.mean(axis=2),
            p10=p10,
            p50=p50,
            p90=p90,
            n_members=int(q.shape[2]),
            forcing_kind=forcing_kind,
            reference_time=reference_time,
            flags=flags if flags is not None else [""] * interval_end.size,
            limited=limited,
            **tk,
        )

    @staticmethod
    def concat(parts: Sequence[DischargeStats]) -> DischargeStats:
        if len({p.n_members for p in parts}) != 1:
            raise ValueError("parts have different member counts")
        if len({p.has_temperature for p in parts}) != 1:
            raise ValueError("some parts have temperature and others do not")
        tk = (
            {n: np.concatenate([getattr(p, n) for p in parts]) for n in T_NAMES}
            if parts[0].has_temperature
            else {}
        )
        if len({p.limited is None for p in parts}) != 1:
            raise ValueError("some parts have withdrawal flags and others do not")
        lim = None if parts[0].limited is None else np.concatenate([p.limited for p in parts])
        t = np.concatenate([p.interval_end for p in parts])
        if np.any(np.diff(t) != np.timedelta64(1, "h")):
            raise ValueError("parts are not consecutive hours")
        return DischargeStats(
            interval_end=t,
            mean=np.concatenate([p.mean for p in parts]),
            p10=np.concatenate([p.p10 for p in parts]),
            p50=np.concatenate([p.p50 for p in parts]),
            p90=np.concatenate([p.p90 for p in parts]),
            n_members=parts[0].n_members,
            forcing_kind=sum((p.forcing_kind for p in parts), []),
            reference_time=sum((p.reference_time for p in parts), []),
            flags=sum((p.flags for p in parts), []),
            limited=lim,
            **tk,
        )


def write_product(
    out_dir: Path,
    stats: DischargeStats,
    outlet_ids: list[str],
    outlets: list[dict[str, str]],
    metadata: dict[str, Any],
    validated: set[str] | None = None,
    outlet_flags: dict[str, list[str]] | None = None,
) -> dict[str, Path]:
    """Write discharge.csv, outlets.csv and metadata.json atomically into ``out_dir``."""
    validated = validated or set()
    if stats.mean.shape[1] != len(outlet_ids):
        raise ValueError("outlet count does not match the statistics")
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "discharge": out_dir / "discharge.csv",
        "outlets": out_dir / "outlets.csv",
        "metadata": out_dir / "metadata.json",
    }
    tmp = {k: p.with_name(p.name + ".part") for k, p in paths.items()}
    one_h = np.timedelta64(1, "h")
    temp = stats.has_temperature
    with open(tmp["discharge"], "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(COLUMNS_V2 if temp else COLUMNS)
        for k, oid in enumerate(outlet_ids):
            base_flag = [] if oid in validated else ["unvalidated"]
            base_flag += (outlet_flags or {}).get(oid, [])
            for i, end in enumerate(stats.interval_end):
                ref = stats.reference_time[i]
                lead = "" if ref is None else str(int((end - ref) / one_h))
                flags = base_flag + [f for f in stats.flags[i].split(";") if f]
                if stats.limited is not None and stats.limited[i, k]:
                    flags.append("withdrawal_limited")
                tcols = [f"{getattr(stats, n)[i, k]:.3f}" for n in T_NAMES] if temp else []
                w.writerow(
                    [
                        oid,
                        iso(end - one_h),
                        iso(end),
                        stats.forcing_kind[i],
                        "" if ref is None else iso(ref),
                        lead,
                        f"{stats.mean[i, k]:.4f}",
                        f"{stats.p10[i, k]:.4f}",
                        f"{stats.p50[i, k]:.4f}",
                        f"{stats.p90[i, k]:.4f}",
                        *tcols,
                        stats.n_members,
                        ";".join(flags),
                    ]
                )
    cols = list(outlets[0]) if outlets else ["outlet_id"]
    with open(tmp["outlets"], "w", newline="", encoding="utf-8") as fh:
        w2 = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w2.writeheader()
        for row in outlets:
            w2.writerow(row)
    kinds = sorted(set(stats.forcing_kind))
    meta = {
        "schema": SCHEMA_V2 if temp else SCHEMA,
        "units": {"discharge": "m3 s-1", "lead_time": "h"}
        | ({"water_temperature": "degC"} if temp else {}),
        "time": "UTC; discharge is the mean over [interval_start_utc, interval_end_utc)",
        "sign": "inflow to the receiving water body, >= 0",
        "statistics": "q_mean = ensemble mean (additive); p10/p50/p90 per outlet (not additive)"
        + ("; t_mean = discharge-weighted ensemble mean (mix by discharge)" if temp else ""),
        "period": [iso(stats.interval_end[0] - one_h), iso(stats.interval_end[-1])],
        "forcing_kinds_present": kinds,
        "n_members": stats.n_members,
        "outlets": len(outlet_ids),
        **metadata,
    }
    tmp["metadata"].write_text(json.dumps(meta, indent=1, default=str), "utf-8")
    for key, dest in paths.items():
        tmp[key].replace(dest)
    return paths


def read_product(path: Path) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Rows of discharge.csv (as strings) and the metadata; checks the schema."""
    meta = json.loads((path / "metadata.json").read_text("utf-8"))
    cols = {SCHEMA: COLUMNS, SCHEMA_V2: COLUMNS_V2}.get(meta.get("schema", ""))
    if cols is None:
        raise ValueError(f"unsupported schema {meta.get('schema')!r}")
    with open(path / "discharge.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if rows and tuple(rows[0]) != cols:
        raise ValueError("unexpected columns")
    return rows, meta
