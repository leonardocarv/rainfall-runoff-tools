import math

import pytest

from rainfall_runoff.models.base import WaterBalance, aggregate_balances


def _wb(**kw):
    base = dict(
        precipitation=10.0,
        external_inflow=0.0,
        evapotranspiration=2.0,
        discharge=5.0,
        other_outflow=0.0,
        storage_start=100.0,
        storage_end=103.0,
    )
    base.update(kw)
    return WaterBalance(**base)


def test_closed_balance_has_zero_residual():
    wb = _wb()
    assert wb.residual == pytest.approx(0.0)
    wb.check(abs_tol=1e-9)


def test_water_creation_is_detected():
    wb = _wb(storage_end=104.0)
    assert wb.residual == pytest.approx(-1.0)
    with pytest.raises(ValueError):
        wb.check(abs_tol=1e-6)


def test_non_finite_terms_rejected():
    with pytest.raises(ValueError):
        _wb(precipitation=math.nan).check(abs_tol=1.0)


@pytest.mark.parametrize("tol", [math.nan, math.inf, -1.0])
def test_invalid_tolerances_rejected(tol):
    with pytest.raises(ValueError):
        _wb().check(abs_tol=tol)


@pytest.mark.parametrize(
    "kw",
    [
        dict(discharge=-5.0, storage_end=113.0),  # negative Q balanced by storage
        dict(precipitation=-1.0, storage_end=92.0),
        dict(storage_start=-1.0, storage_end=2.0, precipitation=10.0, discharge=5.0),
    ],
)
def test_negative_terms_rejected_even_if_balanced(kw):
    wb = _wb(**kw)
    assert wb.residual == pytest.approx(0.0)
    with pytest.raises(ValueError, match="negative"):
        wb.check(abs_tol=1e-9)


def test_large_storage_does_not_widen_tolerance():
    wb = _wb(storage_start=10_000.0, storage_end=10_013.0)  # 10 mm created
    with pytest.raises(ValueError):
        wb.check(abs_tol=1e-9, rel_tol=1e-3)


def test_aggregate_catches_drift_and_discontinuity():
    steps = [
        _wb(storage_start=100.0 + i * 3.0001, storage_end=100.0 + (i + 1) * 3.0001)
        for i in range(1000)
    ]
    for s in steps:
        s.check(abs_tol=1e-3)  # each step within tolerance
    total = aggregate_balances(steps)
    with pytest.raises(ValueError):
        total.check(abs_tol=1e-3)
    with pytest.raises(ValueError, match="discontinuity"):
        aggregate_balances([_wb(), _wb(storage_start=200.0, storage_end=203.0)])
