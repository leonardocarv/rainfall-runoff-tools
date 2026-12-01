"""Rainfall bias correction against rain gauges (D003 test, approved 2026-12-01).

Two families, both fitted on daily catchment totals over a fitting period only:

* monthly multiplicative factors: f_m = sum(gauge) / sum(model) for calendar month m;
* empirical quantile mapping (QM) of daily totals, optionally per season: the model
  daily total is replaced by the gauge value at the same non-exceedance probability.
  Model days below the probability of a gauge dry day map to zero (wet-day frequency
  correction). Beyond the fitted range the last quantile ratio is kept (constant
  ratio extrapolation).

Hourly values are rescaled by the ratio corrected/raw of their day, so the hourly
pattern of the model is kept. ``disaggregate`` distributes observed daily totals with
the model hourly pattern (uniform when the model day is dry); it is a hindcast tool
only, since gauge totals are not available in real time.

Missing values (NaN) stay missing; they are never treated as zero.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

Array = npt.NDArray[np.float64]


def _f(x: npt.ArrayLike) -> Array:
    return np.asarray(x, dtype=np.float64)


def monthly_factors(model: npt.ArrayLike, obs: npt.ArrayLike, month: npt.ArrayLike) -> Array:
    """Factors (12,) for months 1..12; NaN pairs are skipped; months without data get 1."""
    m, o, mon = _f(model), _f(obs), np.asarray(month)
    ok = np.isfinite(m) & np.isfinite(o)
    out = np.ones(12)
    for k in range(1, 13):
        sel = ok & (mon == k)
        if sel.any() and m[sel].sum() > 0:
            out[k - 1] = o[sel].sum() / m[sel].sum()
    return out


def fit_quantile_map(model: npt.ArrayLike, obs: npt.ArrayLike, n: int = 201) -> tuple[Array, Array]:
    """Empirical QM table (model quantiles, obs quantiles) at n probabilities."""
    m, o = _f(model), _f(obs)
    ok = np.isfinite(m) & np.isfinite(o)
    if ok.sum() < 30:
        raise ValueError("at least 30 paired days are needed to fit quantile mapping")
    p = np.linspace(0.0, 1.0, n)
    return np.quantile(m[ok], p), np.quantile(o[ok], p)


def apply_quantile_map(x: npt.ArrayLike, table: tuple[Array, Array]) -> Array:
    xq, yq = table
    v = _f(x)
    out = np.interp(v, xq, yq)
    top = xq[-1]
    ratio = yq[-1] / top if top > 0 else 1.0
    out = np.where(v > top, v * ratio, out)
    out = np.where(v <= 0, 0.0, np.maximum(out, 0.0))
    return np.where(np.isfinite(v), out, np.nan)


def rescale_hourly(
    hourly: npt.ArrayLike,
    day_of_hour: npt.ArrayLike,
    raw_daily: npt.ArrayLike,
    new_daily: npt.ArrayLike,
) -> Array:
    """Scale each hour by new/raw of its day (index into the daily arrays)."""
    h = _f(hourly)
    idx = np.asarray(day_of_hour)
    raw, new = _f(raw_daily), _f(new_daily)
    ratio = np.where(raw > 0, new / np.where(raw > 0, raw, 1.0), 0.0)
    ratio = np.where(np.isfinite(new), ratio, np.nan)
    return np.asarray(h * ratio[idx], dtype=np.float64)


def disaggregate(
    daily: npt.ArrayLike, hourly_pattern: npt.ArrayLike, day_of_hour: npt.ArrayLike
) -> Array:
    """Distribute daily totals over their hours with the given pattern (uniform if dry)."""
    d = _f(daily)
    pat = np.clip(_f(hourly_pattern), 0.0, None)
    idx = np.asarray(day_of_hour)
    psum = np.bincount(idx, weights=pat, minlength=d.size)
    nh = np.bincount(idx, minlength=d.size).astype(np.float64)
    share = np.where(psum[idx] > 0, pat / np.where(psum[idx] > 0, psum[idx], 1.0), 1.0 / nh[idx])
    return np.asarray(d[idx] * share, dtype=np.float64)
