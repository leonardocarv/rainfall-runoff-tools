from datetime import UTC

import numpy as np
import pytest

from rainfall_runoff.forcing.accumulation import (
    AccumulationFlag as F,
)
from rainfall_runoff.forcing.accumulation import (
    deaccumulate,
    depth_to_mm,
    rate_to_mm,
)

H = np.timedelta64(1, "h")
T0 = np.datetime64("2024-01-01T00:00:00", "s")


def _contiguous(r):
    return np.all(r.interval_start[1:] == r.interval_end[:-1])


def test_per_record_windows_era5_like():
    ends = T0 + np.arange(1, 5) * H
    r = deaccumulate(ends - H, ends, [1.0, 0.0, 2.0, np.nan])
    np.testing.assert_array_equal(r.depth[:3], [1.0, 0.0, 2.0])
    assert np.isnan(r.depth[3]) and r.flag[3] == F.MISSING
    assert _contiguous(r) and np.all(r.interval_end - r.interval_start == H)


def test_daily_reset_era5_land_like():
    # 1 mm every hour over two days; 00 UTC record closes the previous day.
    ends = T0 + np.arange(1, 49) * H
    day_start = ends - np.timedelta64(1, "s")
    starts = day_start.astype("datetime64[D]").astype("datetime64[s]")
    hours_since = (ends - starts) // H
    r = deaccumulate(starts, ends, hours_since.astype(float))
    np.testing.assert_allclose(r.depth, 1.0)
    assert _contiguous(r) and np.all(r.interval_end - r.interval_start == H)
    assert np.all(r.flag == 0)


def test_from_forecast_start_ifs_like_with_step_change():
    steps = np.r_[np.arange(3, 145, 3), np.arange(150, 241, 6)]
    ends = T0 + steps * H
    starts = np.full(steps.shape, T0)
    rate = 0.5  # mm/h
    r = deaccumulate(starts, ends, rate * steps)
    lengths = (r.interval_end - r.interval_start) // H
    np.testing.assert_array_equal(lengths, np.r_[np.full(48, 3), np.full(16, 6)])
    np.testing.assert_allclose(r.depth, rate * lengths)
    assert _contiguous(r)


def test_bucket_gfs_like_including_three_hourly_after_f120():
    hourly = np.arange(1, 121)
    three = np.arange(123, 145, 3)
    steps = np.r_[hourly, three]
    bucket_start = np.r_[((hourly - 1) // 6) * 6, ((three - 1) // 6) * 6]
    rate = 2.0
    totals = rate * (steps - bucket_start)
    r = deaccumulate(T0 + bucket_start * H, T0 + steps * H, totals)
    lengths = (r.interval_end - r.interval_start) // H
    np.testing.assert_array_equal(lengths, np.r_[np.ones(120), np.full(three.size, 3)])
    np.testing.assert_allclose(r.depth, rate * lengths)
    assert _contiguous(r)


def test_window_total_is_conserved():
    ends = T0 + np.arange(1, 7) * H
    totals = np.cumsum([0.2, 0.0, 3.1, 0.4, 0.0, 1.3])
    r = deaccumulate(np.full(6, T0), ends, totals)
    assert r.depth.sum() == pytest.approx(totals[-1])


def test_missing_is_never_zero():
    ends = T0 + np.arange(1, 5) * H
    r = deaccumulate(np.full(4, T0), ends, [1.0, 2.0, np.nan, 4.0])
    assert r.depth[1] == 1.0
    assert np.isnan(r.depth[2]) and np.isnan(r.depth[3])
    assert r.flag[2] == F.MISSING and r.flag[3] == F.MISSING


def test_negative_increment_flagged_not_clipped():
    ends = T0 + np.arange(1, 3) * H
    starts = np.full(2, T0)
    r = deaccumulate(starts, ends, [2.0, 1.9999])
    assert np.isnan(r.depth[1]) and r.flag[1] == F.NEGATIVE
    r = deaccumulate(starts, ends, [2.0, 1.9999], negative_tolerance=1e-3)
    assert r.depth[1] == 0.0 and r.flag[1] == F.ROUNDED


def test_overlapping_new_window_is_not_derivable():
    starts = np.array([T0, T0 + 1 * H])
    ends = np.array([T0 + 3 * H, T0 + 4 * H])
    r = deaccumulate(starts, ends, [3.0, 3.0])
    assert np.isnan(r.depth[1]) and r.flag[1] & F.OVERLAP


def test_gap_between_windows_keeps_bounds():
    starts = np.array([T0, T0 + 5 * H])
    ends = starts + H
    r = deaccumulate(starts, ends, [1.0, 2.0])
    np.testing.assert_array_equal(r.depth, [1.0, 2.0])
    assert r.interval_start[1] == T0 + 5 * H


def test_extra_axes_processed_elementwise():
    ends = T0 + np.arange(1, 4) * H
    totals = np.array([[1.0, 0.0, np.nan], [3.0, 0.5, 1.0], [6.0, 0.5, 2.0]])
    r = deaccumulate(np.full(3, T0), ends, totals)
    np.testing.assert_allclose(r.depth[:, 0], [1.0, 2.0, 3.0])
    np.testing.assert_allclose(r.depth[:, 1], [0.0, 0.5, 0.0])
    assert np.isnan(r.depth[0, 2]) and np.isnan(r.depth[1, 2]) and r.depth[2, 2] == 1.0


@pytest.mark.parametrize(
    "starts, ends",
    [
        ([T0, T0], [T0 + 2 * H, T0 + 1 * H]),  # not increasing
        ([T0], [T0]),  # empty window
    ],
)
def test_invalid_inputs_raise(starts, ends):
    with pytest.raises(ValueError):
        deaccumulate(np.array(starts), np.array(ends), np.zeros(len(starts)))


def test_unit_conversions():
    np.testing.assert_allclose(depth_to_mm([0.001, 0.0], "m"), [1.0, 0.0])
    np.testing.assert_allclose(depth_to_mm([2.0], "kg m**-2"), [2.0])
    np.testing.assert_allclose(rate_to_mm([4.0], "mm/h", 1800), [2.0])
    np.testing.assert_allclose(rate_to_mm([1e-4], "kg m-2 s-1", 3600), [0.36])
    assert np.isnan(depth_to_mm([np.nan], "m")[0])
    with pytest.raises(ValueError):
        depth_to_mm([1.0], "inches")
    with pytest.raises(ValueError):
        rate_to_mm([1.0], "mm/h", 0)


def test_masked_values_are_missing():
    ends = T0 + np.arange(1, 3) * H
    r = deaccumulate(np.full(2, T0), ends, np.ma.masked_array([1.0, 2.0], mask=[0, 1]))
    assert np.isnan(r.depth[1]) and r.flag[1] == F.MISSING


def test_non_finite_totals_are_missing():
    ends = T0 + np.arange(1, 4) * H
    r = deaccumulate(ends - H, ends, [np.inf, -np.inf, 1.0])
    assert np.all(np.isnan(r.depth[:2])) and np.all(r.flag[:2] == F.MISSING)


@pytest.mark.parametrize(
    "starts, ends",
    [
        (np.array([T0, "NaT"], dtype="datetime64[s]"), np.array([T0 + H, T0 + 2 * H])),
        (np.array([T0, T0]), np.array([T0 + H, "NaT"], dtype="datetime64[s]")),
        (np.array(["2024-01-01T00:00:00.5"], dtype="datetime64[ms]"),
         np.array([T0 + H])),
    ],
)
def test_bad_times_rejected(starts, ends):
    with pytest.raises(ValueError):
        deaccumulate(starts, ends, np.zeros(len(starts)))


def test_timezone_aware_times_rejected_naive_accepted():
    from datetime import datetime, timedelta

    aware = [datetime(2024, 1, 1, tzinfo=UTC)]
    with pytest.raises(ValueError, match="timezone"):
        deaccumulate(aware, [aware[0] + timedelta(hours=1)], [1.0])
    naive = [datetime(2024, 1, 1)]
    r = deaccumulate(naive, [naive[0] + timedelta(hours=1)], [1.0])
    assert r.depth[0] == 1.0


@pytest.mark.parametrize("tol", [np.inf, np.nan, -1.0])
def test_bad_tolerance_rejected(tol):
    with pytest.raises(ValueError):
        deaccumulate([T0], [T0 + H], [1.0], negative_tolerance=tol)


def test_scalar_totals_rejected():
    with pytest.raises(ValueError):
        deaccumulate([T0], [T0 + H], 1.0)


def test_era5_grib_encoding_06_18_bases_one_hour_steps():
    # As observed in a real ERA5 GRIB (docs/audit/FORCING_SAMPLE_ERA5.md): base times
    # 06 and 18 UTC, startStep n-1 -> endStep n for n = 1..12, stepType accum.
    bases = [T0 - 6 * H + k * 12 * H for k in range(4)]  # 18 UTC prev day, 06, 18, 06
    starts, ends = [], []
    for b in bases:
        for n in range(1, 13):
            starts.append(b + (n - 1) * H)
            ends.append(b + n * H)
    rng = np.random.default_rng(0)
    vals = rng.gamma(0.3, 2.0, size=len(ends))
    r = deaccumulate(np.array(starts), np.array(ends), vals)
    np.testing.assert_allclose(r.depth, vals)  # each record is its own 1 h window
    assert _contiguous(r) and np.all(r.interval_end - r.interval_start == H)
    # The record valid at 00 UTC covers 23-00 UTC of the previous day.
    i = int(np.where(r.interval_end == T0)[0][0])
    assert r.interval_start[i] == T0 - H
