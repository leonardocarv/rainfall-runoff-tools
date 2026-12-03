"""Operational chain (D018): restart states, GFS reading rules, catchment forcing, regional
parameters, the standard discharge product and the bridge plan. Synthetic data only."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from rainfall_runoff.export.discharge import COLUMNS, DischargeStats, read_product, write_product
from rainfall_runoff.forcing.meteo import GriddedHours, catchment_forcing
from rainfall_runoff.models.gr4h import GR4HState, mass_balance_residual, run_gr4h
from rainfall_runoff.models.impervious import run_gr4h_impervious
from rainfall_runoff.parameters import Donor, read_table, regional_ensemble, write_table
from rainfall_runoff.providers import gfs

RNG = np.random.default_rng(7)
P = np.where(RNG.random((400, 3)) < 0.2, RNG.gamma(0.8, 4.0, (400, 3)), 0.0)
E = np.tile(0.15 + 0.1 * np.sin(np.arange(400) / 24 * 2 * np.pi)[:, None], (1, 3)).clip(0)
PAR = dict(
    x1=[300.0, 900.0, 50.0], x2=[0.5, -0.3, 0.0], x3=[80.0, 200.0, 40.0], x4=[3.2, 20.0, 0.7]
)


# ---------------------------------------------------------------- restart states


def test_gr4h_restart_equals_continuous_run() -> None:
    full = run_gr4h(P, E, **PAR)
    a = run_gr4h(P[:157], E[:157], **PAR)
    b = run_gr4h(P[157:], E[157:], **PAR, state=a.state_end)
    np.testing.assert_allclose(np.vstack([a.q, b.q]), full.q, rtol=0, atol=1e-12)
    np.testing.assert_allclose(b.s_end, full.s_end, atol=1e-12)
    assert np.abs(mass_balance_residual(P[157:], b)).max() < 1e-9


def test_impervious_restart_equals_continuous_run(tmp_path: Path) -> None:
    f = [0.4, 0.05, 0.0]
    full = run_gr4h_impervious(P, E, **PAR, f_imp=f)
    a = run_gr4h_impervious(P[:5], E[:5], **PAR, f_imp=f)  # shorter than the UH queue
    assert a.state_end is not None
    a.state_end.save(tmp_path / "s.npz")
    st = GR4HState.load(tmp_path / "s.npz")
    b = run_gr4h_impervious(P[5:], E[5:], **PAR, f_imp=f, state=st)
    np.testing.assert_allclose(np.vstack([a.q, b.q]), full.q, atol=1e-12)
    assert np.abs(mass_balance_residual(P[5:], b)).max() < 1e-9


def test_restart_state_must_match_parameters() -> None:
    a = run_gr4h(P[:10], E[:10], **PAR)
    with pytest.raises(ValueError, match="restart state"):
        run_gr4h(
            P[10:],
            E[10:],
            x1=PAR["x1"],
            x2=PAR["x2"],
            x3=PAR["x3"],
            x4=[3.2, 30, 0.7],
            state=a.state_end,
        )


# ---------------------------------------------------------------- GFS


def test_filter_url_subset_and_longitudes() -> None:
    url = gfs.filter_url(datetime(2026, 12, 1, 6, tzinfo=UTC), 7, gfs.BBox(-22, -44, -23.25, -42.5))
    assert "file=gfs.t06z.pgrb2.0p25.f007" in url
    assert "dir=%2Fgfs.20261201%2F06%2Fatmos" in url
    assert "leftlon=316" in url and "rightlon=317.5" in url
    assert "var_APCP=on" in url and "lev_2_m_above_ground=on" in url


def test_fetch_cycle_html_is_missing_and_existing_kept(tmp_path: Path) -> None:
    c = datetime(2026, 12, 1, 0, tzinfo=UTC)
    calls: list[str] = []

    def opener(url: str, timeout: float) -> bytes:
        calls.append(url)
        return b"GRIB....7777" if "f000" in url else b"<html>data file is not present</html>"

    box = gfs.BBox(-22, -44, -23.25, -42.5)
    rep = gfs.fetch_cycle(tmp_path, c, [0, 1], box, opener=opener, sleep=lambda s: None)
    assert rep.fetched == [0] and rep.missing == [1] and not rep.complete
    assert not gfs.lead_file(tmp_path, c, 1).exists()
    rep2 = gfs.fetch_cycle(tmp_path, c, [0], box, opener=opener, sleep=lambda s: None)
    assert rep2.existing == [0] and len(calls) == 2
    assert (tmp_path / "manifest.jsonl").read_text().count("gfs_2026120100_f000") == 1


def _messages(lead: int, missing: set[int]) -> list[dict[str, Any]]:
    """Synthetic messages like the real files: 1 mm/h rain, 100 W m-2 SW, t2m = lead."""
    lat, lon = np.array([-23.0, -22.75]), np.array([316.0, 316.25])
    one = np.ones((2, 2))
    out = []
    for name in ("t2m", "d2m", "u10", "v10", "sp"):
        out.append(
            {
                "field": name,
                "start": lead,
                "end": lead,
                "step_type": "instant",
                "values": one * lead,
                "lat": lat,
                "lon": lon,
            }
        )
    if lead >= 1:
        b0 = (lead - 1) // 6 * 6
        out.append(
            {
                "field": "tp",
                "start": 0,
                "end": lead,
                "step_type": "accum",
                "values": one * lead,
                "lat": lat,
                "lon": lon,
            }
        )
        if lead > 6:  # 6-h bucket duplicate, must be ignored
            out.append(
                {
                    "field": "tp",
                    "start": b0,
                    "end": lead,
                    "step_type": "accum",
                    "values": one * (lead - b0),
                    "lat": lat,
                    "lon": lon,
                }
            )
        for name in ("ssrd", "strd"):
            out.append(
                {
                    "field": name,
                    "start": b0,
                    "end": lead,
                    "step_type": "avg",
                    "values": one * 100.0,
                    "lat": lat,
                    "lon": lon,
                }
            )
    return out


def test_read_cycle_rules(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    c = datetime(2026, 12, 1, 0, tzinfo=UTC)
    missing = {9}
    for lead in range(0, 13):
        if lead not in missing:
            f = gfs.lead_file(tmp_path, c, lead)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"x")
    monkeypatch.setattr(gfs, "_read_messages", lambda f: _messages(int(f.name[-15:-12]), missing))
    g = gfs.read_cycle(tmp_path, c, range(1, 13))
    tp = g.tp_mm[:, 0, 0]
    assert np.allclose(tp[[0, 5, 6, 7, 10, 11]], 1.0)  # leads 1, 6, 7, 8, 11, 12
    assert np.isnan(tp[8]) and np.isnan(tp[9])  # lead 9 missing: 9 and 10 unknown, never 0
    assert np.allclose(g.ssrd_j[[0, 6, 7], 0, 0], 100.0 * 3600)  # average -> energy per hour
    assert np.isclose(g.t2m_k[2, 0, 0], 2.5)  # mean of the instantaneous ends (leads 2 and 3)
    assert g.lat[0] > g.lat[1] and g.lon[0] == -44.0  # descending latitude, +-180 longitude


def test_latest_cycles_respects_delay() -> None:
    now = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
    cy = gfs.latest_cycles(now, back_hours=24, delay_hours=3.5)
    assert cy[0] == datetime(2026, 12, 2, 0, tzinfo=UTC)
    assert all(a > b for a, b in zip(cy, cy[1:], strict=False))


# ---------------------------------------------------------------- catchment forcing


def _grid(tp: np.ndarray) -> GriddedHours:
    t = np.arange(
        np.datetime64("2026-01-01T01"), np.datetime64("2026-01-01T03"), np.timedelta64(1, "h")
    )
    sh = tp.shape
    return GriddedHours(
        interval_end=t.astype("datetime64[s]"),
        lat=np.array([-22.0, -22.25]),
        lon=np.array([-44.0, -43.75]),
        tp_mm=tp,
        ssrd_j=np.zeros(sh),
        strd_j=np.full(sh, 1.4e6),
        t2m_k=np.full(sh, 295.0),
        d2m_k=np.full(sh, 290.0),
        u10=np.ones(sh),
        v10=np.zeros(sh),
        sp_pa=np.full(sh, 1e5),
    )


def test_catchment_forcing_missing_only_where_used() -> None:
    tp = np.ones((2, 2, 2))
    tp[0, 1, 1] = np.nan  # cell used only by catchment 1
    tp[1, 0, 0] = -1e-4  # rounding-level negative
    w = np.zeros((2, 2, 2))
    w[0, 0, 0] = w[0, 0, 1] = 0.5
    w[1, 1, 1] = 1.0
    cf = catchment_forcing(_grid(tp), w)
    assert np.isfinite(cf.precip_mm[0, 0]) and np.isnan(cf.precip_mm[0, 1])
    assert cf.precip_rounded_to_zero == 1 and np.isclose(cf.precip_mm[1, 0], 0.5)


# ---------------------------------------------------------------- regional parameters


def test_regional_ensemble_behavioural_and_x4_scaling(tmp_path: Path) -> None:
    ev = np.array(
        [[100, 0.5, 50, 10, 0.80], [200, 0.1, 60, 20, 0.77], [300, 0, 70, 30, 0.50]] * 2, float
    )
    t = regional_ensemble([Donor("a", ev, 5.0)], n_per_donor=2, seed=1)
    assert set(t.x1) == {100.0, 200.0}  # KGE 0.50 is not behavioural; duplicates dropped
    write_table(t, tmp_path / "p.csv")
    t2 = read_table(tmp_path / "p.csv")
    o = t2.for_outlets([2.5, 100.0], [0.1, 0.0], [0.3, 0.0])
    i = int(np.argmax(t2.x4_donor))
    assert np.isclose(o["x4"][0, i], 20 * 2.5 / 5.0) and o["x4"][1, i] == 48.0  # clipped
    assert np.all((o["f_imp"][0] >= 0.1) & (o["f_imp"][0] <= 0.3)) and np.all(o["f_imp"][1] == 0)
    with pytest.raises(ValueError):
        regional_ensemble([Donor("a", ev, 5.0)], n_per_donor=3, seed=1)


# ---------------------------------------------------------------- export


def _stats(kind: str = "gfs_forecast") -> DischargeStats:
    t = np.arange(
        np.datetime64("2026-12-01T01"), np.datetime64("2026-12-01T04"), np.timedelta64(1, "h")
    )
    t = t.astype("datetime64[s]")
    q = np.stack([np.full((3, 4), 1.0), np.arange(12.0).reshape(3, 4)], axis=1)  # (T, K, M)
    ref = None if kind == "era5" else np.datetime64("2026-12-01T00", "s")
    return DischargeStats.from_members(t, q, [kind] * 3, [ref] * 3)


def test_product_roundtrip(tmp_path: Path) -> None:
    rows_out = [{"outlet_id": "a", "x": "1"}, {"outlet_id": "b", "x": "2"}]
    write_product(tmp_path, _stats(), ["a", "b"], rows_out, {"case_id": "t"}, validated={"a"})
    rows, meta = read_product(tmp_path)
    assert tuple(rows[0]) == COLUMNS and len(rows) == 6
    assert rows[0]["interval_start_utc"] == "2026-12-01T00:00:00Z"
    assert (
        rows[0]["lead_time_h"] == "1"
        and rows[0]["forecast_reference_time_utc"] == "2026-12-01T00:00:00Z"
    )
    assert rows[0]["quality_flag"] == "" and rows[3]["quality_flag"] == "unvalidated"
    assert float(rows[3]["q_mean_m3s"]) == pytest.approx(1.5)
    assert meta["schema"] == "rrt-discharge-csv/1" and meta["case_id"] == "t"
    assert not list(tmp_path.glob("*.part"))


def test_product_rejects_bad_labels_and_values() -> None:
    s = _stats("era5")
    assert s.reference_time[0] is None
    with pytest.raises(ValueError, match="reference time"):
        DischargeStats.from_members(
            s.interval_end, np.ones((3, 1, 2)), ["gfs_bridge"] * 3, [None] * 3
        )
    with pytest.raises(ValueError, match=">= 0"):
        DischargeStats.from_members(s.interval_end, -np.ones((3, 1, 2)), ["era5"] * 3, [None] * 3)


# ---------------------------------------------------------------- bridge plan


def test_bridge_plan_and_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    from rainfall_runoff import operational as ops

    class Op:
        bridge_max_days = 9
        forecast_provider = "gfs"

    class C:
        op = Op()

    published = {"2026112812", "2026112818", "2026112906"}  # 2026112900 missing

    def complete(case: Any, cycle: datetime, leads: range, provider: str = "gfs") -> bool:
        return provider == "gfs" and gfs.cycle_tag(cycle) in published

    monkeypatch.setattr(ops, "_complete", complete)
    t_era5 = np.datetime64("2026-11-28T15", "s")
    segs = ops.plan_bridge(C(), t_era5, datetime(2026, 11, 29, 12, tzinfo=UTC))  # type: ignore[arg-type]
    got = [(gfs.cycle_tag(s.cycle), s.leads.start, s.leads.stop - 1, s.flag) for s in segs]
    assert got == [
        ("2026112812", 4, 6, ""),  # intervals ending 16..18 UTC
        ("2026112818", 1, 6, ""),
        ("2026112818", 7, 12, "fallback_bridge"),  # 00 UTC cycle missing
        ("2026112906", 1, 6, ""),
    ]
    with pytest.raises(ops.OpsError, match="longer than"):
        ops.plan_bridge(
            C(), np.datetime64("2026-11-10T00", "s"), datetime(2026, 11, 29, 12, tzinfo=UTC)
        )  # type: ignore[arg-type]


def test_era5_duplicate_hours_prefer_complete_records(tmp_path: Path) -> None:
    import xarray as xr

    from rainfall_runoff.providers import era5

    t = np.array(["2026-11-27T00", "2026-11-27T01"], dtype="datetime64[ns]")
    lat, lon = np.array([-22.0, -22.25]), np.array([-44.0, -43.75])
    for name, val in (
        ("era5ts_x_20261121_20261127_b.nc", np.nan),
        ("era5ts_x_20261127_20261128_b.nc", 2.0),
    ):
        xr.Dataset(
            {"tp": (("valid_time", "latitude", "longitude"), np.full((2, 2, 2), val))},
            coords={"valid_time": t, "latitude": lat, "longitude": lon},
        ).to_netcdf(tmp_path / name)
    v = era5._read_var(
        [tmp_path], "tp", np.datetime64("2026-11-26", "s"), np.datetime64("2026-11-28", "s")
    )
    assert np.all(v.values == 2.0)


def test_read_cycle_dusk_packing_rounding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Review B1: 6-h averages packed at 1 W m-2 give small negative hourly energies at dusk."""
    c = datetime(2026, 12, 2, 12, tzinfo=UTC)
    true_hourly = [300.0, 120.0, 20.0, 0.0, 0.0, 0.0]  # W m-2, sunset in the bucket
    lat, lon = np.array([-23.0, -22.75]), np.array([316.0, 316.25])

    def msgs(lead: int) -> list[dict[str, Any]]:
        one = np.ones((2, 2))
        out = [
            {
                "field": n,
                "start": lead,
                "end": lead,
                "step_type": "instant",
                "values": one,
                "lat": lat,
                "lon": lon,
                "quantum": 0.01,
            }
            for n in ("t2m", "d2m", "u10", "v10", "sp")
        ]
        if lead >= 1:
            avg = np.round(np.mean(true_hourly[:lead]))  # packing to 1 W m-2
            for n in ("ssrd", "strd"):
                out.append(
                    {
                        "field": n,
                        "start": 0,
                        "end": lead,
                        "step_type": "avg",
                        "values": one * avg,
                        "lat": lat,
                        "lon": lon,
                        "quantum": 1.0,
                    }
                )
            out.append(
                {
                    "field": "tp",
                    "start": 0,
                    "end": lead,
                    "step_type": "accum",
                    "values": one * 0.0625 * lead,
                    "lat": lat,
                    "lon": lon,
                    "quantum": 0.0625,
                }
            )
        return out

    for lead in range(0, 7):
        f = gfs.lead_file(tmp_path, c, lead)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    monkeypatch.setattr(gfs, "_read_messages", lambda f: msgs(int(f.name[-15:-12])))
    g = gfs.read_cycle(tmp_path, c, range(1, 7))
    sw = g.ssrd_j[:, 0, 0] / 3600.0
    assert np.all(sw >= 0) and g.notes["ssrd_rounded_to_zero"] > 0
    # zeroing a rounding negative adds at most one packing quantum (1 W m-2 x 6 h) per value
    excess = sw.sum() - np.round(np.mean(true_hourly)) * 6
    assert 0 <= excess <= 6.0 * g.notes["ssrd_rounded_to_zero"] / 4  # 4 grid cells


def test_fetch_stops_at_first_missing_lead(tmp_path: Path) -> None:
    calls: list[str] = []

    def opener(url: str, timeout: float) -> bytes:
        calls.append(url)
        return b"GRIB" if "f000" in url else b"<html>"

    rep = gfs.fetch_cycle(
        tmp_path,
        datetime(2026, 12, 1, tzinfo=UTC),
        range(0, 121),
        gfs.BBox(-22, -44, -23.25, -42.5),
        opener=opener,
        sleep=lambda s: None,
    )
    assert len(calls) == 2 and rep.missing == list(range(1, 121))


def test_bridge_prefers_ifs_then_gfs(monkeypatch: pytest.MonkeyPatch) -> None:
    from rainfall_runoff import operational as ops

    class Op:
        bridge_max_days = 9
        forecast_provider = "ifs"

    class C:
        op = Op()

    ifs_pub = {"2026112818"}  # 12 and 06 UTC missing on IFS; 00 UTC only as fallback
    gfs_pub = {"2026112812", "2026112818", "2026112900", "2026112906"}

    def complete(case: Any, cycle: datetime, leads: range, provider: str = "gfs") -> bool:
        return gfs.cycle_tag(cycle) in (ifs_pub if provider == "ifs" else gfs_pub)

    monkeypatch.setattr(ops, "_complete", complete)
    segs = ops.plan_bridge(
        C(),  # type: ignore[arg-type]
        np.datetime64("2026-11-28T15", "s"),
        datetime(2026, 11, 29, 12, tzinfo=UTC),
    )
    got = [(gfs.cycle_tag(s.cycle), s.kind, s.flag) for s in segs]
    assert got == [
        ("2026112812", "gfs_bridge", "gfs_fallback"),
        ("2026112818", "ifs_bridge", ""),
        ("2026112818", "ifs_bridge", "fallback_bridge"),  # IFS 00 UTC missing: steps 6-12
        ("2026112906", "gfs_bridge", "gfs_fallback"),
    ]
