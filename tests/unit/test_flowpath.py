import numpy as np
import pytest

from rainfall_runoff.terrain.flowpath import kirpich_tc_hours, longest_flow_path


def test_longest_path_on_a_straight_channel_with_tributary():
    # 1 x 5 row flowing east into the outlet at column 4, plus one cell north of col 0
    ptr = np.zeros((2, 5), int)
    ptr[1, :4] = 2  # east
    ptr[0, 0] = 8  # south into (1, 0)
    z = np.array([[50.0, 0, 0, 0, 0], [40.0, 30, 20, 10, 0]])
    fp = longest_flow_path(ptr, z, (1, 4), 30.0)
    assert fp.head_rowcol == (0, 0)
    assert fp.length_m == pytest.approx(5 * 30.0)
    assert fp.drop_m == pytest.approx(50.0)


def test_kirpich_reference_value():
    # 0.0195 * 1000^0.77 * 0.01^-0.385 min
    expected = 0.0195 * 1000**0.77 * 0.01**-0.385 / 60
    assert kirpich_tc_hours(1000.0, 0.01) == pytest.approx(expected)
    with pytest.raises(ValueError):
        kirpich_tc_hours(0.0, 0.01)
