"""Directly connected impervious fraction around GR4H (D002, D015; approved 2026-12-01).

A catchment is split into a pervious part (1 - f), simulated by GR4H unchanged, and a
directly connected impervious part f that bypasses the production store:

* impervious surface: wetting loss equal to PET within the step, as in GR4H interception
  (AE_imp = min(P, E)), and net rain Pn = max(P - E, 0) becomes direct runoff;
* timing: the direct runoff is routed through UH1 with the same X4 (base X4 hours), so it
  reaches the outlet no later than the fast GR4H flow; no routing store, no exchange;
* totals are area-weighted: Q = (1 - f) Q_gr4h + f Q_imp, likewise AE; the exchange acts
  on the pervious part only.

f is the hydraulically connected impervious fraction. Under D015 it is bounded by built-up
fractions: GHSL GHS-BUILT-S (roofs only, lower bound) and ESA WorldCover class 50 (built-up
incl. roads); a member draws f between those two values. Depression storage on the
impervious surface is not modelled (not approved).
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import numpy.typing as npt

from rainfall_runoff.models.gr4h import GR4HResult, GR4HState, run_gr4h, uh_ordinates

Array = npt.NDArray[np.float64]


def run_gr4h_impervious(
    precip: npt.ArrayLike,
    pet: npt.ArrayLike,
    x1: npt.ArrayLike,
    x2: npt.ArrayLike,
    x3: npt.ArrayLike,
    x4: npt.ArrayLike,
    f_imp: npt.ArrayLike,
    s0_fraction: float = 0.3,
    r0_fraction: float = 0.5,
    state: GR4HState | None = None,
) -> GR4HResult:
    """GR4H on the pervious part plus direct runoff from the impervious fraction ``f_imp``
    (shape (M,) or scalar, 0 <= f < 1). Same inputs and units as ``run_gr4h``. Store
    fields of the result are area-weighted, so ``mass_balance_residual`` applies as is.
    ``state`` / ``result.state_end`` hold the pervious GR4H stores per unit pervious area
    and the pending impervious runoff per unit impervious area (not weighted)."""
    perv = run_gr4h(precip, pet, x1, x2, x3, x4, s0_fraction, r0_fraction, state=state)
    nt, m = perv.q.shape
    f = np.broadcast_to(np.atleast_1d(np.asarray(f_imp, dtype=np.float64)), (m,)).copy()
    if np.any(~np.isfinite(f)) or np.any(f < 0) or np.any(f >= 1):
        raise ValueError("impervious fraction must be finite and in [0, 1)")
    p = np.broadcast_to(np.asarray(precip, dtype=np.float64).reshape(nt, -1), (nt, m))
    e = np.broadcast_to(np.asarray(pet, dtype=np.float64).reshape(nt, -1), (nt, m))
    x4a = np.broadcast_to(np.atleast_1d(np.asarray(x4, dtype=np.float64)), (m,))

    pn = np.maximum(p - e, 0.0)
    ae_imp = np.minimum(p, e)
    o1, _ = uh_ordinates(x4a)
    n = o1.shape[0]
    ext = np.zeros((nt + n, m))
    pend0 = np.zeros((n, m))
    if state is not None and state.imp_pending is None:
        raise ValueError("restart state has no impervious queue (state from plain GR4H?)")
    if state is not None and state.imp_pending is not None:
        if state.imp_pending.shape != (n, m):
            raise ValueError("restart state: impervious queue does not match X4 or members")
        pend0 = state.imp_pending.astype(np.float64)
    ext[:n] += pend0
    for k in range(n):  # convolution with UH1 (ordinate k delays by k steps)
        ext[k : k + nt] += o1[k] * pn
    q_imp = ext[:nt]
    pend1 = ext[nt : nt + n].copy()
    uh_imp_start = pend0.sum(axis=0)
    uh_imp_end = pend1.sum(axis=0)

    w = 1.0 - f
    assert perv.state_end is not None
    perv_state = perv.state_end
    uh_perv_start = perv.uh_storage_start if perv.uh_storage_start is not None else 0.0
    return GR4HResult(
        q=w * perv.q + f * q_imp,
        ae=w * perv.ae + f * ae_imp,
        exchange=w * perv.exchange,
        s_end=w * perv.s_end,
        r_end=w * perv.r_end,
        uh_storage_end=w * perv.uh_storage_end + f * uh_imp_end,
        s_start=w * perv.s_start,
        r_start=w * perv.r_start,
        uh_storage_start=w * uh_perv_start + f * uh_imp_start,
        state_end=replace(perv_state, imp_pending=pend1),
        q_routed=None if perv.q_routed is None else w * perv.q_routed,
    )
