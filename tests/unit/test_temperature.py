"""River water temperature, lumped heat budget (D019)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import yaml

from rainfall_runoff import operational as ops
from rainfall_runoff.config import load_config
from rainfall_runoff.export.discharge import DischargeStats, read_product, write_product
from rainfall_runoff.forcing.pet import saturation_vapour_pressure
from rainfall_runoff.temperature.heat import (
    TemperatureParams,
    TemperatureState,
    run_temperature,
    surface_flux,
    wet_bulb_c,
)


def test_wet_bulb() -> None:
    assert wet_bulb_c(25.0, 25.0, 101.3) == pytest.approx(25.0, abs=1e-6)
    # 30 °C, 50 % RH at sea level: psychrometric charts give about 22 °C
    ea = 0.5 * saturation_vapour_pressure(30.0)
    td = 237.3 * np.log(ea / 0.6108) / (17.27 - np.log(ea / 0.6108))
    assert 21.5 < float(wet_bulb_c(30.0, td, 101.325)) < 22.6


def test_flux_derivative() -> None:
    args = [np.array([v]) for v in (24.0, 21.0, 3.0, 500.0, 400.0, 101.0, 0.2)]
    tw = np.array([22.0])
    h, dh = surface_flux(tw, *args)
    h2, _ = surface_flux(tw + 1e-4, *args)
    assert dh[0] < 0 and (h2 - h)[0] / 1e-4 == pytest.approx(dh[0], rel=1e-3)


def _met(nt: int, n: int, **kw: float) -> dict[str, np.ndarray]:
    base = {"t_air_c": 25.0, "t_dew_c": 20.0, "wind_ms": 2.0, "sw_wm2": 200.0, "lw_wm2": 400.0}
    base.update(kw)
    out = {k: np.full((nt, n), v) for k, v in base.items()}
    out["p_kpa"] = np.full((nt, n), 101.0)
    return out


def _params(n: int, shade: float = 0.2, tau: float = 0.5, depth: float = 0.3) -> TemperatureParams:
    return TemperatureParams(np.full(n, shade), np.full(n, tau), np.full(n, depth))


def test_limits_of_the_reach() -> None:
    nt, n = 24 * 40, 2
    met = _met(nt, n)
    q = np.full((nt, n), 5.0)
    zero = np.zeros((nt, n))
    tc = np.array([1e-3, 1e5])  # no time in the reach / essentially stagnant
    res = run_temperature(
        **met,
        precip_mm=zero,
        q_total=q,
        q_slow=q,
        tc_hours=tc,
        x4_hours=np.full(n, 5.0),
        params=_params(n),
    )
    # all slow flow, no rain: inflow at the groundwater (air) temperature
    assert res.t_inflow[-1, 0] == pytest.approx(25.0, abs=1e-6)
    assert res.t_mean[-1, 0] == pytest.approx(25.0, abs=0.01)
    # stagnant reach: water reaches the equilibrium temperature, net flux ~ 0
    p1 = (np.array([v]) for v in (25.0, 20.0, 2.0, 200.0, 400.0, 101.0, 0.2))
    h, _ = surface_flux(res.state_end.t_water[1:], *p1)
    assert abs(h[0]) < 1.0


def test_quick_flow_takes_rain_temperature() -> None:
    nt, n = 48, 1
    met = _met(nt, n, t_dew_c=18.0)
    rain = np.full((nt, n), 2.0)
    q = np.full((nt, n), 3.0)
    res = run_temperature(
        **met,
        precip_mm=rain,
        q_total=q,
        q_slow=np.zeros((nt, n)),
        tc_hours=np.array([2.0]),
        x4_hours=np.array([4.0]),
        params=_params(n),
    )
    tw = wet_bulb_c(25.0, 18.0, 101.0)
    assert res.t_inflow[-1, 0] == pytest.approx(float(tw), abs=1e-6)


def test_restart_reproduces_continuous_run() -> None:
    rng = np.random.default_rng(1)
    nt, n = 200, 3
    met = _met(nt, n)
    met["sw_wm2"] = np.clip(800 * np.sin(np.arange(nt) / 24 * 2 * np.pi), 0, None)[
        :, None
    ] * np.ones(n)
    rain = rng.exponential(0.5, (nt, n)) * (rng.random((nt, n)) < 0.2)
    q = 2.0 + rng.random((nt, n))
    qs = 0.6 * q
    kw = {
        "tc_hours": np.array([1.0, 3.0, 8.0]),
        "x4_hours": np.array([2.0, 4.0, 9.0]),
        "params": _params(n),
    }
    full = run_temperature(**met, precip_mm=rain, q_total=q, q_slow=qs, **kw)
    a = run_temperature(
        **{k: v[:120] for k, v in met.items()},
        precip_mm=rain[:120],
        q_total=q[:120],
        q_slow=qs[:120],
        **kw,
    )
    b = run_temperature(
        **{k: v[120:] for k, v in met.items()},
        precip_mm=rain[120:],
        q_total=q[120:],
        q_slow=qs[120:],
        state=a.state_end,
        **kw,
    )
    np.testing.assert_allclose(np.vstack([a.t_mean, b.t_mean]), full.t_mean, rtol=0, atol=1e-10)
    # diel cycle present and bounded
    assert 0.5 < np.ptp(full.t_mean[48:, 0]) < 15


def test_missing_input_is_rejected(tmp_path: Path) -> None:
    nt, n = 4, 1
    met = _met(nt, n)
    met["t_air_c"][2, 0] = np.nan
    q = np.ones((nt, n))
    with pytest.raises(ValueError, match="missing"):
        run_temperature(
            **met,
            precip_mm=np.zeros((nt, n)),
            q_total=q,
            q_slow=q,
            tc_hours=np.ones(1),
            x4_hours=np.ones(1),
            params=_params(1),
        )
    st = TemperatureState(*(np.arange(3.0) + i for i in range(5)))
    st.save(tmp_path / "s.temp.npz")
    np.testing.assert_array_equal(TemperatureState.load(tmp_path / "s.temp.npz").q_ref, st.q_ref)


def test_parameter_table_round_trip(tmp_path: Path) -> None:
    p = TemperatureParams.draw(50, seed=7)
    assert p.shade.min() >= 0 and p.shade.max() < 0.6 and p.tau_factor.min() >= 0.25
    p.write(tmp_path / "t.csv")
    q = TemperatureParams.read(tmp_path / "t.csv")
    np.testing.assert_allclose(q.depth_coef, p.depth_coef, atol=1e-6)


def test_product_v2_discharge_weighted_mean(tmp_path: Path) -> None:
    t = np.arange(
        np.datetime64("2030-01-01T01"), np.datetime64("2030-01-01T04"), np.timedelta64(1, "h")
    )
    q = np.ones((3, 1, 2)) * np.array([1.0, 3.0])
    temp = np.ones((3, 1, 2)) * np.array([20.0, 24.0])
    st = DischargeStats.from_members(t, q, ["era5"] * 3, [None] * 3, temp=temp)
    assert st.t_mean is not None and st.t_mean[0, 0] == pytest.approx(23.0)  # (20 + 72) / 4
    write_product(tmp_path, st, ["a"], [{"outlet_id": "a"}], {})
    rows, meta = read_product(tmp_path)
    assert meta["schema"] == "rrt-discharge-csv/2" and rows[0]["t_mean_c"] == "23.000"
    with pytest.raises(ValueError, match="temperature"):
        DischargeStats.concat([st, DischargeStats.from_members(t, q, ["era5"] * 3, [None] * 3)])


def test_ops_cycle_with_temperature(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.test_ops_synthetic_case import _case, _fake_gfs

    path = _case(tmp_path)
    TemperatureParams.draw(6, seed=1).write(tmp_path / "tparams.csv")
    cfg_d = yaml.safe_load(path.read_text())
    cfg_d["operational"]["temperature_parameter_table"] = "tparams.csv"
    path.write_text(yaml.safe_dump(cfg_d))
    cfg = load_config(path)
    _fake_gfs(monkeypatch, missing=set())
    code = ops.ops_cycle(cfg, now=datetime(2030, 1, 12, 10, tzinfo=UTC), fetch_era5=False)
    assert code == 0
    rows, meta = read_product(tmp_path / "out" / "cycles" / "2030011206")
    assert meta["schema"] == "rrt-discharge-csv/2" and "D019" in meta["decisions"]
    t = np.array([float(r["t_mean_c"]) for r in rows])
    assert np.all(np.isfinite(t)) and 10 < t.min() and t.max() < 35
    assert all(float(r["t_p10_c"]) <= float(r["t_p90_c"]) for r in rows)
    assert list((tmp_path / "state").glob("era5_*.temp.npz"))
    # a stored state without temperature is refused when temperature is configured
    t0, st = ops.latest_state(ops.load_case(cfg))
    assert st is not None and st.temp is not None


def test_interval_mean_matches_fine_integration() -> None:
    # one hour, constant forcing: the exact step and its mean against 3600 one-second steps
    met = _met(1, 1, sw_wm2=700.0)
    q = np.full((1, 1), 0.5)
    prm = _params(1, shade=0.0, tau=0.5, depth=0.2)
    st0 = TemperatureState(*(np.array([v]) for v in (18.0, 22.0, 0.5, 0.0, 0.0)))
    res = run_temperature(
        **met,
        precip_mm=np.zeros((1, 1)),
        q_total=q,
        q_slow=q,
        tc_hours=np.array([3.0]),
        x4_hours=np.array([3.0]),
        params=prm,
        state=st0,
    )
    from rainfall_runoff.temperature.heat import RHO_CW

    t_gw = 22.0 + (25.0 - 22.0) * (1 - np.exp(-1 / (365 * 24)))
    tau_s = 0.5 * 3.0 * 3600.0
    depth = 0.2 * 0.5**0.4
    t, acc = 18.0, 0.0
    for _ in range(3600):
        h, _ = surface_flux(np.array([t]), *(np.array([v]) for v in (25, 20, 2, 700, 400, 101, 0)))
        t += (t_gw - t) / tau_s + h[0] / (RHO_CW * depth)
        acc += t
    # linearisation over one hour: agreement to a few hundredths of a degree
    assert res.state_end.t_water[0] == pytest.approx(t, abs=0.05)
    assert res.t_mean[0, 0] == pytest.approx(acc / 3600, abs=0.05)


def test_ops_ordering_matches_single_outlet_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The (K*M) outlet-major layout gives each outlet its own forcing, tc and members."""
    from tests.unit.test_ops_synthetic_case import _case

    path = _case(tmp_path)
    TemperatureParams.draw(6, seed=1).write(tmp_path / "tparams.csv")
    d = yaml.safe_load(path.read_text())
    d["operational"]["temperature_parameter_table"] = "tparams.csv"
    path.write_text(yaml.safe_dump(d))
    case = ops.load_case(load_config(path))
    from rainfall_runoff.providers import era5

    g = era5.read_hours(
        ops.era5_dirs(case),
        np.datetime64("2030-01-01T00", "s"),
        np.datetime64("2030-01-03T00", "s"),
    )
    r = ops.step(case, g, None)
    assert r.temp is not None
    cf = ops.forcing_for(case, g)
    cm = ops.meteo_for(case, g)
    _, q_slow, _ = ops.simulate(case, cf, None)
    tp = case.temperature
    assert tp is not None and case.tc_hours is not None
    for k in range(2):
        one = run_temperature(
            *(
                np.repeat(getattr(cm, n)[:, k : k + 1], 6, axis=1)
                for n in ("t_air_c", "t_dew_c", "wind_ms", "sw_wm2", "lw_wm2", "p_kpa")
            ),
            precip_mm=np.repeat(cf.precip_mm[:, k : k + 1], 6, axis=1),
            q_total=r.q[:, k, :],
            q_slow=q_slow[:, k, :],
            tc_hours=np.full(6, case.tc_hours[k]),
            x4_hours=case.params["x4"][k],
            params=tp,
        )
        np.testing.assert_allclose(r.temp[:, k, :], one.t_mean, rtol=0, atol=1e-12)
    assert case.tc_hours[0] != case.tc_hours[1]


def test_state_without_temperature_and_stale_statistics_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_ops_synthetic_case import _case

    path = _case(tmp_path)
    cfg = load_config(path)
    ops.run_hindcast(ops.load_case(cfg))  # discharge only
    TemperatureParams.draw(6, seed=1).write(tmp_path / "tparams.csv")
    d = yaml.safe_load(path.read_text())
    d["operational"]["temperature_parameter_table"] = "tparams.csv"
    path.write_text(yaml.safe_dump(d))
    case = ops.load_case(load_config(path))
    with pytest.raises(ops.OpsError, match="other parameters"):
        ops.latest_state(case)
    with pytest.raises(ops.OpsError, match="other tables"):
        ops.load_hindcast(
            case, np.datetime64("2030-01-01T00", "s"), np.datetime64("2030-01-02T00", "s")
        )


def test_schema_v1_still_read(tmp_path: Path) -> None:
    t = np.arange(
        np.datetime64("2030-01-01T01"), np.datetime64("2030-01-01T03"), np.timedelta64(1, "h")
    )
    st = DischargeStats.from_members(t, np.ones((2, 1, 3)), ["era5"] * 2, [None] * 2)
    write_product(tmp_path, st, ["a"], [{"outlet_id": "a"}], {})
    rows, meta = read_product(tmp_path)
    assert meta["schema"] == "rrt-discharge-csv/1" and "t_mean_c" not in rows[0]


def test_legacy_table_reads_as_one_year_and_soil_scale_passes_annual_cycle(tmp_path: Path) -> None:
    (tmp_path / "old.csv").write_text("member,shade,tau_factor,depth_coef\n0,0.1,0.5,0.3\n")
    old = TemperatureParams.read(tmp_path / "old.csv")
    assert old.tau_soil_days is not None and old.tau_soil_days[0] == 365.0
    # two years of a 6 °C annual air-temperature cycle, slow flow only
    nt = 24 * 730
    air = 23.0 + 3.0 * np.sin(2 * np.pi * np.arange(nt) / (24 * 365.0))
    met = _met(nt, 2)
    met["t_air_c"] = np.repeat(air[:, None], 2, axis=1)
    met["t_dew_c"] = met["t_air_c"] - 4.0
    q = np.full((nt, 2), 5.0)
    prm = TemperatureParams(np.zeros(2), np.full(2, 1e-4), np.full(2, 0.3), np.array([30.0, 365.0]))
    res = run_temperature(
        **met,
        precip_mm=np.zeros((nt, 2)),
        q_total=q,
        q_slow=q,
        tc_hours=np.ones(2),
        x4_hours=np.ones(2),
        params=prm,
    )
    amp = np.ptp(res.t_inflow[24 * 365 :], axis=0) / 2
    assert amp[0] > 2.5 > 1.0 > amp[1]  # 30 d keeps most of the 3 °C amplitude; 1 yr does not
    p = TemperatureParams.draw(20, seed=1)
    p.write(tmp_path / "new.csv")
    assert TemperatureParams.read(tmp_path / "new.csv").tau_soil_days.min() >= 15  # type: ignore[union-attr]


def test_metadata_lists_d024_for_shallow_source_tables(tmp_path: Path) -> None:
    from tests.unit.test_ops_synthetic_case import _case

    path = _case(tmp_path)
    TemperatureParams.draw(6, seed=1).write(tmp_path / "tparams.csv")
    d = yaml.safe_load(path.read_text())
    d["operational"]["temperature_parameter_table"] = "tparams.csv"
    path.write_text(yaml.safe_dump(d))
    assert "D024" in ops._decisions(ops.load_case(load_config(path)))
