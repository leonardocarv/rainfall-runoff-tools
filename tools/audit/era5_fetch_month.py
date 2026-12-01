"""Fetch one month of hourly ERA5 single-level variables (GRIB) and record it.

Usage (inside the project env):
    python tools/audit/era5_fetch_month.py OUT YEAR MONTH N W S E VAR [VAR ...]

MONTH may be ``all`` to fetch the whole year in one CDS request (fewer queue
entries; the CDS asks clients to request sequentially).

<var> are CDS names, e.g. total_precipitation 2m_temperature. Credentials are
read by cdsapi from the user's own configuration; this script never reads or
prints them. The file is written atomically (via .part) and appended to
<out_dir>/manifest.jsonl. An existing target is skipped.
"""

from __future__ import annotations

import calendar
import sys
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


def main(argv: list[str]) -> int:
    out_dir = Path(argv[0])
    year = int(argv[1])
    whole_year = argv[2] == "all"
    months = list(range(1, 13)) if whole_year else [int(argv[2])]
    north, west, south, east = map(float, argv[3:7])
    variables = argv[7:]
    if not variables:
        raise SystemExit("give at least one variable")
    last_days = calendar.monthrange(year, months[-1])[1]
    request = {
        "product_type": ["reanalysis"],
        "variable": variables,
        "year": [f"{year}"],
        "month": [f"{m:02d}" for m in months],
        "day": [f"{d:02d}" for d in range(1, 32)],
        "time": [f"{h:02d}:00" for h in range(24)],
        "area": [north, west, south, east],
        "data_format": "grib",
        "download_format": "unarchived",
    }
    dataset = "reanalysis-era5-single-levels"
    tag = "-".join(SHORT.get(v, v) for v in variables)
    box = f"{north}_{west}_{south}_{east}".replace("-", "m")
    period = f"{year}" if whole_year else f"{year}{months[0]:02d}"
    target = out_dir / f"era5_{tag}_{period}_{box}.grib"
    if target.exists():
        print("exists", target.name)
        return 0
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
        time_coverage=(
            f"{year}-{months[0]:02d}-01T00:00:00Z",
            f"{year}-{months[-1]:02d}-{last_days:02d}T23:00:00Z",
        ),
    )
    try:
        cdsapi.Client(quiet=True).retrieve(dataset, request, str(part))
        part.replace(target)
    except Exception as exc:  # record the failure, then re-raise
        part.unlink(missing_ok=True)
        message = f"{type(exc).__name__}: {exc}"[:500]
        append_manifest(
            out_dir / "manifest.jsonl", AssetRecord(**common, status="failed", error=message)
        )
        raise
    rec = AssetRecord.from_file(
        target, out_dir, **common, lineage="cdsapi retrieve, GRIB unarchived"
    )
    append_manifest(out_dir / "manifest.jsonl", rec)
    print(rec.asset_id, rec.size_bytes, rec.sha256)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
