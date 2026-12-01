"""Audit helper: fetch a small ERA5 total-precipitation sample (GRIB) and record it.

Usage (inside the project env):
    python tools/audit/era5_tp_sample.py <out_dir> <year> <month> <N> <W> <S> <E>

Credentials are read by cdsapi from the user's own configuration; this script
never reads or prints them. The asset is written atomically and appended to
<out_dir>/manifest.jsonl.
"""

from __future__ import annotations

import calendar
import sys
from pathlib import Path

import cdsapi

from rainfall_runoff.provenance import AssetRecord, append_manifest

out_dir = Path(sys.argv[1])
year, month = int(sys.argv[2]), int(sys.argv[3])
north, west, south, east = map(float, sys.argv[4:8])
days = calendar.monthrange(year, month)[1]
request = {
    "product_type": ["reanalysis"],
    "variable": ["total_precipitation"],
    "year": [f"{year}"],
    "month": [f"{month:02d}"],
    "day": [f"{d:02d}" for d in range(1, days + 1)],
    "time": [f"{h:02d}:00" for h in range(24)],
    "area": [north, west, south, east],
    "data_format": "grib",
    "download_format": "unarchived",
}
dataset = "reanalysis-era5-single-levels"
name = f"era5_tp_{year}{month:02d}_{north}_{west}_{south}_{east}.grib".replace("-", "m")
target = out_dir / name
out_dir.mkdir(parents=True, exist_ok=True)
part = target.with_suffix(".grib.part")
common = dict(
    asset_id=target.stem,
    provider="ECMWF/Copernicus CDS",
    product=dataset,
    version="ERA5 (CDS, retrieved as delivered)",
    source=f"cds:{dataset} {request}",
    license="CC-BY-4.0 (Copernicus licence; acceptance on the CDS website)",
    bbox_lonlat=(west, south, east, north),
    crs="EPSG:4326 (regular 0.25° lat/lon)",
    native_resolution="0.25° (~31 km), hourly",
    time_coverage=(f"{year}-{month:02d}-01T00:00:00Z", f"{year}-{month:02d}-{days:02d}T23:00:00Z"),
)
try:
    cdsapi.Client(quiet=True).retrieve(dataset, request, str(part))
    part.replace(target)
except Exception as exc:  # record the failure, then re-raise
    part.unlink(missing_ok=True)
    message = f"{type(exc).__name__}: {exc}"[:500]
    append_manifest(out_dir / "manifest.jsonl",
                    AssetRecord(**common, status="failed", error=message))
    raise
rec = AssetRecord.from_file(
    target, out_dir, **common, lineage="cdsapi retrieve, GRIB unarchived"
)
append_manifest(out_dir / "manifest.jsonl", rec)
print(rec.asset_id, rec.size_bytes, rec.sha256)
