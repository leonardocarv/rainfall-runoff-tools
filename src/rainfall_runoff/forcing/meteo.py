"""Hourly gridded meteorology to catchment precipitation and reference ET (D003, D018).

Providers (ERA5, GFS) deliver :class:`GriddedHours`: one record per hourly interval
``[end - 1 h, end)`` on a regular lat/lon grid, already de-accumulated:

* ``tp_mm``: precipitation depth in the interval (mm);
* ``ssrd_j``/``strd_j``: downward short/long-wave energy in the interval (J m-2);
* ``t2m_k``, ``d2m_k``, ``u10``, ``v10``, ``sp_pa``: interval means (the mean of the two
  instantaneous values at the interval ends).

Missing values are NaN and stay NaN. :func:`catchment_forcing` applies FAO-56 hourly
Penman–Monteith per grid cell and fractional-area weights per catchment, as in the
pilot (tools/pilot/discharge_pilot.py). Two documented adjustments are counted:
rounding-level negative precipitation (>= -0.001 mm) is set to 0 and negative
catchment ET0 (dew) is set to 0 for GR4H.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from rainfall_runoff.forcing.pet import (
    et0_hourly,
    net_radiation_era5,
    saturation_vapour_pressure,
    wind_2m,
)

Array = npt.NDArray[np.float64]
TP_ROUNDING_MM = 1e-3
FIELDS = ("tp_mm", "ssrd_j", "strd_j", "t2m_k", "d2m_k", "u10", "v10", "sp_pa")


@dataclass(frozen=True)
class GriddedHours:
    interval_end: npt.NDArray[np.datetime64]  # (T,) naive UTC, hourly, strictly increasing
    lat: Array  # (ny,)
    lon: Array  # (nx,) degrees east in [-180, 180)
    tp_mm: Array  # (T, ny, nx)
    ssrd_j: Array
    strd_j: Array
    t2m_k: Array
    d2m_k: Array
    u10: Array
    v10: Array
    sp_pa: Array
    source: str = ""
    notes: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        t = self.interval_end
        if t.ndim != 1 or (t.size > 1 and np.any(np.diff(t) != np.timedelta64(1, "h"))):
            raise ValueError("interval_end must be consecutive hours")
        shape = (t.size, self.lat.size, self.lon.size)
        for name in FIELDS:
            if getattr(self, name).shape != shape:
                raise ValueError(f"{name}: shape {getattr(self, name).shape} != {shape}")

    def select(self, mask: npt.NDArray[np.bool_]) -> GriddedHours:
        """Subset of records (must stay consecutive)."""
        kw = {n: getattr(self, n)[mask] for n in FIELDS}
        return GriddedHours(
            self.interval_end[mask], self.lat, self.lon, source=self.source, notes=self.notes, **kw
        )


@dataclass(frozen=True)
class CatchmentForcing:
    interval_end: npt.NDArray[np.datetime64]  # (T,)
    precip_mm: Array  # (T, K)
    pet_mm: Array  # (T, K), >= 0
    precip_rounded_to_zero: int
    pet_negative_set_to_zero: int
    pet_negative_total_mm: float


def _wmean(a: Array, w: Array) -> Array:
    """Weighted catchment means (T, K); NaN when a cell the catchment uses is NaN."""
    ok = np.isfinite(a)
    out = np.einsum("tij,kij->tk", np.where(ok, a, 0.0), w)
    bad = np.einsum("tij,kij->tk", (~ok).astype(float), (w > 0).astype(float))
    return np.asarray(np.where(bad > 0, np.nan, out), dtype=np.float64)


@dataclass(frozen=True)
class CatchmentMeteo:
    """Catchment-mean interval meteorology (T, K) for the water-temperature model (D019)."""

    interval_end: npt.NDArray[np.datetime64]
    t_air_c: Array  # 2 m air temperature
    t_dew_c: Array  # 2 m dew point
    wind_ms: Array  # 10 m wind speed
    sw_wm2: Array  # downward short-wave flux, interval mean
    lw_wm2: Array  # downward long-wave flux, interval mean
    p_kpa: Array  # surface pressure


def catchment_meteo(g: GriddedHours, weights: npt.ArrayLike) -> CatchmentMeteo:
    """Catchment means of the fields the heat budget needs, same weights as P and ET0."""
    w = np.asarray(weights, dtype=np.float64)
    if w.shape[1:] != (g.lat.size, g.lon.size):
        raise ValueError("weights do not match the forcing grid")
    return CatchmentMeteo(
        interval_end=g.interval_end,
        t_air_c=_wmean(g.t2m_k - 273.15, w),
        t_dew_c=_wmean(g.d2m_k - 273.15, w),
        wind_ms=_wmean(np.hypot(g.u10, g.v10), w),
        sw_wm2=_wmean(np.maximum(g.ssrd_j, 0.0) / 3600.0, w),
        lw_wm2=_wmean(np.maximum(g.strd_j, 0.0) / 3600.0, w),
        p_kpa=_wmean(g.sp_pa / 1000.0, w),
    )


def et0_grid(g: GriddedHours) -> Array:
    """FAO-56 hourly ET0 (mm) per grid cell; may be negative (dew)."""
    t_c = g.t2m_k - 273.15
    ea = saturation_vapour_pressure(g.d2m_k - 273.15)
    u2 = wind_2m(np.hypot(g.u10, g.v10))
    ssrd = g.ssrd_j / 1e6
    rn = net_radiation_era5(ssrd, g.strd_j / 1e6, t_c)
    return et0_hourly(t_c, ea, u2, rn, g.sp_pa / 1000.0, ssrd > 0)


def catchment_forcing(g: GriddedHours, weights: npt.ArrayLike) -> CatchmentForcing:
    """Catchment-mean P and ET0 with weights of shape (K, ny, nx) on the grid of ``g``.

    A catchment value is NaN when any weighted cell is NaN (no renormalisation).
    """
    w = np.asarray(weights, dtype=np.float64)
    if w.shape[1:] != (g.lat.size, g.lon.size):
        raise ValueError("weights do not match the forcing grid")
    tp = g.tp_mm
    if np.any(tp < -TP_ROUNDING_MM):
        raise ValueError("negative precipitation beyond rounding after de-accumulation")
    tiny = tp < 0
    tp = np.where(tiny, 0.0, tp)
    et0 = et0_grid(g)

    p = _wmean(tp, w)
    e_raw = _wmean(et0, w)
    neg = e_raw < 0
    return CatchmentForcing(
        interval_end=g.interval_end,
        precip_mm=p,
        pet_mm=np.where(neg, 0.0, e_raw),
        precip_rounded_to_zero=int(tiny.sum()),
        pet_negative_set_to_zero=int(neg.sum()),
        pet_negative_total_mm=float(-e_raw[neg].sum()),
    )
