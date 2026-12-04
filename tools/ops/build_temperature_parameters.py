"""Build the per-member parameter table of the river water-temperature model (D019).

Usage (inside the project env, from the repository root):
    python tools/ops/build_temperature_parameters.py PARAMETER_TABLE OUT_CSV [--seed 20261203]

One row per member of the discharge parameter table (same member count). Each parameter is
a Latin-hypercube draw within ``rainfall_runoff.temperature.heat.RANGES``; the ranges are
project assumptions (riparian shading of short-wave, reach residence time / Kirpich tc,
depth coefficient of h = c Q^0.4), not calibrated and not literature values. A JSON with
the same stem records seed, ranges and status.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from rainfall_runoff.parameters import read_table
from rainfall_runoff.temperature.heat import RANGES, TemperatureParams


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("parameter_table", type=Path)
    ap.add_argument("out_csv", type=Path)
    ap.add_argument("--seed", type=int, default=20261203)
    ap.add_argument("--overwrite", action="store_true", help="replace an existing table")
    a = ap.parse_args()
    if a.out_csv.exists() and not a.overwrite:
        raise SystemExit(f"{a.out_csv} exists (states depend on it); use --overwrite")
    n = read_table(a.parameter_table).size
    TemperatureParams.draw(n, a.seed).write(a.out_csv)
    meta = {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "decision": "D019 option A; D024 structure (A2 source time scale, B exposure range)",
        "members": n,
        "seed": a.seed,
        "sampling": "Latin hypercube, independent uniform per parameter",
        "ranges": RANGES,
        "ranges_status": (
            "project assumptions; D024 sensitivity test against INEA grab samples 2008-2010"
            " (not independent); parameters uncalibrated"
        ),
        "discharge_parameter_table": str(a.parameter_table),
        "discharge_parameter_table_sha256": hashlib.sha256(
            a.parameter_table.read_bytes()
        ).hexdigest(),
    }
    a.out_csv.with_suffix(".json").write_text(json.dumps(meta, indent=1), "utf-8")
    print(json.dumps(meta, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
