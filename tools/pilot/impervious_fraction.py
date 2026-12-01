"""Built-up / impervious fraction per catchment from GHSL and ESA WorldCover (D002, D015).

Usage (inside the project env):
    python tools/pilot/impervious_fraction.py LABEL_TIF OUT_NAME

LABEL_TIF  catchment label raster (int, 0 = outside), e.g.
           runs/discharge_pilot_v1/catchments_by_outlet.tif
OUT_NAME   output folder under runs/

Sources (git-ignored under data/raw, fetched with tools/audit/http_fetch.py):
  GHSL GHS-BUILT-S R2023A, epoch 2020, 100 m, World Mollweide (ESRI:54009).
      Cell value = built-up surface in m2 per 10,000 m2 cell (65535 = no data).
      "Built-up surface" is the gross building footprint ("any roofed structure");
      roads and other paved ground are NOT included (GHSL Data Package 2023, 2.1.1.1).
      The 2020 epoch is predicted from the 2018 Sentinel-2 epoch.
  ESA WorldCover 2021 v200, 10 m, EPSG:4326. Class 50 "Built-up" (buildings, roads
      and other man-made structures) as a 0/1 cover; 0 = no data.

Both are averaged onto the 30 m label grid (area-weighted average resampling), then
averaged per label. No-data cells are excluded and counted, never treated as zero.
Neither product is an impervious-surface map; the two bracket it from below (GHSL,
roofs only) and with a different definition (WorldCover, binary built-up incl. roads).
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.warp import Resampling, reproject

ROOT = Path(__file__).resolve().parents[2]
GHSL = sorted((ROOT / "data/raw/ghsl/extracted").glob("GHS_BUILT_S_E2020_*_R*_C*.tif"))
WC = ROOT / "data/raw/esa_worldcover/ESA_WorldCover_10m_2021_v200_S24W045_Map.tif"


def onto_grid(
    src_path: Path, shape: tuple[int, int], transform: Any, crs: Any, fn: Any
) -> np.ndarray:
    """Read one source raster, convert with fn (NaN = no data) and average onto the grid."""
    with rasterio.open(src_path) as s:
        a = fn(s.read(1)).astype(np.float32)
        dst = np.full(shape, np.nan, np.float32)
        reproject(
            a,
            dst,
            src_transform=s.transform,
            src_crs=s.crs,
            src_nodata=np.nan,
            dst_transform=transform,
            dst_crs=crs,
            dst_nodata=np.nan,
            resampling=Resampling.average,
        )
    return dst


def mosaic(parts: list[np.ndarray]) -> np.ndarray:
    out = np.full(parts[0].shape, np.nan, np.float32)
    for p in parts:
        fill = np.isnan(out) & ~np.isnan(p)
        out[fill] = p[fill]
    return out


def ghsl_frac(a: np.ndarray) -> np.ndarray:
    f = a.astype(np.float32) / 10000.0
    f[a == 65535] = np.nan
    return f


def wc_built(a: np.ndarray) -> np.ndarray:
    f = (a == 50).astype(np.float32)
    f[a == 0] = np.nan
    return f


def main(argv: list[str]) -> int:
    label_tif, out = Path(argv[0]), ROOT / "runs" / argv[1]
    out.mkdir(parents=True, exist_ok=True)
    with rasterio.open(label_tif) as s:
        lab = s.read(1)
        prof = s.profile
        shape, tr, crs = lab.shape, s.transform, s.crs
    g = mosaic([onto_grid(p, shape, tr, crs, ghsl_frac) for p in GHSL])
    w = onto_grid(WC, shape, tr, crs, wc_built)

    prof.update(dtype="float32", nodata=np.nan, count=2, compress="deflate")
    with rasterio.open(out / "built_fraction_30m.tif", "w", **prof) as d:
        d.write(g, 1)
        d.write(w, 2)
        d.set_band_description(1, "GHSL GHS-BUILT-S E2020 fraction (roofs only)")
        d.set_band_description(2, "ESA WorldCover 2021 class 50 built-up fraction")

    cell_km2 = abs(tr.a * tr.e) / 1e6
    rows: dict[str, Any] = {}
    for k in np.unique(lab[lab > 0]):
        m = lab == k
        gv, wv = g[m], w[m]
        rows[str(int(k))] = {
            "area_km2": float(m.sum() * cell_km2),
            "ghsl_built_fraction": float(np.nanmean(gv)) if np.isfinite(gv).any() else None,
            "ghsl_nodata_cells": int(np.isnan(gv).sum()),
            "worldcover_built_fraction": float(np.nanmean(wv)) if np.isfinite(wv).any() else None,
            "worldcover_nodata_cells": int(np.isnan(wv).sum()),
        }
    allm = lab > 0
    summary = {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "labels": str(label_tif),
        "sources": {"ghsl": [p.name for p in GHSL], "worldcover": WC.name},
        "all_catchments": {
            "area_km2": float(allm.sum() * cell_km2),
            "ghsl_built_fraction": float(np.nanmean(g[allm])),
            "worldcover_built_fraction": float(np.nanmean(w[allm])),
        },
        "per_label": rows,
        "note": "GHSL = building footprint only; WorldCover class 50 includes roads. "
        "Neither is an impervious-surface map.",
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1), "utf-8")
    print(json.dumps(summary["all_catchments"], indent=1))
    for k, v in rows.items():
        print(
            f"{k:>4} {v['area_km2']:8.1f} km2  GHSL {v['ghsl_built_fraction']:.3f}"
            f"  WC {v['worldcover_built_fraction']:.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
