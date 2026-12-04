"""River water temperature at the outlets: lumped heat budget (D019 option A, approved
2026-12-03).

Per outlet and ensemble member, hourly. The structure follows the lumped reach heat budget
is inspired by the lumped reach volume of air2stream (Toffolon & Piccolroaz 2015, ERL;
air2stream itself is a calibrated empirical model; full text not yet read, D019) with the surface
exchange written as a full heat budget linearised every hour around the current water
temperature (equilibrium-temperature approach, Edinger et al. 1974; Martin & McCutcheon
1999). No parameter is calibrated; uncertain parameters are sampled per member.

1. **Inflow temperature** — a discharge-weighted mix of two sources:

   * slow flow (GR4H routing-store outflow on the pervious part) at a *shallow-subsurface
     temperature*: the running mean of catchment air temperature with an e-folding time
     ``tau_soil_days`` sampled per member (D024 A2, 15–90 d; D019 used one year, which
     represents a deep aquifer and flattened the annual cycle);
   * quick flow (direct GR4H flow and impervious runoff) at the *temperature of recent
     rain*, the rain-weighted wet-bulb temperature with an e-folding time of X4 hours
     (rain falls near the wet-bulb temperature; no pavement heating, D019).

2. **Reach** — a well-mixed volume with residence time ``tau`` and mean depth ``h``::

       dT/dt = (T_in - T) / tau + lambda (T_e - T),   lambda = -dH/dT / (rho_w c_w h)

   where ``H(T)`` is the net surface heat flux (W m-2) and ``T_e = T - H / (dH/dT)`` the
   equilibrium temperature of the linearisation. With coefficients frozen over the hour the
   equation is solved exactly; the output is the **mean over the hour**.

   * ``H = (1 - a_w)(1 - shade) SW + eps LW - eps sigma T^4 - LE - Hs`` with bulk
     transfer ``LE = rho_a L_v C U (q_s(T) - q_a)``, ``Hs = rho_a c_pa C U (T - T_a)``,
     ``C = 1.3e-3`` (the Dalton/Stanton numbers of the Delft3D Ocean heat model in this
     project, deflt3d-operational D053) and ``U = max(U10, 0.5 m s-1)``;
   * depth from at-a-station hydraulic geometry, ``h = c_h Q^0.4`` (Leopold & Maddock 1953
     at-a-station depth exponent ~0.40; ``c_h`` sampled; absolute Q, while ``tau`` below
     uses Q / Q_ref — a mixed convention, documented);
   * residence time ``tau = f_tau tc (Q / Q_ref)^-0.34`` with ``tc`` the outlet's Kirpich
     time, ``Q_ref`` the running one-year mean discharge of the member and 0.34 the
     at-a-station velocity exponent (Leopold & Maddock 1953); ``f_tau`` sampled.

Not represented: bed conduction, hyporheic exchange, tides and backwater at the mouth,
reservoirs, effluents, pavement heating, ice (water is floored at 0 °C).
All prior ranges in ``TemperatureParams.draw`` are project assumptions, not literature
values; they are recorded with the parameter table.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt

from rainfall_runoff.forcing.pet import (
    psychrometric_constant,
    saturation_vapour_pressure,
    slope_svp,
)

Array = npt.NDArray[np.float64]

SIGMA = 5.670374419e-8  # W m-2 K-4
EPS_W = 0.97  # water emissivity (and long-wave absorptivity)
ALBEDO_W = 0.06  # water short-wave albedo
C_BULK = 1.3e-3  # Dalton = Stanton number (deflt3d-operational D053)
L_V = 2.45e6  # J kg-1
CP_A = 1004.0  # J kg-1 K-1
R_D = 287.05  # J kg-1 K-1
RHO_CW = 4.18e6  # J m-3 K-1
U_MIN = 0.5  # m s-1
TAU_GW_H = 365.0 * 24.0  # e-folding time of groundwater temperature and Q_ref
DEPTH_EXP = 0.4
VEL_EXP = 0.34
H_MIN = 0.05  # m
Q_MIN = 1e-3  # m3 s-1
COLUMNS = ("member", "shade", "tau_factor", "depth_coef", "tau_soil_days")
LEGACY_COLUMNS = COLUMNS[:4]  # D019 tables: source at the 1-year mean (tau_soil_days = 365)
# D024 test ranges (project assumptions): B widens tau_factor (D019: 0.25-1), A2 adds tau_soil_days
RANGES = {
    "shade": (0.0, 0.6),
    "tau_factor": (0.5, 5.0),
    "depth_coef": (0.15, 0.45),
    "tau_soil_days": (15.0, 45.0),  # D024 variant V3 (user 2026-12-04: "Siga com a v3")
}


@dataclass(frozen=True)
class TemperatureParams:
    """Per-member parameters (M,): riparian shading of short-wave (fraction), residence
    time / Kirpich tc, and depth coefficient c_h in h = c_h Q^0.4 (m, Q in m3 s-1)."""

    shade: Array
    tau_factor: Array
    depth_coef: Array
    tau_soil_days: Array | None = None  # D024 A2; None = 365 d (D019 behaviour)

    @property
    def size(self) -> int:
        return int(self.shade.size)

    def __post_init__(self) -> None:
        if self.tau_soil_days is None:
            object.__setattr__(self, "tau_soil_days", np.full(self.shade.size, 365.0))
        assert self.tau_soil_days is not None
        if np.any(self.tau_soil_days <= 0) or self.tau_soil_days.size != self.shade.size:
            raise ValueError("tau_soil_days must be > 0, one value per member")
        if not (self.shade.size == self.tau_factor.size == self.depth_coef.size):
            raise ValueError("temperature parameters must have one value per member")
        if np.any((self.shade < 0) | (self.shade >= 1)):
            raise ValueError("shade must be in [0, 1)")
        if np.any(self.tau_factor <= 0) or np.any(self.depth_coef <= 0):
            raise ValueError("tau_factor and depth_coef must be > 0")

    @classmethod
    def draw(
        cls, n: int, seed: int, ranges: dict[str, tuple[float, float]] | None = None
    ) -> TemperatureParams:
        """Independent uniform draws within ``ranges`` (default ``RANGES``; Latin hypercube)."""
        rng = np.random.default_rng(seed)
        cols = []
        for name, default in RANGES.items():
            lo, hi = (ranges or {}).get(name, default)
            u = (rng.permutation(n) + rng.random(n)) / n
            cols.append(lo + u * (hi - lo))
        return cls(*cols)

    def write(self, path: Path) -> None:
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(COLUMNS)
            for i in range(self.size):
                w.writerow(
                    [
                        i,
                        f"{self.shade[i]:.6f}",
                        f"{self.tau_factor[i]:.6f}",
                        f"{self.depth_coef[i]:.6f}",
                        f"{self.tau_soil_days[i]:.4f}",  # type: ignore[index]
                    ]
                )

    @classmethod
    def read(cls, path: Path) -> TemperatureParams:
        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        cols = tuple(rows[0]) if rows else ()
        if cols not in (COLUMNS, LEGACY_COLUMNS):
            raise ValueError(f"{path}: expected columns {COLUMNS}")
        if [int(r["member"]) for r in rows] != list(range(len(rows))):
            raise ValueError(f"{path}: members must be 0..M-1 in order")
        return cls(*(np.array([float(r[c]) for r in rows]) for c in cols[1:]))


@dataclass(frozen=True)
class TemperatureState:
    """Restart state (N,) per outlet-member: water and groundwater temperature (°C),
    running mean discharge (m3 s-1) and the rain-weighted wet-bulb memory."""

    t_water: Array
    t_gw: Array
    q_ref: Array
    rain_w: Array
    rain_wt: Array

    def save(self, path: Path) -> None:
        tmp = path.with_name(path.name + ".part.npz")
        np.savez(
            tmp,
            t_water=self.t_water,
            t_gw=self.t_gw,
            q_ref=self.q_ref,
            rain_w=self.rain_w,
            rain_wt=self.rain_wt,
        )
        tmp.replace(path)

    @classmethod
    def load(cls, path: Path) -> TemperatureState:
        with np.load(path) as z:
            return cls(z["t_water"], z["t_gw"], z["q_ref"], z["rain_w"], z["rain_wt"])


def wet_bulb_c(t_c: npt.ArrayLike, td_c: npt.ArrayLike, p_kpa: npt.ArrayLike) -> Array:
    """Psychrometric wet-bulb temperature (°C): e_a = e°(Tw) - gamma (T - Tw), Newton."""
    t = np.asarray(t_c, dtype=np.float64)
    ea = saturation_vapour_pressure(np.minimum(np.asarray(td_c, dtype=np.float64), t))
    gam = psychrometric_constant(p_kpa)
    tw = np.minimum(np.asarray(td_c, dtype=np.float64), t)
    for _ in range(30):
        f = saturation_vapour_pressure(tw) - gam * (t - tw) - ea
        step = f / (slope_svp(tw) + gam)
        tw = tw - step
        if np.all(np.abs(step) < 1e-6):
            break
    return np.asarray(np.clip(tw, None, t), dtype=np.float64)


def _spec_hum(e_kpa: Array, p_kpa: Array) -> Array:
    return np.asarray(0.622 * e_kpa / (p_kpa - 0.378 * e_kpa), dtype=np.float64)


def surface_flux(
    t_w: Array, t_a: Array, t_d: Array, wind: Array, sw: Array, lw: Array, p: Array, shade: Array
) -> tuple[Array, Array]:
    """Net heat flux into the water H (W m-2) and dH/dT_w (W m-2 K-1, < 0)."""
    u = np.maximum(wind, U_MIN)
    rho_a = p * 1000.0 / (R_D * (t_a + 273.15))
    es = saturation_vapour_pressure(t_w)
    qs = _spec_hum(es, p)
    qa = _spec_hum(saturation_vapour_pressure(np.minimum(t_d, t_a)), p)
    dqs = 0.622 * p * slope_svp(t_w) / (p - 0.378 * es) ** 2
    tk = t_w + 273.15
    k_e = rho_a * L_V * C_BULK * u
    k_h = rho_a * CP_A * C_BULK * u
    h = (1 - ALBEDO_W) * (1 - shade) * sw + EPS_W * lw - EPS_W * SIGMA * tk**4
    h = h - k_e * (qs - qa) - k_h * (t_w - t_a)
    dh = -4 * EPS_W * SIGMA * tk**3 - k_e * dqs - k_h
    return np.asarray(h, dtype=np.float64), np.asarray(dh, dtype=np.float64)


@dataclass(frozen=True)
class TemperatureResult:
    t_mean: Array  # (T, N) interval-mean water temperature at the outlet, °C
    t_inflow: Array  # (T, N) inflow (mixed source) temperature, °C
    state_end: TemperatureState


def run_temperature(
    t_air_c: Array,
    t_dew_c: Array,
    wind_ms: Array,
    sw_wm2: Array,
    lw_wm2: Array,
    p_kpa: Array,
    precip_mm: Array,
    q_total: Array,
    q_slow: Array,
    tc_hours: Array,
    x4_hours: Array,
    params: TemperatureParams,
    state: TemperatureState | None = None,
) -> TemperatureResult:
    """Hourly water temperature for N series.

    Meteorology and precipitation have shape (T, N) (catchment values repeated per member);
    ``q_total``/``q_slow`` (T, N) in m3 s-1 are interval means; ``tc_hours``, ``x4_hours``
    and the parameters have shape (N,). Inputs must be finite."""
    nt, n = q_total.shape
    for name, a in (
        ("t_air_c", t_air_c),
        ("t_dew_c", t_dew_c),
        ("wind_ms", wind_ms),
        ("sw_wm2", sw_wm2),
        ("lw_wm2", lw_wm2),
        ("p_kpa", p_kpa),
        ("precip_mm", precip_mm),
        ("q_total", q_total),
        ("q_slow", q_slow),
    ):
        if a.shape != (nt, n):
            raise ValueError(f"{name}: shape {a.shape} != {(nt, n)}")
        if not np.all(np.isfinite(a)):
            raise ValueError(f"{name}: missing values (never filled)")
    if params.size != n or tc_hours.shape != (n,) or x4_hours.shape != (n,):
        raise ValueError("per-series parameters must have shape (N,)")
    t_wb = wet_bulb_c(t_air_c, t_dew_c, p_kpa)
    a_gw = 1.0 - np.exp(-1.0 / TAU_GW_H)  # running mean discharge (Q_ref)
    assert params.tau_soil_days is not None
    a_src = 1.0 - np.exp(-1.0 / (params.tau_soil_days * 24.0))  # D024 A2: slow-flow source
    a_q = np.exp(-1.0 / np.maximum(x4_hours, 1.0))
    if state is None:  # cold start from the first hour (independent of how a run is split)
        t_gw = t_air_c[0].copy()
        q_ref = np.maximum(q_total[0], Q_MIN)
        rain_w = np.zeros(n)
        rain_wt = np.zeros(n)
        t_w = np.full(n, np.nan)
    else:
        if state.t_water.shape != (n,):
            raise ValueError("temperature state does not match the series")
        t_gw, q_ref = state.t_gw.copy(), state.q_ref.copy()
        rain_w, rain_wt, t_w = state.rain_w.copy(), state.rain_wt.copy(), state.t_water.copy()
    out = np.empty((nt, n))
    t_in_all = np.empty((nt, n))
    tau0 = params.tau_factor * tc_hours
    for i in range(nt):
        t_gw += a_src * (t_air_c[i] - t_gw)
        q = np.maximum(q_total[i], 0.0)
        q_ref += a_gw * (q - q_ref)
        q_ref = np.maximum(q_ref, Q_MIN)
        rain_w = a_q * rain_w + precip_mm[i]
        rain_wt = a_q * rain_wt + precip_mm[i] * t_wb[i]
        t_quick = np.where(rain_w > 1e-9, rain_wt / np.maximum(rain_w, 1e-12), t_gw)
        slow = np.clip(q_slow[i], 0.0, q)
        t_in = np.where(q > 0, (slow * t_gw + (q - slow) * t_quick) / np.maximum(q, 1e-12), t_gw)
        t_in_all[i] = t_in
        if i == 0 and state is None:
            t_w = t_in.copy()
        qe = np.maximum(q, Q_MIN)
        depth = np.maximum(params.depth_coef * qe**DEPTH_EXP, H_MIN)
        tau = np.maximum(tau0 * (qe / q_ref) ** -VEL_EXP, 0.05)  # hours
        hf, dh = surface_flux(
            t_w, t_air_c[i], t_dew_c[i], wind_ms[i], sw_wm2[i], lw_wm2[i], p_kpa[i], params.shade
        )
        lam = -dh / (RHO_CW * depth) * 3600.0  # 1/h
        t_e = t_w - hf / dh
        a = 1.0 / tau + lam
        t_star = (t_in / tau + lam * t_e) / a
        decay = np.exp(-a)
        out[i] = t_star + (t_w - t_star) * (1.0 - decay) / a
        t_w = np.maximum(t_star + (t_w - t_star) * decay, 0.0)
        out[i] = np.maximum(out[i], 0.0)
    return TemperatureResult(out, t_in_all, TemperatureState(t_w, t_gw, q_ref, rain_w, rain_wt))
