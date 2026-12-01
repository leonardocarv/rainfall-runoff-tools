"""Fetch ERA5 hourly time series on single levels for a small area (D003, D014).

Dataset ``reanalysis-era5-single-levels-timeseries`` (Copernicus CDS, CC-BY-4.0):
the ERA5 0.25° grid stored for long time-series retrieval. Area requests return
every grid point in the box (max 2° x 2°), no spatial aggregation.

Usage (inside the project env):
    python tools/audit/era5_timeseries_fetch.py OUT START END N W S E VAR [VAR ...]

START/END are dates (YYYY-MM-DD, inclusive). Credentials are read by cdsapi
from the user's own configuration; this script never reads or prints them.
Written atomically (via .part) and recorded in OUT/manifest.jsonl; an existing
target is skipped. Accumulation conventions are verified separately against
the standard single-level product before use (D014).
"""

from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path

import cdsapi

from rainfall_runoff.provenance import AssetRecord, append_manifest

SHORT = {
    "total_precipitation": "tp",
    "2m_temperature": "t2m",
    "2m_dewpoint_temperature": "d2m",
    "10m_u_component_of_wind": "u10",
    "10m_v_component_of_wind": "v10",
    "surface_solar_radiation_downwards": "ssrd",
    "surface_thermal_radiation_downwards": "strd",
    "surface_pressure": "sp",
}
DATASET = "reanalysis-era5-single-levels-timeseries"


def main(argv: list[str]) -> int:
    out_dir = Path(argv[0])
    start, end = argv[1], argv[2]
    north, west, south, east = map(float, argv[3:7])
    variables = argv[7:]
    if not variables:
        raise SystemExit("give at least one variable")
    request = {
        "variable": variables,
        "date": f"{start}/{end}",
        "area": [north, west, south, east],
        "data_format": "netcdf",
    }
    tag = "-".join(SHORT.get(v, v) for v in variables)
    box = f"{north}_{west}_{south}_{east}".replace("-", "m")
    target = out_dir / f"era5ts_{tag}_{start.replace('-', '')}_{end.replace('-', '')}_{box}.nc"
    if target.exists():
        print("exists", target.name)
        return 0
    out_dir.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".nc.part")
    common = dict(
        asset_id=target.stem,
        provider="ECMWF/Copernicus CDS",
        product=DATASET,
        version="ERA5 time series (CDS, retrieved as delivered)",
        source=f"cds:{DATASET} {request}",
        license="CC-BY-4.0 (Copernicus licence; acceptance on the CDS website)",
        bbox_lonlat=(west, south, east, north),
        crs="EPSG:4326 (regular 0.25° lat/lon)",
        native_resolution="0.25° (~31 km), hourly",
        time_coverage=(f"{start}T00:00:00Z", f"{end}T23:00:00Z"),
    )
    try:
        cdsapi.Client(quiet=True).retrieve(DATASET, request, str(part))
        lineage = "cdsapi retrieve, NetCDF"
        if zipfile.is_zipfile(part):  # the CDS delivers a zip with one NetCDF member
            zsha = hashlib.sha256(part.read_bytes()).hexdigest()
            with zipfile.ZipFile(part) as zf:
                names = zf.namelist()
                if len(names) != 1 or not names[0].endswith(".nc"):
                    raise RuntimeError(f"unexpected zip members {names}")
                tmp = target.with_suffix(".nc.unzip")
                tmp.write_bytes(zf.read(names[0]))
            part.unlink()
            tmp.replace(target)
            lineage = f"cdsapi retrieve; zip sha256 {zsha}; member {names[0]} extracted"
        else:
            part.replace(target)
    except Exception as exc:  # record the failure, then re-raise
        part.unlink(missing_ok=True)
        message = f"{type(exc).__name__}: {exc}"[:500]
        append_manifest(
            out_dir / "manifest.jsonl", AssetRecord(**common, status="failed", error=message)
        )
        raise
    rec = AssetRecord.from_file(target, out_dir, **common, lineage=lineage)
    append_manifest(out_dir / "manifest.jsonl", rec)
    print(rec.asset_id, rec.size_bytes, rec.sha256)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
