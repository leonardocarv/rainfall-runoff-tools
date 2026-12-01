"""Conversion of accumulated precipitation records into interval depths.

Each input record ``i`` is an accumulation over the window
``[window_start[i], window_end[i])`` (half-open, as in docs/DATA_CONTRACTS.md;
for an accumulated depth the choice of open end does not change the value).
Records are ordered by ``window_end``. The output for record ``i`` is the depth
over ``[interval_start[i], window_end[i])``:

* if record ``i`` shares its window start with record ``i-1``, the interval is
  ``[window_end[i-1], window_end[i])`` and the depth is the difference of the
  two totals (running total inside one accumulation window);
* otherwise a new window starts and the interval is the full window of record
  ``i``.

This single rule covers the usual conventions, provided the caller sets the
window bounds from the product metadata (e.g. GRIB ``stepRange``):

* ERA5 hourly ``tp``: every record is its own 1 h window;
* ERA5-Land: windows start at 00 UTC; the 00 UTC record closes the previous
  day's window, so its start is the previous day's 00 UTC;
* IFS: every step of a cycle shares the cycle start;
* GFS bucket APCP: windows restart every 6 h (``0-1 … 0-6, 6-7 …``).

Missing data: NaN, masked and non-finite totals are missing and stay missing
(NaN, flag ``MISSING``), never zero. A missing total inside a running window
makes two intervals missing (the one it closes and the next one, which would
be differenced against it). This is deliberately conservative; the window
total across the gap is still recoverable from the surrounding valid totals
and may be exposed as a merged interval in a later version.

Negative increments are not clipped silently: they become NaN with flag
``NEGATIVE``, unless their magnitude is within an explicit, finite
``negative_tolerance``, in which case they are set to zero and flagged
``ROUNDED``. Records of different forecast cycles or ensemble members must be
processed separately; this function never differences across them.

Times must be timezone-naive UTC (``numpy.datetime64`` or naive
``datetime``); timezone-aware values are rejected rather than silently
converted. Sub-second precision is rejected because it would be lost.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import IntFlag

import numpy as np
import numpy.typing as npt


class AccumulationFlag(IntFlag):
    """Bit flags stored per output value (combine with ``|``)."""

    OK = 0
    MISSING = 1  # this total or the total it is differenced against is missing
    NEGATIVE = 2  # negative increment beyond tolerance; value set to NaN
    ROUNDED = 4  # small negative increment within tolerance; value set to 0
    OVERLAP = 8  # new window starts before the previous record ends; not derivable


_MISSING = int(AccumulationFlag.MISSING)
_NEGATIVE = int(AccumulationFlag.NEGATIVE)
_ROUNDED = int(AccumulationFlag.ROUNDED)
_OVERLAP = int(AccumulationFlag.OVERLAP)


@dataclass(frozen=True)
class IntervalDepths:
    interval_start: npt.NDArray[np.datetime64]
    interval_end: npt.NDArray[np.datetime64]
    depth: npt.NDArray[np.float64]  # same units as the input totals
    flag: npt.NDArray[np.int8]


def _as_utc_seconds(values: npt.ArrayLike, name: str) -> npt.NDArray[np.datetime64]:
    arr = np.asarray(values)
    if arr.dtype == object:
        for v in arr.ravel():
            if isinstance(v, datetime) and v.tzinfo is not None:
                raise ValueError(f"{name}: timezone-aware times are not accepted; use naive UTC")
        arr = arr.astype("datetime64[ns]")
    if not np.issubdtype(arr.dtype, np.datetime64):
        raise ValueError(f"{name}: expected datetime64 values, got {arr.dtype}")
    if np.any(np.isnat(arr)):
        raise ValueError(f"{name}: missing time (NaT) values")
    out = arr.astype("datetime64[s]")
    if np.any(out.astype(arr.dtype) != arr):
        raise ValueError(f"{name}: sub-second precision would be lost")
    return out


def deaccumulate(
    window_start: npt.ArrayLike,
    window_end: npt.ArrayLike,
    totals: npt.ArrayLike,
    *,
    negative_tolerance: float = 0.0,
) -> IntervalDepths:
    """Derive interval depths from accumulated totals (see module docstring).

    ``totals`` has shape ``(n, ...)``: the first axis is time, any further axes
    (grid cells, basins) are processed element-wise.
    """
    start = _as_utc_seconds(window_start, "window_start")
    end = _as_utc_seconds(window_end, "window_end")
    tot = np.ma.filled(np.ma.asarray(totals, dtype=np.float64), np.nan)
    tot = np.where(np.isfinite(tot), tot, np.nan)
    if start.ndim != 1 or end.shape != start.shape:
        raise ValueError("window_start and window_end must be 1-D arrays of equal length")
    n = start.shape[0]
    if tot.ndim == 0 or tot.shape[0] != n:
        raise ValueError("the first axis of totals must match the number of windows")
    if not (np.isfinite(negative_tolerance) and negative_tolerance >= 0):
        raise ValueError("negative_tolerance must be finite and >= 0")
    if np.any(end <= start):
        raise ValueError("every window must have window_end > window_start")
    if n > 1 and np.any(end[1:] <= end[:-1]):
        raise ValueError("records must be strictly increasing in window_end")

    depth = np.full(tot.shape, np.nan)
    flag = np.zeros(tot.shape, dtype=np.int8)
    istart = np.empty(n, dtype="datetime64[s]")

    for i in range(n):
        same_window = i > 0 and start[i] == start[i - 1]
        if same_window:
            istart[i] = end[i - 1]
            inc = tot[i] - tot[i - 1]
            missing = np.isnan(tot[i]) | np.isnan(tot[i - 1])
        else:
            istart[i] = start[i]
            inc = tot[i].copy()
            missing = np.isnan(tot[i])
            if i > 0 and start[i] < end[i - 1]:
                depth[i] = np.nan
                flag[i] = _OVERLAP | np.where(missing, _MISSING, 0)
                continue

        inc = np.asarray(inc, dtype=np.float64)
        f = np.where(missing, _MISSING, 0).astype(np.int8)
        neg = ~missing & (inc < 0)
        small = neg & (inc >= -negative_tolerance)
        large = neg & ~small
        inc = np.where(small, 0.0, inc)
        inc = np.where(large | missing, np.nan, inc)
        f = f | np.where(small, _ROUNDED, 0) | np.where(large, _NEGATIVE, 0)
        depth[i] = inc
        flag[i] = f

    return IntervalDepths(istart, end.copy(), depth, flag)


_DEPTH_TO_MM = {"m": 1000.0, "mm": 1.0, "kg m-2": 1.0, "kg m**-2": 1.0, "kg/m2": 1.0}
_RATE_TO_MM_PER_S = {
    "mm/s": 1.0,
    "mm s-1": 1.0,
    "kg m-2 s-1": 1.0,
    "kg m**-2 s**-1": 1.0,
    "kg/m2/s": 1.0,
    "m/s": 1000.0,
    "m s-1": 1000.0,
    "mm/h": 1.0 / 3600.0,
    "mm h-1": 1.0 / 3600.0,
    "mm h**-1": 1.0 / 3600.0,
    "mm/hr": 1.0 / 3600.0,
}


def depth_to_mm(values: npt.ArrayLike, units: str) -> npt.NDArray[np.float64]:
    """Convert a precipitation depth to mm. Unknown units raise ``ValueError``."""
    try:
        factor = _DEPTH_TO_MM[units.strip()]
    except KeyError:
        raise ValueError(f"unsupported depth units {units!r}") from None
    return np.asarray(values, dtype=np.float64) * factor


def rate_to_mm(values: npt.ArrayLike, units: str, seconds: float) -> npt.NDArray[np.float64]:
    """Convert a mean precipitation rate over ``seconds`` to a depth in mm."""
    if not (np.isfinite(seconds) and seconds > 0):
        raise ValueError("seconds must be finite and > 0")
    try:
        factor = _RATE_TO_MM_PER_S[units.strip()]
    except KeyError:
        raise ValueError(f"unsupported rate units {units!r}") from None
    return np.asarray(values, dtype=np.float64) * factor * seconds
