"""ERA5 hourly single levels as hindcast forcing (D003; access D014, D018).

Reads the two ERA5 deliveries already used by the pilot (identical values, verified
for January 2023, D014):

* CDS time-series product ``reanalysis-era5-single-levels-timeseries`` (NetCDF,
  files ``era5ts_<vars>_<YYYYMMDD>_<YYYYMMDD>_<box>.nc``);
* standard product ``reanalysis-era5-single-levels`` (GRIB, ``era5_<vars>_<period>_<box>.grib``).

Accumulated fields (tp, ssrd, strd) are 1-h windows ending at the valid time and go
through :func:`~rainfall_runoff.forcing.accumulation.deaccumulate`; instantaneous
fields are averaged over the two interval ends. A missing hour raises: ERA5 gaps are
never filled. Recent days are ERA5T (preliminary) and may be revised by ECMWF.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt

from rainfall_runoff.forcing.accumulation import AccumulationFlag, deaccumulate
from rainfall_runoff.forcing.meteo import GriddedHours
from rainfall_runoff.providers.base import AccumulationKind, ProductDescription

ACCUM = ("tp", "ssrd", "strd")
INST = ("t2m", "d2m", "u10", "v10", "sp")
# Negative 1-h totals within these magnitudes are encoding noise (e.g. SSRD -1.9 J m-2 at
# night on 2016-10-10 00 UTC): set to 0 and counted. Precipitation keeps tolerance 0 here.
NEG_TOLERANCE = {"tp": 0.0, "ssrd": 10.0, "strd": 10.0}
GRIB_SHORT = {"t2m": "2t", "d2m": "2d", "u10": "10u", "v10": "10v"}
CDS_NAMES = (
    "total_precipitation",
    "2m_temperature",
    "2m_dewpoint_temperature",
    "10m_u_component_of_wind",
    "10m_v_component_of_wind",
    "surface_solar_radiation_downwards",
    "surface_thermal_radiation_downwards",
    "surface_pressure",
)
_TS_NAME = re.compile(r"_(\d{8})_(\d{8})_")


class ERA5Error(RuntimeError):
    pass


def describe() -> ProductDescription:
    return ProductDescription(
        provider="ECMWF/Copernicus CDS",
        product="ERA5 hourly single levels (time-series and standard products)",
        version="ERA5 / ERA5T as delivered",
        license="CC-BY-4.0 (Copernicus licence)",
        native_grid="0.25° regular lat/lon",
        precipitation_variable="tp",
        precipitation_units="m",
        accumulation=AccumulationKind.PER_RECORD,
        is_forecast=False,
        documentation_url="https://confluence.ecmwf.int/display/CKB/ERA5%3A+data+documentation",
    )


@dataclass(frozen=True)
class _Var:
    time: npt.NDArray[np.datetime64]
    values: npt.NDArray[np.float64]
    lat: npt.NDArray[np.float64]
    lon: npt.NDArray[np.float64]


_GRIB_PERIOD = re.compile(r"_(\d{4})(\d{2})?_m")


def _overlaps(f: Path, t0: np.datetime64, t1: np.datetime64) -> bool:
    m = _TS_NAME.search(f.name)
    if not m:
        g = _GRIB_PERIOD.search(f.name)  # standard-product files: _YYYY_ or _YYYYMM_
        if not g:
            return True
        text = str(g.group(1)) + (f"-{g.group(2)}" if g.group(2) else "")
        a = np.datetime64(text, "M" if g.group(2) else "Y")
        lo = a.astype("datetime64[s]")
        hi = (a + 1).astype("datetime64[s]") + np.timedelta64(1, "h")
        return bool(lo <= t1 and hi >= t0)
    a = np.datetime64(f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:]}")
    b = np.datetime64(f"{m.group(2)[:4]}-{m.group(2)[4:6]}-{m.group(2)[6:]}") + np.timedelta64(
        1, "D"
    )
    return bool(a <= t1 and b >= t0)


def _read_var(dirs: list[Path], short: str, t0: np.datetime64, t1: np.datetime64) -> _Var:
    import xarray as xr

    times, vals = [], []
    lat = lon = None

    def check(la: np.ndarray, lo: np.ndarray, name: str) -> None:
        if lat is not None and not (np.allclose(lat, la) and np.allclose(lon, lo)):
            raise ERA5Error(f"{name}: grid differs from other ERA5 files")

    for d in dirs:
        for f in sorted(d.glob("era5ts_*.nc")):
            if not _overlaps(f, t0, t1):
                continue
            with xr.open_dataset(f) as ds:
                da = ds[short].sortby("latitude", ascending=False)
                check(da["latitude"].values, da["longitude"].values, f.name)
                lat, lon = da["latitude"].values, da["longitude"].values
                times.append(ds["valid_time"].values)
                vals.append(da.values)
        for f in sorted(d.glob("era5_*.grib")):
            if not _overlaps(f, t0, t1):
                continue
            with xr.open_dataset(
                f,
                engine="cfgrib",
                backend_kwargs={
                    "indexpath": "",
                    "filter_by_keys": {"shortName": GRIB_SHORT.get(short, short)},
                },
            ) as ds:
                names = list(ds.data_vars)
                if len(names) != 1:
                    raise ERA5Error(f"{f.name}: expected one variable for {short}, got {names}")
                check(ds["latitude"].values, ds["longitude"].values, f.name)
                vt = ds["valid_time"].values
                arr = ds[names[0]].values
                if arr.ndim == 4:  # (time, step, lat, lon) for accumulated fields
                    vt = vt.reshape(-1)
                    arr = arr.reshape(-1, arr.shape[-2], arr.shape[-1])
                keep = ~np.isnat(vt) & ~np.all(np.isnan(arr), axis=(1, 2))
                times.append(vt[keep])
                vals.append(arr[keep])
                lat, lon = ds["latitude"].values, ds["longitude"].values
    if not times or lat is None or lon is None:
        raise ERA5Error(f"no ERA5 files for {short} in {[str(d) for d in dirs]}")
    t = np.concatenate(times).astype("datetime64[s]")
    v = np.concatenate(vals).astype(np.float64)
    # duplicated valid times (overlapping deliveries): keep a complete record when there is
    # one, so a not-yet-published ERA5T day (NaN) never shadows the same hour delivered later
    incomplete = ~np.all(np.isfinite(v), axis=(1, 2))
    order = np.lexsort((incomplete, t))
    t, v = t[order], v[order]
    uniq, idx = np.unique(t, return_index=True)
    return _Var(uniq, v[idx], np.asarray(lat, float), np.asarray(lon, float))


def available_end(dirs: list[Path], t_from: np.datetime64) -> np.datetime64 | None:
    """Last hour H such that every record of all eight variables from ``t_from`` to H exists
    (consecutive, finite over the grid). None if the hour after ``t_from`` is missing."""
    ends = []
    for name in ACCUM + INST:
        v = _read_var(dirs, name, t_from, np.datetime64("2100-01-01"))
        sel = v.time > t_from
        ok = np.all(np.isfinite(v.values[sel]), axis=(1, 2))
        expect = t_from + np.timedelta64(1, "h")
        last = None
        for ti, oki in zip(v.time[sel], ok, strict=True):
            if ti != expect or not oki:
                break
            last = ti
            expect = ti + np.timedelta64(1, "h")
        if last is None:
            return None
        ends.append(last)
    out: np.datetime64 = min(ends)
    return out


def read_hours(dirs: list[Path], t0: np.datetime64, t1: np.datetime64) -> GriddedHours:
    """Intervals ending t0+1h ... t1 (inclusive), naive UTC hours."""
    t0 = np.datetime64(t0, "s")
    t1 = np.datetime64(t1, "s")
    ends = np.arange(
        t0 + np.timedelta64(1, "h"), t1 + np.timedelta64(1, "h"), np.timedelta64(1, "h")
    )
    if ends.size == 0:
        raise ERA5Error("empty period")
    out: dict[str, np.ndarray] = {}
    notes: dict[str, int] = {}
    lat = lon = None
    for name in ACCUM:
        v = _read_var(dirs, name, t0, t1)
        sel = np.isin(v.time, ends)
        if sel.sum() != ends.size:
            missing = np.setdiff1d(ends, v.time)
            raise ERA5Error(f"{name}: {missing.size} interval(s) missing, e.g. {missing[:3]}")
        res = deaccumulate(
            v.time[sel] - np.timedelta64(1, "h"),
            v.time[sel],
            v.values[sel],
            negative_tolerance=NEG_TOLERANCE[name],
        )
        hard = (res.flag != 0) & (res.flag != int(AccumulationFlag.ROUNDED))
        if np.any(hard):
            raise ERA5Error(f"{name}: de-accumulation flags present ({int(hard.sum())})")
        notes[f"{name}_rounded_to_zero"] = int((res.flag != 0).sum())
        out[name] = res.depth
        lat, lon = v.lat, v.lon
    for name in INST:
        v = _read_var(dirs, name, t0, t1)
        need = np.concatenate([[ends[0] - np.timedelta64(1, "h")], ends])
        pos = np.searchsorted(v.time, need)
        if np.any(pos >= v.time.size) or np.any(v.time[np.minimum(pos, v.time.size - 1)] != need):
            raise ERA5Error(f"{name}: instantaneous values missing")
        a = v.values[pos]
        out[name] = 0.5 * (a[:-1] + a[1:])
    assert lat is not None and lon is not None
    lon = np.where(lon >= 180.0, lon - 360.0, lon)
    return GriddedHours(
        interval_end=ends,
        lat=lat,
        lon=lon,
        tp_mm=out["tp"] * 1000.0,
        ssrd_j=out["ssrd"],
        strd_j=out["strd"],
        t2m_k=out["t2m"],
        d2m_k=out["d2m"],
        u10=out["u10"],
        v10=out["v10"],
        sp_pa=out["sp"],
        source="era5",
        notes=notes,
    )


def fetch_timeseries(
    out_dir: Path, start: str, end: str, bbox_nwse: tuple[float, float, float, float]
) -> Path | None:
    """Fetch the 8 forcing variables for days START..END (YYYY-MM-DD, inclusive) from the
    CDS time-series product into ``out_dir`` (atomic, recorded in manifest.jsonl).

    Returns the new file, or None if it already exists. Credentials are read by cdsapi
    from the user's own configuration and are never read or logged here."""
    import hashlib
    import zipfile

    import cdsapi

    from rainfall_runoff.provenance import AssetRecord, append_manifest

    dataset = "reanalysis-era5-single-levels-timeseries"
    north, west, south, east = bbox_nwse
    request = {
        "variable": list(CDS_NAMES),
        "date": f"{start}/{end}",
        "area": [north, west, south, east],
        "data_format": "netcdf",
    }
    tag = "tp-t2m-d2m-u10-v10-ssrd-strd-sp"
    box = f"{north}_{west}_{south}_{east}".replace("-", "m")
    target = out_dir / f"era5ts_{tag}_{start.replace('-', '')}_{end.replace('-', '')}_{box}.nc"
    if target.exists():
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".nc.part")
    common: dict[str, object] = dict(
        asset_id=target.stem,
        provider="ECMWF/Copernicus CDS",
        product=dataset,
        version="ERA5 time series (CDS, retrieved as delivered; recent days are ERA5T)",
        source=f"cds:{dataset} {request}",
        license="CC-BY-4.0 (Copernicus licence; acceptance on the CDS website)",
        bbox_lonlat=(west, south, east, north),
        crs="EPSG:4326 (regular 0.25° lat/lon)",
        native_resolution="0.25° (~31 km), hourly",
        time_coverage=(f"{start}T00:00:00Z", f"{end}T23:00:00Z"),
    )
    try:
        cdsapi.Client(quiet=True).retrieve(dataset, request, str(part))
        lineage = "cdsapi retrieve, NetCDF"
        if zipfile.is_zipfile(part):
            zsha = hashlib.sha256(part.read_bytes()).hexdigest()
            with zipfile.ZipFile(part) as zf:
                names = zf.namelist()
                if len(names) != 1 or not names[0].endswith(".nc"):
                    raise ERA5Error(f"unexpected zip members {names}")
                tmp = target.with_suffix(".nc.unzip")
                tmp.write_bytes(zf.read(names[0]))
            part.unlink()
            tmp.replace(target)
            lineage = f"cdsapi retrieve; zip sha256 {zsha}; member {names[0]} extracted"
        else:
            part.replace(target)
    except Exception as exc:
        part.unlink(missing_ok=True)
        append_manifest(
            out_dir / "manifest.jsonl",
            AssetRecord(**common, status="failed", error=f"{type(exc).__name__}: {exc}"[:500]),  # type: ignore[arg-type]
        )
        raise
    append_manifest(
        out_dir / "manifest.jsonl",
        AssetRecord.from_file(target, out_dir, **common, lineage=lineage),
    )
    return target
