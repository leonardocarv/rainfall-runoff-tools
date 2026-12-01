"""Tests for the impervious-fraction wrapper around GR4H (D015)."""

import numpy as np
import pytest

from rainfall_runoff.models.gr4h import mass_balance_residual, run_gr4h
from rainfall_runoff.models.impervious import run_gr4h_impervious


def _forcing(nt: int = 600) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(1)
    p = np.where(rng.random(nt) < 0.1, rng.gamma(0.8, 4.0, nt), 0.0)
    e = 0.15 * np.clip(np.sin(np.arange(nt) * 2 * np.pi / 24), 0, None)
    return p, e


def test_zero_fraction_equals_gr4h() -> None:
    p, e = _forcing()
    a = run_gr4h(p, e, [300.0, 800.0], [-0.1, 0.0], [80.0, 200.0], [3.0, 10.0])
    b = run_gr4h_impervious(p, e, [300.0, 800.0], [-0.1, 0.0], [80.0, 200.0], [3.0, 10.0], 0.0)
    np.testing.assert_allclose(b.q, a.q)
    np.testing.assert_allclose(b.ae, a.ae)


def test_mass_balance_closes_with_impervious() -> None:
    p, e = _forcing()
    res = run_gr4h_impervious(p, e, 400.0, -0.2, 100.0, [2.0, 7.5], [0.2, 0.6])
    np.testing.assert_allclose(mass_balance_residual(p, res), 0.0, atol=1e-8)


def test_impervious_volume_and_timing() -> None:
    nt = 100
    p = np.zeros(nt)
    p[10] = 10.0
    e = np.full(nt, 0.5)
    res = run_gr4h_impervious(p, e, 2000.0, 0.0, 50.0, 4.0, 0.5)
    base = run_gr4h(p, e, 2000.0, 0.0, 50.0, 4.0)
    q_imp = (res.q - 0.5 * base.q) / 0.5
    assert q_imp[:10].sum() == pytest.approx(0.0)
    assert q_imp.sum() == pytest.approx(9.5)  # P - E within the rainy hour
    assert q_imp[10:14].sum() == pytest.approx(9.5)  # within the UH1 base (X4 = 4 h)
    assert res.q[10:14].max() > base.q[10:14].max()  # faster, higher event response


@pytest.mark.parametrize("f", [-0.1, 1.0, np.nan])
def test_invalid_fraction(f: float) -> None:
    p, e = _forcing(48)
    with pytest.raises(ValueError):
        run_gr4h_impervious(p, e, 300.0, 0.0, 80.0, 3.0, f)
