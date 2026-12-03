"""End-to-end operational cycle on a synthetic estuary (Gate 6: a second case with zero core
changes). ERA5 files are synthetic NetCDF; GFS access is replaced by synthetic fields."""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import rasterio
import xarray as xr
import yaml
from rasterio.transform import from_origin

from rainfall_runoff import operational as ops
from rainfall_runoff.config import load_config
from rainfall_runoff.export.discharge import read_product
from rainfall_runoff.forcing.meteo import GriddedHours
from rainfall_runoff.parameters import Donor, regional_ensemble, write_table
from rainfall_runoff.providers import gfs

LAT = np.array([-10.0, -10.25, -10.5])
LON = np.array([-50.0, -49.75, -49.5])


def _fields(n: int, rain: float) -> dict[str, np.ndarray]:
    sh = (n, LAT.size, LON.size)
    return {
        "tp": np.full(sh, rain),
        "t2m": np.full(sh, 298.0),
        "d2m": np.full(sh, 292.0),
        "u10": np.full(sh, 2.0),
        "v10": np.zeros(sh),
        "ssrd": np.full(sh, 1.0e6),
        "strd": np.full(sh, 1.4e6),
        "sp": np.full(sh, 1.0e5),
    }


def _case(tmp: Path) -> Path:
    # two catchments on a 1 km grid in UTM 22S near (-10.25, -49.75)
    lab = np.zeros((20, 20), np.int16)
    lab[:, :10], lab[:, 10:] = 1, 2
    x0, y0 = 627_000.0, 8_876_000.0  # 20 km box around (-10.25, -49.75)
    with rasterio.open(
        tmp / "cat.tif",
        "w",
        driver="GTiff",
        height=20,
        width=20,
        count=1,
        dtype="int16",
        crs="EPSG:32722",
        transform=from_origin(x0, y0, 1000.0, 1000.0),
    ) as dst:
        dst.write(lab, 1)
    (tmp / "outlets.csv").write_text(
        "outlet_id,model_name\nnorth_river,N_River\nsouth_river,S_River\n"
    )
    (tmp / "catchments.csv").write_text(
        "outlet_id,label,area_km2,tc_kirpich_h,imp_lo,imp_hi\n"
        "north_river,1,200.0,4.0,0.1,0.2\nsouth_river,2,200.0,8.0,0.0,0.0\n"
    )
    ev = np.column_stack(
        [
            np.linspace(200, 400, 10),
            np.zeros(10),
            np.linspace(50, 90, 10),
            np.linspace(5, 10, 10),
            np.linspace(0.70, 0.74, 10),
        ]
    )
    write_table(regional_ensemble([Donor("d", ev, 6.0)], 6, seed=3), tmp / "params.csv")
    era5_dir = tmp / "era5"
    era5_dir.mkdir()
    t = np.arange(
        np.datetime64("2030-01-01T00"), np.datetime64("2030-01-11T00"), np.timedelta64(1, "h")
    )
    f = _fields(t.size, 0.0005)  # m per hour
    xr.Dataset(
        {k: (("valid_time", "latitude", "longitude"), v) for k, v in f.items()},
        coords={"valid_time": t.astype("datetime64[ns]"), "latitude": LAT, "longitude": LON},
    ).to_netcdf(era5_dir / "era5ts_x_20300101_20300110_box.nc")
    cfg = {
        "case_id": "synthetic",
        "region": {"outlet_inventory": "outlets.csv", "projected_crs": "EPSG:32722"},
        "terrain": {"max_native_pixel_size_m": 30},
        "forcing": {},
        "model": {},
        "references": {"library_path": "."},
        "paths": {"raw": ".", "processed": ".", "runs": "."},
        "operational": {
            "catchments_raster": "cat.tif",
            "catchments_table": "catchments.csv",
            "parameter_table": "params.csv",
            "era5_dirs": ["era5"],
            "era5_update_dir": "era5",
            "gfs_dir": "gfs",
            "state_dir": "state",
            "output_dir": "out",
            "log_dir": "logs",
            "bbox_nwse": [-10.0, -50.0, -10.5, -49.5],
            "spinup_start_utc": "2030-01-01T00:00:00Z",
            "forecast_hours": 24,
            "hindcast_days_in_product": 2,
        },
    }
    (tmp / "case.yaml").write_text(yaml.safe_dump(cfg))
    return tmp / "case.yaml"


def _fake_gfs(monkeypatch: pytest.MonkeyPatch, missing: set[str]) -> None:
    def complete(case: object, cycle: datetime, leads: range, provider: str = "gfs") -> bool:
        return gfs.cycle_tag(cycle) not in missing

    def read_cycle(root: Path, cycle: datetime, leads: range) -> GriddedHours:
        base = np.datetime64(cycle.replace(tzinfo=None), "s")
        ends = base + np.array(list(leads), dtype="timedelta64[h]").astype("timedelta64[s]")
        f = _fields(ends.size, 2.0)  # mm per hour
        return GriddedHours(
            ends,
            LAT,
            LON,
            f["tp"],
            f["ssrd"],
            f["strd"],
            f["t2m"],
            f["d2m"],
            f["u10"],
            f["v10"],
            f["sp"],
            source=f"gfs:{gfs.cycle_tag(cycle)}",
        )

    monkeypatch.setattr(ops, "_complete", complete)
    monkeypatch.setattr(gfs, "read_cycle", read_cycle)


def test_cycle_end_to_end_and_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = load_config(_case(tmp_path))
    _fake_gfs(monkeypatch, missing={"2030011200"})  # bridge needs a fallback
    now = datetime(2030, 1, 12, 10, 0, tzinfo=UTC)
    code = ops.ops_cycle(cfg, now=now, fetch_era5=False)
    status = yaml.safe_load((tmp_path / "out" / "status.json").read_text())
    assert code == 3 and status["status"] == "degraded", status  # fallback bridge used
    rows, meta = read_product(tmp_path / "out" / "cycles" / "2030011206")
    kinds = [r["forcing_kind"] for r in rows if r["outlet_id"] == "north_river"]
    assert kinds[:48] == ["era5"] * 48 and set(kinds[48:-24]) == {"gfs_bridge"}
    assert kinds[-24:] == ["gfs_forecast"] * 24
    ends = [r["interval_end_utc"] for r in rows if r["outlet_id"] == "north_river"]
    assert ends[47] == "2030-01-10T23:00:00Z" and ends[-1] == "2030-01-13T06:00:00Z"
    assert len(set(ends)) == len(ends)  # contiguous, no duplicated hours
    assert any("fallback_bridge" in r["quality_flag"] for r in rows)
    assert all("unvalidated" in r["quality_flag"] for r in rows)
    with open(tmp_path / "out" / "cycles" / "2030011206" / "outlets.csv", newline="") as fh:
        assert [r["model_name"] for r in csv.DictReader(fh)] == ["N_River", "S_River"]
    q = np.array([float(r["q_mean_m3s"]) for r in rows]).reshape(2, -1)
    assert np.all(q >= 0) and q[:, -1].min() > q[:, 47].min()  # 2 mm/h forecast rain raises flow
    states = sorted((tmp_path / "state").glob("era5_*.npz"))
    assert states[-1].name == "era5_20300110T23.npz"  # only ERA5 states stored

    # a later cycle with new ERA5 continues from the stored state (no new spin-up)
    t = np.arange(
        np.datetime64("2030-01-11T00"), np.datetime64("2030-01-12T00"), np.timedelta64(1, "h")
    )
    f = _fields(t.size, 0.0005)
    xr.Dataset(
        {k: (("valid_time", "latitude", "longitude"), v) for k, v in f.items()},
        coords={"valid_time": t.astype("datetime64[ns]"), "latitude": LAT, "longitude": LON},
    ).to_netcdf(tmp_path / "era5" / "era5ts_x_20300111_20300111_box.nc")
    _fake_gfs(monkeypatch, missing=set())  # the 00 UTC cycle is now published
    code2 = ops.ops_cycle(cfg, now=datetime(2030, 1, 12, 16, tzinfo=UTC), fetch_era5=False)
    assert code2 == 0
    assert sorted((tmp_path / "state").glob("era5_*.npz"))[-1].name == "era5_20300111T23.npz"
    st = ops.load_hindcast(
        ops.load_case(cfg), np.datetime64("2030-01-01T00", "s"), np.datetime64("2030-01-11T23", "s")
    )
    assert st is not None and st.interval_end.size == 11 * 24 - 1


def test_cycle_fails_cleanly_without_gfs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = load_config(_case(tmp_path))
    monkeypatch.setattr(ops, "_complete", lambda case, cycle, leads, provider="gfs": False)
    code = ops.ops_cycle(cfg, now=datetime(2030, 1, 12, 10, tzinfo=UTC), fetch_era5=False)
    status = yaml.safe_load((tmp_path / "out" / "status.json").read_text())
    assert code == 2 and status["status"] == "failed" and "GFS" in status["error"]
    assert sorted((tmp_path / "state").glob("era5_*.npz"))  # the hindcast part still advanced


def test_second_concurrent_cycle_does_nothing(tmp_path: Path) -> None:
    import fcntl

    cfg = load_config(_case(tmp_path))
    (tmp_path / "state").mkdir()
    with open(tmp_path / "state" / ".lock", "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        assert ops.ops_cycle(cfg, now=datetime(2030, 1, 12, 10, tzinfo=UTC), fetch_era5=False) == 4
    assert not list((tmp_path / "state").glob("era5_*"))
