"""Hourly FAO-56 Penman–Monteith reference evapotranspiration (D003, approved 2026-12-01).

Hourly form (FAO Irrigation and Drainage Paper 56, Allen et al. 1998, eq. 53;
supplementary source listed for D008)::

    ET0 = [0.408 Δ (Rn − G) + γ 37/(T + 273) u2 (e°(T) − ea)] / [Δ + γ (1 + 0.34 u2)]

with ET0 in mm h⁻¹, Rn and G in MJ m⁻² h⁻¹, T in °C, u2 in m s⁻¹ and pressures in
kPa. G = 0.1 Rn by day and 0.5 Rn at night.

Radiation from ERA5 (project choice, recorded in D003): net shortwave for the
grass reference = (1 − 0.23) × SSRD; net longwave = STRD − ε σ T⁴ (ε = 0.98),
i.e. ERA5 downward longwave replaces the FAO empirical cloud factor.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

Array = npt.NDArray[np.float64]

SIGMA_MJ_H = 4.903e-9 / 24.0  # Stefan–Boltzmann, MJ K⁻⁴ m⁻² h⁻¹
ALBEDO_REF = 0.23
EMISSIVITY = 0.98


def _f(x: npt.ArrayLike) -> Array:
    return np.asarray(x, dtype=np.float64)


def saturation_vapour_pressure(t_c: npt.ArrayLike) -> Array:
    """e°(T) in kPa (FAO-56 eq. 11)."""
    t = _f(t_c)
    return np.asarray(0.6108 * np.exp(17.27 * t / (t + 237.3)), dtype=np.float64)


def slope_svp(t_c: npt.ArrayLike) -> Array:
    """Δ in kPa °C⁻¹ (FAO-56 eq. 13)."""
    t = _f(t_c)
    return np.asarray(4098.0 * saturation_vapour_pressure(t) / (t + 237.3) ** 2, dtype=np.float64)


def psychrometric_constant(p_kpa: npt.ArrayLike) -> Array:
    """γ in kPa °C⁻¹ (FAO-56 eq. 8)."""
    return np.asarray(0.665e-3 * _f(p_kpa), dtype=np.float64)


def wind_2m(u_z: npt.ArrayLike, z: float = 10.0) -> Array:
    """Wind speed at 2 m from height z (FAO-56 eq. 47)."""
    return np.asarray(_f(u_z) * 4.87 / np.log(67.8 * z - 5.42), dtype=np.float64)


def net_radiation_era5(ssrd_mj: npt.ArrayLike, strd_mj: npt.ArrayLike, t_c: npt.ArrayLike) -> Array:
    """Rn (MJ m⁻² h⁻¹) for the grass reference from ERA5 hourly SSRD and STRD."""
    tk = _f(t_c) + 273.16
    rns = (1.0 - ALBEDO_REF) * _f(ssrd_mj)
    rnl = _f(strd_mj) - EMISSIVITY * SIGMA_MJ_H * tk**4
    return np.asarray(rns + rnl, dtype=np.float64)


def et0_hourly(
    t_c: npt.ArrayLike,
    ea_kpa: npt.ArrayLike,
    u2: npt.ArrayLike,
    rn_mj: npt.ArrayLike,
    p_kpa: npt.ArrayLike,
    daytime: npt.ArrayLike,
) -> Array:
    """Reference ET0 (mm h⁻¹), FAO-56 eq. 53. May be negative (dew); callers decide."""
    t = _f(t_c)
    rn = _f(rn_mj)
    u = _f(u2)
    g = np.where(np.asarray(daytime, dtype=bool), 0.1 * rn, 0.5 * rn)
    delta = slope_svp(t)
    gamma = psychrometric_constant(p_kpa)
    es = saturation_vapour_pressure(t)
    num = 0.408 * delta * (rn - g) + gamma * (37.0 / (t + 273.0)) * u * (es - _f(ea_kpa))
    den = delta + gamma * (1.0 + 0.34 * u)
    return np.asarray(num / den, dtype=np.float64)
