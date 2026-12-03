"""ECMWF IFS open-data provider (D022): step selection, fetch control flow, disaggregation."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from rainfall_runoff.providers import ifs
from rainfall_runoff.providers.gfs import BBox

CYC = datetime(2026, 12, 3, 0, tzinfo=UTC)
LAT = np.array([-22.0, -22.25])
LON = np.array([-43.0, -42.75])
BOX = BBox(-22.0, -43.0, -22.25, -42.75)


def test_steps_for_leads() -> None:
    assert ifs.steps_for_leads(range(1, 7)) == [0, 3, 6]
    assert ifs.steps_for_leads(range(0, 121)) == list(range(0, 121, 3))
    assert ifs.steps_for_leads(range(11, 13)) == [9, 12]
    assert ifs.steps_for_leads([4]) == [3, 6]


def _write_steps(root: Path, steps: dict[int, dict[str, float]]) -> None:
    for s, v in steps.items():
        f = ifs.step_file(root, CYC, s)
        f.parent.mkdir(parents=True, exist_ok=True)
        arrays = {k: np.full((2, 2), val) for k, val in v.items()}
        arrays.update({f"quantum_{k}": np.float64(1e-6) for k in v})
        np.savez(f, lat=LAT, lon=LON, **arrays)


def _acc(s: int) -> dict[str, float]:
    return {
        "tp": 0.001 * s,  # 1 mm per hour, m from start
        "ssrd": 2.0e6 * s,
        "strd": 1.2e6 * s,
        "t2m": 290.0 + s,
        "d2m": 285.0,
        "u10": 1.0,
        "v10": 0.0,
        "sp": 1.0e5,
    }


def test_disaggregation_conserves_and_interpolates(tmp_path: Path) -> None:
    _write_steps(tmp_path, {s: _acc(s) for s in (9, 12, 15, 18)})
    g = ifs.read_cycle(tmp_path, CYC, range(10, 19))  # 10..18 UTC, daytime in Rio
    np.testing.assert_allclose(g.tp_mm, 1.0)
    np.testing.assert_allclose(g.strd_j, 1.2e6)
    # ssrd: window totals conserved, hourly split by insolation (not uniform at 10-12 UTC)
    for w in range(3):
        np.testing.assert_allclose(g.ssrd_j[3 * w : 3 * w + 3].sum(axis=0), 6.0e6, rtol=1e-12)
    assert g.ssrd_j[0, 0, 0] < g.ssrd_j[2, 0, 0]  # morning rises
    # instantaneous: mean of the two ends of each hour, linear between steps
    np.testing.assert_allclose(g.t2m_k[:, 0, 0], 290.0 + np.arange(10, 19) - 0.5)
    assert g.lat[0] > g.lat[-1]


def test_night_window_has_no_shortwave(tmp_path: Path) -> None:
    v = {s: _acc(s) for s in (0, 3, 6)}
    for s in v:
        v[s]["ssrd"] = 0.0
    _write_steps(tmp_path, v)
    g = ifs.read_cycle(tmp_path, CYC, range(1, 7))
    assert np.all(g.ssrd_j == 0)
    w = ifs._toa_weights(LAT, LON, np.array(["2026-12-03T03:00:00"], dtype="datetime64[s]"))
    assert np.all(w == 0)  # 00 local time


def test_negative_increment_raises_and_missing_step_is_nan(tmp_path: Path) -> None:
    v = {s: _acc(s) for s in (0, 3, 6)}
    v[6]["tp"] = 0.0  # tp decreases: not rounding
    _write_steps(tmp_path, v)
    with pytest.raises(ifs.IFSError, match="negative"):
        ifs.read_cycle(tmp_path, CYC, range(1, 7))
    ifs.step_file(tmp_path, CYC, 6).unlink()
    g = ifs.read_cycle(tmp_path, CYC, range(1, 7))
    assert np.all(np.isfinite(g.tp_mm[:3])) and np.all(np.isnan(g.tp_mm[3:]))
    assert g.notes["missing_steps"] == 1


def test_fetch_uses_index_ranges_and_falls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = "\n".join(
        json.dumps({"param": p, "levtype": "sfc", "_offset": 100 * i, "_length": 20})
        for i, p in enumerate(["lcc", *ifs.PARAMS])
    )
    calls: list[tuple[str, tuple[int, int] | None]] = []

    def opener(url: str, rng: tuple[int, int] | None, timeout: float) -> bytes:
        calls.append((url, rng))
        if url.startswith(ifs.HOSTS[0]):
            raise OSError("down")
        if url.endswith(".index"):
            if "-6h-" in url:
                raise OSError("404")
            return index.encode()
        assert rng is not None
        return (b"GRIB" + json.dumps(rng).encode()).ljust(rng[1] - rng[0] + 1)

    by_offset = {100 * i: p for i, p in enumerate(["lcc", *ifs.PARAMS])}

    def decode(msg: bytes, box: BBox) -> tuple[str, np.ndarray, np.ndarray, np.ndarray, float]:
        off = json.loads(msg[4:])[0]
        return by_offset[off], LAT, LON, np.zeros((2, 2)), 1e-3

    monkeypatch.setattr(ifs, "_decode_crop", decode)
    rep = ifs.fetch_cycle(tmp_path, CYC, [0, 3, 6, 9], BOX, opener=opener, sleep=lambda s: None)
    assert rep.fetched == [0, 3] and rep.missing == [6, 9]  # stop at the first missing step
    ranges = [r for u, r in calls if r is not None and u.startswith(ifs.HOSTS[1])]
    assert len(ranges) == 16 and (0, 19) not in ranges  # 8 params per step, "lcc" skipped
    with np.load(ifs.step_file(tmp_path, CYC, 3)) as z:
        assert set(ifs.PARAMS.values()) <= set(z.files)
    assert len((tmp_path / "manifest.jsonl").read_text().splitlines()) == 2


def _grib(short: str, lon0: float) -> bytes:
    import eccodes

    h = eccodes.codes_grib_new_from_samples("regular_ll_sfc_grib2")
    try:
        ni, nj = 8, 5
        eccodes.codes_set(h, "Ni", ni)
        eccodes.codes_set(h, "Nj", nj)
        eccodes.codes_set(h, "latitudeOfFirstGridPointInDegrees", -21.5)
        eccodes.codes_set(h, "latitudeOfLastGridPointInDegrees", -22.5)
        eccodes.codes_set(h, "longitudeOfFirstGridPointInDegrees", lon0)
        eccodes.codes_set(h, "longitudeOfLastGridPointInDegrees", lon0 + 1.75)
        eccodes.codes_set(h, "iDirectionIncrementInDegrees", 0.25)
        eccodes.codes_set(h, "jDirectionIncrementInDegrees", 0.25)
        eccodes.codes_set(h, "shortName", short)
        vals = np.arange(ni * nj, dtype=float)
        eccodes.codes_set_values(h, vals)
        return bytes(eccodes.codes_get_message(h))
    finally:
        eccodes.codes_release(h)


def test_decode_crop_real_grib_message() -> None:
    msg = _grib("2t", 316.0)  # 0..360 longitudes: 316.0 .. 317.75 = -44.0 .. -42.25
    name, lat, lon, vals, q = ifs._decode_crop(msg, BBox(-21.75, -43.5, -22.25, -43.0))
    assert name == "2t" and q > 0
    np.testing.assert_allclose(lat, [-21.75, -22.0, -22.25])
    np.testing.assert_allclose(lon, [-43.5, -43.25, -43.0])
    full = np.arange(40.0).reshape(5, 8)
    np.testing.assert_allclose(vals, full[1:4, 2:5], atol=1e-3)
