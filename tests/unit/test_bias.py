import numpy as np
import pytest

from rainfall_runoff.forcing.bias import (
    apply_quantile_map,
    disaggregate,
    fit_quantile_map,
    monthly_factors,
    rescale_hourly,
)


def test_monthly_factors_ratio_and_default():
    model = np.array([1.0, 1.0, 2.0, np.nan])
    obs = np.array([2.0, 2.0, 4.0, 9.0])
    f = monthly_factors(model, obs, np.array([1, 1, 2, 2]))
    assert f[0] == pytest.approx(2.0) and f[1] == pytest.approx(2.0) and f[5] == 1.0


def test_quantile_map_identity_dry_days_and_missing():
    rng = np.random.default_rng(0)
    x = rng.gamma(0.5, 8, 2000)
    tab = fit_quantile_map(x, 1.5 * x)
    y = apply_quantile_map(np.array([0.0, 5.0, np.nan, x.max() * 2]), tab)
    assert y[0] == 0.0
    assert y[1] == pytest.approx(7.5, rel=0.02)
    assert np.isnan(y[2])  # missing stays missing
    assert y[3] == pytest.approx(3.0 * x.max(), rel=1e-6)  # constant-ratio extrapolation


def test_quantile_map_needs_data():
    with pytest.raises(ValueError):
        fit_quantile_map(np.ones(5), np.ones(5))


def test_rescale_and_disaggregate_conserve_daily_totals():
    hourly = np.array([0, 1, 3, 0, 0, 0], float)
    day = np.array([0, 0, 0, 1, 1, 1])
    new = np.array([8.0, 6.0])
    r = rescale_hourly(hourly, day, np.array([4.0, 0.0]), new)
    assert r[:3].sum() == pytest.approx(8.0) and r[3:].sum() == 0.0
    d = disaggregate(new, hourly, day)
    assert d[:3].sum() == pytest.approx(8.0)
    assert d[3:] == pytest.approx([2.0, 2.0, 2.0])  # uniform when the pattern is dry
