"""Build an outlet's own GR4H parameter table from gauge calibrations (D021).

Usage (inside the project env, from the repository root):
    python tools/ops/build_outlet_parameters.py TERRAIN_RUN LAT LON OUT_CSV RUN [RUN ...]
        [--snap-cells N --n-per-donor 100 --seed 20261203 --overwrite]

RUN are calibration folders under runs/ (``tools/pilot/calibrate_gauge.py``) at the same
gauge, e.g. both split-sample directions. The gauge catchment is rebuilt exactly as the
calibration did (snap to the largest accumulation within --snap-cells, upstream D8 mask) and
its Kirpich tc is the donor tc for the X4 scaling rule of D018 (applied by the operational
chain with the outlet's own tc). The pooled ensemble uses the behavioural rule of
``rainfall_runoff.parameters.regional_ensemble``; a JSON with the same stem records donors,
skill and provenance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "pilot"))
sys.path.insert(0, str(ROOT / "tools" / "ops"))

from build_regional_parameters import tc_of_mask  # noqa: E402
from gauge_comparison import upstream_mask  # noqa: E402

from rainfall_runoff.parameters import Donor, regional_ensemble, write_table  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("terrain_run")
    ap.add_argument("lat", type=float)
    ap.add_argument("lon", type=float)
    ap.add_argument("out_csv", type=Path)
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--snap-cells", type=int, default=3, help="as in the calibration run")
    ap.add_argument("--n-per-donor", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261203)
    ap.add_argument("--overwrite", action="store_true")
    a = ap.parse_args()
    if a.out_csv.exists() and not a.overwrite:
        raise SystemExit(f"{a.out_csv} exists (states depend on it); use --overwrite")
    tdir = ROOT / "data" / "processed" / a.terrain_run
    with rasterio.open(tdir / "d8_pointer.tif") as src:
        pointer, tr, crs = src.read(1), src.transform, src.crs
    with rasterio.open(tdir / "d8_accum_cells.tif") as src:
        acc = src.read(1)
    with rasterio.open(tdir / "dem_conditioned.tif") as src:
        dem = src.read(1)
    x, y = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(a.lon, a.lat)
    r, c = rasterio.transform.rowcol(tr, x, y)
    k = a.snap_cells
    if not (k <= r < acc.shape[0] - k and k <= c < acc.shape[1] - k):
        raise SystemExit("gauge too close to the grid edge for the snap window")
    win = acc[r - k : r + k + 1, c - k : c + k + 1]
    dr, dc = np.unravel_index(int(np.argmax(win)), win.shape)
    mask = upstream_mask(pointer, r - k + int(dr), c - k + int(dc))
    area = float(mask.sum() * abs(tr.a * tr.e) / 1e6)
    tc = tc_of_mask(mask, pointer, acc, dem, abs(tr.a))
    donors, prov = [], {}
    for run in a.runs:
        d = ROOT / "runs" / run
        summ = json.loads((d / "summary.json").read_text("utf-8"))
        if abs(summ["area_km2"] - area) > 0.01 * area:
            raise SystemExit(f"{run}: calibrated area {summ['area_km2']} != rebuilt {area}")
        ev_path = d / "evaluated_params.npy"
        donors.append(Donor(run, np.load(ev_path), tc))
        prov[run] = {
            "evaluated_params_sha256": hashlib.sha256(ev_path.read_bytes()).hexdigest(),
            "periods": summ["periods"],
            "best_params": summ["best_params"],
            "calibration_KGE": summ["calibration"]["KGE"],
            "validation_KGE": summ["validation"]["KGE"],
            "validation_bias_pct": summ["validation"].get("bias_pct"),
        }
    table = regional_ensemble(donors, a.n_per_donor, a.seed)
    write_table(table, a.out_csv)
    meta = {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "decision": "D021 (approved 2026-12-03: 'Parâmetros próprios')",
        "gauge_lat_lon": [a.lat, a.lon],
        "gauge_area_km2": area,
        "gauge_tc_kirpich_h": tc,
        "n_per_donor": a.n_per_donor,
        "seed": a.seed,
        "members": table.size,
        "donors": prov,
    }
    a.out_csv.with_suffix(".json").write_text(json.dumps(meta, indent=1), "utf-8")
    print(json.dumps(meta, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
