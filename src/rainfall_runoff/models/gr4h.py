"""GR4H hourly rainfall–runoff model (D002, approved 2026-12-01).

Structure: GR4J (Perrin et al., 2003) with the hourly adaptation of the GR4H
reference implementation (airGR, ``frun_GR4H.f90`` / ``utils_H.f90``, after
Mathevet 2005 and Le Moine 2008). Written from the equations, not from code;
the sources are supplementary literature listed for verification (D008).

Per hourly step, with production store S (capacity X1, mm), routing store R
(capacity X3, mm), exchange coefficient X2 (mm/h) and unit-hydrograph time
base X4 (h):

* interception: Pn = max(P - E, 0), En = max(E - P, 0);
* if Pn > 0: Ps = X1 (1 - (S/X1)^2) tanh(Pn/X1) / (1 + (S/X1) tanh(Pn/X1));
  if En > 0: Es = S (2 - S/X1) tanh(En/X1) / (1 + (1 - S/X1) tanh(En/X1));
  (the tanh argument is capped at 13, as in the reference);
* percolation: Perc = S (1 - (1 + (S / (21/4 X1))^4)^(-1/4));
* Pr = Pn - Ps + Perc, split 0.9 to UH1 (base X4) and 0.1 to UH2 (base 2 X4),
  S-curves with exponent D = 5/4;
* exchange: F = X2 (R/X3)^(7/2);
* routing: R <- max(R + Q9 + F, 0); Qr = R (1 - (1 + (R/X3)^4)^(-1/4));
* direct: Qd = max(Q1 + F, 0); Q = Qr + Qd.

All arrays are vectorised over an ensemble axis (parameter sets and/or
catchments). Missing inputs are rejected: no gap filling, never zero.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt

D_EXP = 1.25
SPLIT = 0.9
PERC_C4 = (21.0 / 4.0) ** 4  # (21/4)^4
TANH_CAP = 13.0

Array = npt.NDArray[np.float64]


@dataclass(frozen=True)
class GR4HState:
    """Complete GR4H state for restarts (mm on the modelled area).

    ``uh1``/``uh2`` are the pending unit-hydrograph contents (n1, M) and (n2, M);
    ``imp_pending`` is the pending impervious direct runoff (n1, M) used by
    :func:`rainfall_runoff.models.impervious.run_gr4h_impervious` (zeros otherwise).
    A state is only valid with the same X4 values it was produced with.
    """

    s: Array  # (M,) production store
    r: Array  # (M,) routing store
    uh1: Array
    uh2: Array
    imp_pending: Array | None = None

    def save(self, path: str | Path) -> None:
        arrays = {"s": self.s, "r": self.r, "uh1": self.uh1, "uh2": self.uh2}
        if self.imp_pending is not None:
            arrays["imp_pending"] = self.imp_pending
        tmp = Path(path).with_suffix(".part.npz")
        np.savez(tmp, **arrays)  # type: ignore[arg-type]
        tmp.replace(path)

    @classmethod
    def load(cls, path: str | Path) -> GR4HState:
        with np.load(path) as z:
            return cls(
                s=z["s"],
                r=z["r"],
                uh1=z["uh1"],
                uh2=z["uh2"],
                imp_pending=z["imp_pending"] if "imp_pending" in z else None,
            )


@dataclass(frozen=True)
class GR4HResult:
    q: Array  # (T, M) total discharge depth, mm per step
    ae: Array  # (T, M) actual evaporation, mm per step
    exchange: Array  # (T, M) actual exchange (positive = gain), mm per step
    s_end: Array  # (M,) production store at the end
    r_end: Array  # (M,) routing store at the end
    uh_storage_end: Array  # (M,) water still in the unit hydrographs at the end
    s_start: Array
    r_start: Array
    uh_storage_start: Array | None = None  # None means empty unit hydrographs at start
    state_end: GR4HState | None = field(default=None, repr=False)
    q_routed: Array | None = field(default=None, repr=False)  # (T, M) routing-store outflow Qr


def _s_curve_1(t: Array, x4: Array) -> Array:
    out = np.where(t <= 0, 0.0, np.where(t < x4, (t / x4) ** D_EXP, 1.0))
    return np.asarray(out, dtype=np.float64)


def _s_curve_2(t: Array, x4: Array) -> Array:
    r = t / x4
    out = np.where(
        t <= 0,
        0.0,
        np.where(
            t <= x4,
            0.5 * np.clip(r, 0, None) ** D_EXP,
            np.where(t < 2 * x4, 1.0 - 0.5 * np.clip(2.0 - r, 0, None) ** D_EXP, 1.0),
        ),
    )
    return np.asarray(out, dtype=np.float64)


def uh_ordinates(x4: npt.ArrayLike) -> tuple[Array, Array]:
    """Ordinates of UH1 and UH2 for each X4 (hours); shape (n, M). Each sums to 1."""
    x4a = np.atleast_1d(np.asarray(x4, dtype=np.float64))
    if np.any(~np.isfinite(x4a)) or np.any(x4a <= 0.5):
        raise ValueError("X4 must be finite and > 0.5 h")
    n1 = int(np.ceil(x4a.max()))
    n2 = int(np.ceil(2 * x4a.max()))
    t1 = np.arange(n1 + 1, dtype=np.float64)[:, None]
    t2 = np.arange(n2 + 1, dtype=np.float64)[:, None]
    o1 = np.diff(_s_curve_1(t1, x4a[None, :]), axis=0)
    o2 = np.diff(_s_curve_2(t2, x4a[None, :]), axis=0)
    return o1, o2


def run_gr4h(
    precip: npt.ArrayLike,
    pet: npt.ArrayLike,
    x1: npt.ArrayLike,
    x2: npt.ArrayLike,
    x3: npt.ArrayLike,
    x4: npt.ArrayLike,
    s0_fraction: float = 0.3,
    r0_fraction: float = 0.5,
    state: GR4HState | None = None,
) -> GR4HResult:
    """Run GR4H. ``precip`` and ``pet`` are mm per hour, shape (T,) or (T, M);
    parameters have shape (M,) (or scalars). Returns depths in mm per step.

    With ``state`` (from a previous run with the same parameters) the run continues
    exactly where that run stopped; the initial fractions are then ignored."""
    x1a, x2a, x3a, x4a = (np.atleast_1d(np.asarray(v, dtype=np.float64)) for v in (x1, x2, x3, x4))
    m = max(x1a.size, x2a.size, x3a.size, x4a.size)
    x1a, x2a, x3a, x4a = (np.broadcast_to(v, (m,)).copy() for v in (x1a, x2a, x3a, x4a))
    if np.any(x1a <= 0) or np.any(x3a <= 0):
        raise ValueError("X1 and X3 must be > 0")
    p = np.asarray(precip, dtype=np.float64)
    e = np.asarray(pet, dtype=np.float64)
    if p.ndim == 1:
        p = p[:, None]
    if e.ndim == 1:
        e = e[:, None]
    nt = p.shape[0]
    p = np.broadcast_to(p, (nt, m))
    e = np.broadcast_to(e, (nt, m))
    if not (np.all(np.isfinite(p)) and np.all(np.isfinite(e))):
        raise ValueError("missing or non-finite forcing: GR4H does not fill gaps")
    if np.any(p < 0) or np.any(e < 0):
        raise ValueError("precipitation and PET must be >= 0")

    o1, o2 = uh_ordinates(x4a)
    if state is None:
        uh1 = np.zeros_like(o1)
        uh2 = np.zeros_like(o2)
        s = s0_fraction * x1a
        r = r0_fraction * x3a
    else:
        if state.uh1.shape != o1.shape or state.uh2.shape != o2.shape or state.s.shape != (m,):
            raise ValueError("restart state does not match the parameter sets (X4 or members)")
        uh1, uh2 = state.uh1.astype(np.float64), state.uh2.astype(np.float64)
        s, r = state.s.astype(np.float64), state.r.astype(np.float64)
        if np.any(s < 0) or np.any(r < 0) or np.any(uh1 < 0) or np.any(uh2 < 0):
            raise ValueError("restart state has negative storages")
    s_start, r_start = s.copy(), r.copy()
    uh_start = uh1.sum(axis=0) + uh2.sum(axis=0)
    q = np.empty((nt, m))
    q_rt = np.empty((nt, m))
    ae = np.empty((nt, m))
    exch = np.empty((nt, m))

    for t in range(nt):
        pt, et = p[t], e[t]
        pn = np.maximum(pt - et, 0.0)
        en = np.maximum(et - pt, 0.0)
        sr = s / x1a
        tw_p = np.tanh(np.minimum(pn / x1a, TANH_CAP))
        tw_e = np.tanh(np.minimum(en / x1a, TANH_CAP))
        ps = np.where(pn > 0, x1a * (1 - sr * sr) * tw_p / (1 + sr * tw_p), 0.0)
        es = np.where(en > 0, s * (2 - sr) * tw_e / (1 + (1 - sr) * tw_e), 0.0)
        s = np.maximum(s + ps - es, 0.0)
        ae[t] = np.minimum(pt, et) + es
        sr4 = (s / x1a) ** 4
        perc = s * (1.0 - (1.0 + sr4 / PERC_C4) ** -0.25)
        s = s - perc
        pr = pn - ps + perc
        # unit hydrographs: shift, then add this step's input
        uh1[:-1] = uh1[1:]
        uh1[-1] = 0.0
        uh1 += o1 * (SPLIT * pr)
        uh2[:-1] = uh2[1:]
        uh2[-1] = 0.0
        uh2 += o2 * ((1 - SPLIT) * pr)
        q9 = uh1[0].copy()
        q1 = uh2[0].copy()
        uh1[0] = 0.0
        uh2[0] = 0.0
        f = x2a * (r / x3a) ** 3.5
        a1 = np.where(r + q9 + f < 0, -r - q9, f)
        r = np.maximum(r + q9 + f, 0.0)
        rr4 = (r / x3a) ** 4
        qr = r * (1.0 - (1.0 + rr4) ** -0.25)
        r = r - qr
        a2 = np.where(q1 + f < 0, -q1, f)
        qd = np.maximum(q1 + f, 0.0)
        q[t] = qr + qd
        q_rt[t] = qr
        exch[t] = a1 + a2

    return GR4HResult(
        q=q,
        ae=ae,
        exchange=exch,
        s_end=s,
        r_end=r,
        uh_storage_end=uh1.sum(axis=0) + uh2.sum(axis=0),
        s_start=s_start,
        r_start=r_start,
        uh_storage_start=uh_start,
        state_end=GR4HState(s=s.copy(), r=r.copy(), uh1=uh1.copy(), uh2=uh2.copy()),
        q_routed=q_rt,
    )


def mass_balance_residual(p: npt.ArrayLike, res: GR4HResult) -> Array:
    """P + exchange - AE - Q - ΔS - ΔR - ΔUH storage, per ensemble member (mm)."""
    pa = np.asarray(p, dtype=np.float64)
    if pa.ndim == 1:
        pa = pa[:, None]
    ptot = np.broadcast_to(pa, res.q.shape).sum(axis=0)
    return np.asarray(
        ptot
        + res.exchange.sum(axis=0)
        - res.ae.sum(axis=0)
        - res.q.sum(axis=0)
        - (res.s_end - res.s_start)
        - (res.r_end - res.r_start)
        - (res.uh_storage_end - (0.0 if res.uh_storage_start is None else res.uh_storage_start)),
        dtype=np.float64,
    )
