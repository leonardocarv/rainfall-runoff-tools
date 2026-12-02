"""Regional GR4H parameter ensemble for ungauged outlets (D018 item 4, approved 2026-12-02).

Rule: pool the behavioural parameter sets (calibration KGE within ``kge_window`` of the
best) of several donor calibrations, a fixed-seed subsample of ``n_per_donor`` from
each. X1, X2, X3 are transferred as calibrated; X4 is scaled by the ratio of Kirpich
times of concentration and kept within the calibration bounds::

    X4_target = clip(X4_donor * tc_target / tc_donor, X4_MIN, X4_MAX)

Each member also carries a uniform draw ``u_imp`` that places the directly connected
impervious fraction between the outlet's GHSL and WorldCover bounds (D015):
``f = lo + u_imp (hi - lo)``.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt

X4_MIN, X4_MAX = 0.6, 48.0
COLUMNS = ("member", "donor", "X1_mm", "X2_mm_per_h", "X3_mm", "X4_donor_h", "tc_donor_h", "u_imp")
Array = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Donor:
    name: str
    evaluated: Array  # (N, 5): X1, X2, X3, X4, KGE_cal
    tc_hours: float


@dataclass(frozen=True)
class ParameterTable:
    donor: list[str]
    x1: Array
    x2: Array
    x3: Array
    x4_donor: Array
    tc_donor: Array
    u_imp: Array

    @property
    def size(self) -> int:
        return int(self.x1.size)

    def for_outlets(
        self, tc_hours: npt.ArrayLike, imp_lo: npt.ArrayLike, imp_hi: npt.ArrayLike
    ) -> dict[str, Array]:
        """Arrays of shape (K, M) for K outlets: X1..X4 and the impervious fraction."""
        tc = np.asarray(tc_hours, dtype=np.float64)[:, None]
        lo = np.asarray(imp_lo, dtype=np.float64)[:, None]
        hi = np.asarray(imp_hi, dtype=np.float64)[:, None]
        if np.any(~np.isfinite(tc)) or np.any(tc <= 0):
            raise ValueError("times of concentration must be finite and > 0")
        if np.any(lo < 0) or np.any(hi < lo) or np.any(hi >= 1):
            raise ValueError("impervious bounds must satisfy 0 <= lo <= hi < 1")
        k = tc.shape[0]
        x4 = np.clip(self.x4_donor[None] * tc / self.tc_donor[None], X4_MIN, X4_MAX)
        return {
            "x1": np.broadcast_to(self.x1, (k, self.size)).copy(),
            "x2": np.broadcast_to(self.x2, (k, self.size)).copy(),
            "x3": np.broadcast_to(self.x3, (k, self.size)).copy(),
            "x4": x4,
            "f_imp": lo + self.u_imp[None] * (hi - lo),
        }


def regional_ensemble(
    donors: list[Donor], n_per_donor: int, seed: int, kge_window: float = 0.05
) -> ParameterTable:
    rng = np.random.default_rng(seed)
    rows: list[tuple[str, float, float, float, float, float]] = []
    for d in donors:
        ev = np.asarray(d.evaluated, dtype=np.float64)
        if ev.ndim != 2 or ev.shape[1] != 5:
            raise ValueError(f"{d.name}: evaluated sets must have 5 columns")
        ok = np.isfinite(ev[:, 4])
        best = ev[ok, 4].max()
        beh = ev[ok & (ev[:, 4] >= best - kge_window)]
        # drop exact duplicates (differential evolution re-evaluates some points)
        beh = np.unique(beh, axis=0)
        if beh.shape[0] < n_per_donor:
            raise ValueError(f"{d.name}: only {beh.shape[0]} behavioural sets")
        pick = beh[rng.choice(beh.shape[0], n_per_donor, replace=False)]
        rows += [
            (d.name, float(p[0]), float(p[1]), float(p[2]), float(p[3]), d.tc_hours) for p in pick
        ]
    u = rng.random(len(rows))
    return ParameterTable(
        donor=[r[0] for r in rows],
        x1=np.array([r[1] for r in rows]),
        x2=np.array([r[2] for r in rows]),
        x3=np.array([r[3] for r in rows]),
        x4_donor=np.array([r[4] for r in rows]),
        tc_donor=np.array([r[5] for r in rows]),
        u_imp=u,
    )


def write_table(t: ParameterTable, path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        for i in range(t.size):
            w.writerow(
                [
                    i,
                    t.donor[i],
                    f"{t.x1[i]:.6g}",
                    f"{t.x2[i]:.6g}",
                    f"{t.x3[i]:.6g}",
                    f"{t.x4_donor[i]:.6g}",
                    f"{t.tc_donor[i]:.6g}",
                    f"{t.u_imp[i]:.6f}",
                ]
            )


def read_table(path: Path) -> ParameterTable:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows or tuple(rows[0]) != COLUMNS:
        raise ValueError(f"{path}: expected columns {COLUMNS}")

    def col(name: str) -> Array:
        return np.array([float(r[name]) for r in rows])

    t = ParameterTable(
        donor=[r["donor"] for r in rows],
        x1=col("X1_mm"),
        x2=col("X2_mm_per_h"),
        x3=col("X3_mm"),
        x4_donor=col("X4_donor_h"),
        tc_donor=col("tc_donor_h"),
        u_imp=col("u_imp"),
    )
    if np.any(t.x1 <= 0) or np.any(t.x3 <= 0) or np.any(t.x4_donor <= 0.5):
        raise ValueError(f"{path}: invalid parameter values")
    if np.any((t.u_imp < 0) | (t.u_imp > 1)):
        raise ValueError(f"{path}: u_imp must be in [0, 1]")
    return t
