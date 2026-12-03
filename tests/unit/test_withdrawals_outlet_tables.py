"""Withdrawals (D020) and per-outlet parameter tables (D021) in the operational chain."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import yaml

from rainfall_runoff import operational as ops
from rainfall_runoff.config import load_config
from rainfall_runoff.parameters import Donor, regional_ensemble, write_table
from rainfall_runoff.providers import era5
from tests.unit.test_ops_synthetic_case import _case

T0 = np.datetime64("2030-01-01T00", "s")
T1 = np.datetime64("2030-01-05T00", "s")


def _with(tmp: Path, **op: object) -> ops.Case:
    tmp.mkdir(exist_ok=True)
    path = _case(tmp)
    d = yaml.safe_load(path.read_text())
    d["operational"].update(op)
    path.write_text(yaml.safe_dump(d))
    return ops.load_case(load_config(path))


def test_withdrawal_subtracts_floors_and_flags(tmp_path: Path) -> None:
    base = _with(tmp_path / "a")
    g = era5.read_hours(ops.era5_dirs(base), T0, T1)
    q0 = ops.step(base, g, None).q
    rate = float(np.percentile(q0[:, 0, :], 50))  # limits about half of the member-hours
    wd = [{"outlet_id": "north_river", "name": "intake_x", "rate_m3s": rate}]
    case = _with(tmp_path / "b", withdrawals=wd)
    r = ops.step(case, g, None)
    np.testing.assert_allclose(r.q[:, 0, :], np.maximum(q0[:, 0, :] - rate, 0.0))
    np.testing.assert_array_equal(r.q[:, 1, :], q0[:, 1, :])
    assert r.limited is not None and r.limited[:, 0].any() and not r.limited[:, 1].any()
    assert case.outlet_flags == {"north_river": ["net_of_withdrawal"]}
    assert "withdrawals" in case.fingerprint
    with pytest.raises(Exception, match="unknown outlet"):
        _with(tmp_path / "c", withdrawals=[{**wd[0], "outlet_id": "nowhere"}])


def test_outlet_parameter_table_replaces_one_outlet(tmp_path: Path) -> None:
    base = _with(tmp_path / "a")
    ev = np.column_stack(
        [
            np.linspace(900, 1100, 10),
            np.full(10, -0.01),
            np.linspace(150, 200, 10),
            np.linspace(20, 30, 10),
            np.linspace(0.80, 0.82, 10),
        ]
    )
    (tmp_path / "b").mkdir()
    write_table(regional_ensemble([Donor("own", ev, 10.0)], 6, seed=5), tmp_path / "b" / "own.csv")
    case = _with(tmp_path / "b", outlet_parameter_tables={"south_river": "own.csv"})
    assert np.array_equal(case.params["x1"][0], base.params["x1"][0])
    assert not np.array_equal(case.params["x1"][1], base.params["x1"][1])
    assert case.params["x1"][1].min() >= 900  # from the outlet's own table
    # X4 scaled by tc_outlet / tc_donor (south_river tc 8 h, donor 10 h)
    assert case.params["x4"][1].max() <= 30 * 8 / 10 + 1e-9
    assert "outlet_parameter_table_sha256:south_river" in case.fingerprint


def test_limited_flags_round_trip_and_tokens(tmp_path: Path) -> None:
    from rainfall_runoff.export.discharge import DischargeStats, read_product, write_product

    wd = [{"outlet_id": "north_river", "name": "intake_x", "rate_m3s": 1e6}]  # always limited
    case = _with(tmp_path / "a", withdrawals=wd)
    g = era5.read_hours(ops.era5_dirs(case), T0, T1)
    r = ops.step(case, g, None)
    n = g.interval_end.size
    st = DischargeStats.from_members(
        g.interval_end, r.q, ["era5"] * n, [None] * n, limited=r.limited
    )
    ops.store_hindcast(case, st)
    back = ops.load_hindcast(case, T0, T1)
    assert back is not None and back.limited is not None
    np.testing.assert_array_equal(back.limited, st.limited)
    write_product(
        tmp_path / "p",
        back,
        case.outlet_ids,
        [{"outlet_id": k} for k in case.outlet_ids],
        {},
        outlet_flags=case.outlet_flags,
    )
    rows, _ = read_product(tmp_path / "p")
    north = [x["quality_flag"] for x in rows if x["outlet_id"] == "north_river"]
    south = [x["quality_flag"] for x in rows if x["outlet_id"] == "south_river"]
    assert all("net_of_withdrawal" in f and "withdrawal_limited" in f for f in north)
    assert not any("withdrawal" in f for f in south)
    assert all(float(x["q_mean_m3s"]) == 0 for x in rows if x["outlet_id"] == "north_river")


def test_choose_forecast_ifs_then_gfs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, datetime

    case = _with(tmp_path / "a", forecast_provider="ifs", ifs_dir="ifs")
    now = datetime(2030, 1, 12, 21, 0, tzinfo=UTC)
    seen: list[tuple[str, str]] = []

    def complete(c: object, cycle: datetime, leads: range, provider: str = "gfs") -> bool:
        seen.append((provider, cycle.strftime("%d%H")))
        return provider == "gfs" and cycle.hour == 12

    monkeypatch.setattr(ops, "_complete", complete)
    cycle, old, prov = ops.choose_forecast(case, now)
    assert prov == "gfs" and cycle.hour == 12 and not old
    assert seen[0] == ("ifs", "1212")  # IFS delay 7 h: 18 UTC not yet a candidate at 21 UTC

    def only_old_ifs(c: object, cycle: datetime, leads: range, provider: str = "gfs") -> bool:
        return provider == "ifs" and cycle.strftime("%d%H") == "1200"

    monkeypatch.setattr(ops, "_complete", only_old_ifs)
    cycle, old, prov = ops.choose_forecast(case, now)
    assert prov == "ifs" and cycle.hour == 0 and old
