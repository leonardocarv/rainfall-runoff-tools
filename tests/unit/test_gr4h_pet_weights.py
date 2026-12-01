import numpy as np
import pytest

from rainfall_runoff.forcing.pet import et0_hourly, slope_svp, wind_2m
from rainfall_runoff.forcing.weights import area_weights
from rainfall_runoff.models.gr4h import mass_balance_residual, run_gr4h, uh_ordinates

# ----------------------------------------------------------------- GR4H


def test_uh_ordinates_sum_to_one_and_bases():
    o1, o2 = uh_ordinates([3.0, 10.5, 40.0])
    np.testing.assert_allclose(o1.sum(axis=0), 1.0, atol=1e-12)
    np.testing.assert_allclose(o2.sum(axis=0), 1.0, atol=1e-12)
    # UH1 of X4 = 3 h ends after 3 ordinates, UH2 after 6
    assert np.all(o1[3:, 0] == 0) and o1[2, 0] > 0
    assert np.all(o2[6:, 0] == 0) and o2[5, 0] > 0


def test_uh_rejects_bad_x4():
    with pytest.raises(ValueError):
        uh_ordinates([0.1])


def _forcing(nt=24 * 400, seed=1):
    rng = np.random.default_rng(seed)
    p = np.where(rng.random(nt) < 0.08, rng.gamma(0.6, 4.0, nt), 0.0)
    hour = np.arange(nt) % 24
    e = np.clip(0.25 * np.sin((hour - 6) / 12 * np.pi), 0, None)
    return p, e


def test_mass_balance_closes_without_exchange():
    p, e = _forcing()
    res = run_gr4h(p, e, x1=[150, 350, 900], x2=0.0, x3=[40, 90, 250], x4=[5, 30, 60])
    np.testing.assert_allclose(mass_balance_residual(p, res), 0.0, atol=1e-8)
    assert np.all(res.q >= 0) and np.all(res.ae >= 0)
    assert np.all(res.ae <= e[:, None] + p[:, None] + 1e-12)


def test_mass_balance_closes_with_exchange():
    p, e = _forcing(seed=2)
    res = run_gr4h(p, e, x1=300, x2=[-0.05, 0.02], x3=80, x4=20)
    np.testing.assert_allclose(mass_balance_residual(p, res), 0.0, atol=1e-8)


def test_no_rain_recession_is_monotonic():
    nt = 500
    res = run_gr4h(np.zeros(nt), np.zeros(nt), x1=300, x2=0, x3=80, x4=10)
    q = res.q[:, 0]
    assert np.all(np.diff(q[30:]) <= 1e-15)


def test_missing_forcing_is_rejected_not_zeroed():
    p, e = _forcing(nt=100)
    p[10] = np.nan
    with pytest.raises(ValueError, match="missing"):
        run_gr4h(p, e, 300, 0, 80, 10)


def test_negative_pet_rejected():
    p, e = _forcing(nt=100)
    e[3] = -0.1
    with pytest.raises(ValueError):
        run_gr4h(p, e, 300, 0, 80, 10)


# ----------------------------------------------------------------- PET


def test_fao56_example19_daytime_hour():
    # FAO-56 Example 19 (N'Diaye, 14-15 h): T 38 °C, ea 3.445 kPa, u2 3.3 m/s,
    # Rn 1.749 MJ/m2/h, altitude 8 m (P ~101.2 kPa): ET0 = 0.63 mm/h.
    et0 = et0_hourly(38.0, 3.445, 3.3, 1.749, 101.2, True)
    assert et0 == pytest.approx(0.63, abs=0.01)
    assert slope_svp(38.0) == pytest.approx(0.358, abs=0.001)


def test_wind_profile_10m_to_2m():
    assert wind_2m(1.0) == pytest.approx(0.748, abs=0.001)


# ----------------------------------------------------------------- weights


def test_area_weights_sum_to_one_and_split():
    # UTM 23S label raster of 2x4 cells spanning two 0.25 deg columns
    labels = np.array([[1, 1, 2, 2], [1, 1, 2, 2]])
    from pyproj import Transformer

    fw = Transformer.from_crs("EPSG:4326", "EPSG:32723", always_xy=True)
    x0, y0 = fw.transform(-43.126, -22.80)  # just west of the -43.125 boundary
    cell = 1.0
    tr = (cell, 0.0, x0 - 2 * cell, 0.0, -cell, y0)
    lat = np.array([-22.75, -23.0])
    lon = np.array([-43.25, -43.0])
    w = area_weights(labels, tr, "EPSG:32723", lat, lon, [1, 2])
    np.testing.assert_allclose(w.sum(axis=(1, 2)), 1.0)
    assert w[0, 0, 0] == 1.0  # label 1 in the western cell


def test_area_weights_outside_grid_raises():
    labels = np.ones((2, 2), int)
    tr = (30.0, 0.0, 690000.0, 0.0, -30.0, 7480000.0)
    with pytest.raises(ValueError, match="outside"):
        area_weights(
            labels, tr, "EPSG:32723", np.array([-10.0, -10.25]), np.array([-50.0, -49.75]), [1]
        )
