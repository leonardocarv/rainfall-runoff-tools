"""Build the operational catchment table and the regional parameter ensemble (D018).

Usage (inside the project env, from the repository root):
    python tools/ops/build_regional_parameters.py [--n-per-donor 50 --seed 20261202]

Inputs (git-ignored, produced earlier in the project):
  runs/discharge_pilot_v2_imp/catchments_by_outlet.tif  per-outlet labels (terrain v3_b10)
  runs/discharge_pilot_v2_imp/summary.json              area, Kirpich tc, impervious bounds
  runs/calib_{cedae,japuiba}_era5[_rev]/evaluated_params.npy  ERA5 calibrations (D003)
  runs/inea_{cedae,japuiba}_2023/gauge_catchment.tif    donor catchments (tc of the donor)
  data/processed/terrain_pilot_v3_b10/                  D8 pointer, accumulation, DEM
Outputs:
  data/processed/ops_catchments_v3_b10/catchments_by_outlet.tif (copy of the labels)
  configs/guanabara/catchments_v3_b10.csv     outlet_id, label, area_km2, tc_h, imp bounds
  configs/guanabara/parameters_regional_v1.csv  pooled ensemble (src/rainfall_runoff/parameters.py)
  configs/guanabara/parameters_regional_v1.json provenance
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import rasterio

from rainfall_runoff.parameters import Donor, regional_ensemble, write_table
from rainfall_runoff.terrain.flowpath import kirpich_tc_hours, longest_flow_path

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "runs/discharge_pilot_v2_imp"
TERRAIN = ROOT / "data/processed/terrain_pilot_v3_b10"
CFG = ROOT / "configs/guanabara"
DONORS = {
    "cedae_era5": ("calib_cedae_era5", "inea_cedae_2023"),
    "cedae_era5_rev": ("calib_cedae_era5_rev", "inea_cedae_2023"),
    "japuiba_era5": ("calib_japuiba_era5", "inea_japuiba_2023"),
    "japuiba_era5_rev": ("calib_japuiba_era5_rev", "inea_japuiba_2023"),
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tc_of_mask(
    mask: np.ndarray, pointer: np.ndarray, acc: np.ndarray, dem: np.ndarray, cell: float
) -> float:
    r0, c0 = np.unravel_index(int(np.argmax(np.where(mask, acc, -1))), acc.shape)
    fp = longest_flow_path(np.where(mask, pointer, 0), dem, (int(r0), int(c0)), cell)
    return float(kirpich_tc_hours(fp.length_m, max(fp.slope, 1e-4)))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n-per-donor", type=int, default=50)
    ap.add_argument("--seed", type=int, default=20261202)
    a = ap.parse_args()

    with rasterio.open(TERRAIN / "d8_pointer.tif") as src:
        pointer = src.read(1)
        tr = src.transform
    with rasterio.open(TERRAIN / "d8_accum_cells.tif") as src:
        acc = src.read(1)
    with rasterio.open(TERRAIN / "dem_conditioned.tif") as src:
        dem = src.read(1)

    summ = json.loads((PILOT / "summary.json").read_text("utf-8"))
    if summ["terrain_run"] != "terrain_pilot_v3_b10":
        raise SystemExit("pilot labels are not from terrain_pilot_v3_b10")
    out_dir = ROOT / "data/processed/ops_catchments_v3_b10"
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(PILOT / "catchments_by_outlet.tif", out_dir / "catchments_by_outlet.tif")
    with open(CFG / "outlets_delft3d.csv", newline="", encoding="utf-8") as fh:
        ids = [r["outlet_id"] for r in csv.DictReader(fh)]
    with open(CFG / "catchments_v3_b10.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["outlet_id", "label", "area_km2", "tc_kirpich_h", "imp_lo", "imp_hi"])
        for i, k in enumerate(ids):
            o = summ["outlets"][k]
            lo, hi = o["impervious_fraction_bounds"]
            w.writerow(
                [
                    k,
                    i + 1,
                    f"{o['area_km2']:.4f}",
                    f"{o['kirpich_tc_hours']:.4f}",
                    f"{lo:.5f}",
                    f"{hi:.5f}",
                ]
            )

    donors, prov = [], {}
    for name, (run, cat) in DONORS.items():
        ev_path = ROOT / "runs" / run / "evaluated_params.npy"
        ev = np.load(ev_path)
        with rasterio.open(ROOT / "runs" / cat / "gauge_catchment.tif") as src:
            if src.transform != tr or src.shape != pointer.shape:
                raise SystemExit(f"{cat}: catchment raster not on the terrain grid")
            mask = src.read(1) > 0
        tc = tc_of_mask(mask, pointer, acc, dem, abs(tr.a))
        donors.append(Donor(name, ev, tc))
        cal = json.loads((ROOT / "runs" / run / "summary.json").read_text("utf-8"))
        prov[name] = {
            "run": run,
            "evaluated_params_sha256": sha(ev_path),
            "tc_kirpich_h": tc,
            "best_params": cal["best_params"],
            "calibration_period": cal["periods"]["calibration"],
            "validation_KGE": cal["validation"]["KGE"],
        }
    table = regional_ensemble(donors, a.n_per_donor, a.seed)
    write_table(table, CFG / "parameters_regional_v1.csv")
    meta = {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "decision": "D018 item 4 (approved 2026-12-02: 'Ensemble regional')",
        "rule": (
            "behavioural = calibration KGE within 0.05 of best; "
            "X4 scaled by Kirpich tc ratio, clipped to [0.6, 48] h"
        ),
        "n_per_donor": a.n_per_donor,
        "seed": a.seed,
        "members": table.size,
        "donors": prov,
        "status": "UNVALIDATED for all 14 outlets (no independent discharge at the outlets)",
    }
    (CFG / "parameters_regional_v1.json").write_text(json.dumps(meta, indent=1), "utf-8")
    print(json.dumps(meta, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
