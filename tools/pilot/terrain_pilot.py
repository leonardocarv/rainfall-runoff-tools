"""Phase 2 terrain pilot (D012): conditioning, flow routing and outlet catchments.

Usage (inside the project env):
    python tools/pilot/terrain_pilot.py CONFIG TILE_DIR OUT_NAME [options]

CONFIG     case configuration (paths, CRS, estuary polygon, outlet inventory)
TILE_DIR   directory with byte-range DEM tiles and fetch_manifest.json, relative
           to ``paths.raw`` (written by tools/audit/fetch_tiff_tiles_by_range.py)
OUT_NAME   sub-directory of ``paths.processed`` for the outputs

Steps (D012, approved 2026-12-01):
 1. Mosaic the native DEM tiles verbatim into a GeoTIFF (no resampling).
 2. Reproject once to the case CRS at --cell metres, bilinear. The result is a
    *derived* grid, never native resolution.
 3. Estuary mask: the estuary polygon after a morphological opening of
    --min-width metres, which removes narrow channel reaches (option i). The
    main water body (largest part) is kept. Mask and DEM-nodata (open sea)
    cells are set to nodata, which WhiteboxTools treats as outflow edges.
 4. Least-cost breaching (--breach-dist cells), then filling of residual
    depressions with flat correction.
 5. D8 pointer and flow accumulation.
 6. Every terminal cell (its D8 neighbour is nodata or off-grid) is labelled
    by where it drains: estuary mask, sea/other nodata, or the grid edge. The
    grid-edge share is the truncation check: it must contain no cells that
    would drain to the estuary through terrain outside the subset.
 7. Each outlet of the inventory is snapped to the terminal estuary cell with
    the largest accumulation within --snap-dist metres; catchments are
    delineated for these outlets.

All parameters are pilot values for sensitivity testing; they are recorded in
the run manifest and are not adopted defaults.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import zlib
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.ops import transform as shp_transform

from rainfall_runoff.config import load_config

NODATA = -9999.0
# WhiteboxTools D8 pointer codes (non-ESRI): code -> (drow, dcol)
D8 = {
    1: (-1, 1),
    2: (0, 1),
    4: (1, 1),
    8: (1, 0),
    16: (1, -1),
    32: (0, -1),
    64: (-1, -1),
    128: (-1, 0),
}
DEST_ESTUARY, DEST_SEA, DEST_EDGE, DEST_PIT = 1, 2, 3, 4


def wbt(tool: str, *args: str) -> None:
    exe = shutil.which("whitebox_tools")
    if exe is None:
        raise SystemExit("whitebox_tools not found in PATH (activate the project env)")
    cmd = [exe, f"--run={tool}", *args, "-v=false"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"{tool} failed:\n{res.stdout}\n{res.stderr}")


def mosaic_tiles(tile_dir: Path, out: Path) -> dict[str, object]:
    m = json.loads((tile_dir / "fetch_manifest.json").read_text(encoding="utf-8"))
    tw, th = m["tile_w"], m["tile_h"]
    r0, r1 = m["tile_rows"]
    c0, c1 = m["tile_cols"]
    if (m["compression"], m["predictor"], m["sample_format"], m["bits"]) != (8, 1, 3, 32):
        raise SystemExit("unsupported tile encoding (expected deflate float32, no predictor)")
    arr = np.full(((r1 - r0 + 1) * th, (c1 - c0 + 1) * tw), NODATA, np.float32)
    for t in m["tiles"]:
        raw = (tile_dir / t["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != t["sha256"]:
            raise SystemExit(f"hash mismatch in {t['file']}")
        a = np.frombuffer(zlib.decompress(raw), "<f4").reshape(th, tw)
        rr, cc = (t["row"] - r0) * th, (t["col"] - c0) * tw
        arr[rr : rr + th, cc : cc + tw] = a
    psx, psy = m["pixel_scale_deg"]
    ox, oy = m["origin_lonlat_upper_left"]
    transform = Affine(psx, 0, ox + c0 * tw * psx, 0, -psy, oy - r0 * th * psy)
    profile = dict(
        driver="GTiff",
        width=arr.shape[1],
        height=arr.shape[0],
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
        nodata=NODATA,
        compress="deflate",
        tiled=True,
    )
    with rasterio.open(out, "w", **profile) as dst:
        dst.write(arr, 1)
    return {
        "source_url": m["source_url"],
        "native_pixel_deg": [psx, psy],
        "shape": list(arr.shape),
        "tiles": len(m["tiles"]),
    }


def reproject(src: Path, dst: Path, crs: str, cell: float) -> None:
    exe = shutil.which("gdalwarp")
    if exe is None:
        raise SystemExit("gdalwarp not found")
    subprocess.run(
        [
            exe,
            "-q",
            "-overwrite",
            "-t_srs",
            crs,
            "-tr",
            str(cell),
            str(cell),
            "-tap",
            "-r",
            "bilinear",
            "-srcnodata",
            str(NODATA),
            "-dstnodata",
            str(NODATA),
            "-co",
            "COMPRESS=DEFLATE",
            "-co",
            "TILED=YES",
            str(src),
            str(dst),
        ],
        check=True,
    )


def estuary_mask_geom(
    polygon_path: Path, crs: str, min_width: float
) -> tuple[Polygon, dict[str, float]]:
    gj = json.loads(polygon_path.read_text(encoding="utf-8"))
    geoms = [shape(f["geometry"]) for f in gj["features"]]
    tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    poly = shp_transform(tr.transform, geoms[0] if len(geoms) == 1 else MultiPolygon(geoms))
    opened = poly.buffer(-min_width / 2, join_style="mitre").buffer(
        min_width / 2, join_style="mitre"
    )
    parts = list(opened.geoms) if isinstance(opened, MultiPolygon) else [opened]
    main = max(parts, key=lambda p: p.area)
    stats = {
        "polygon_km2": poly.area / 1e6,
        "opened_km2": opened.area / 1e6,
        "main_km2": main.area / 1e6,
        "removed_km2": (poly.area - main.area) / 1e6,
        "opened_parts": len(parts),
    }
    return main, stats


def terminal_destinations(ptr: np.ndarray, valid: np.ndarray, estuary: np.ndarray) -> np.ndarray:
    """Destination class of every terminal valid cell (0 for non-terminal)."""
    nr, nc = ptr.shape
    dest = np.zeros(ptr.shape, np.int8)
    rows, cols = np.nonzero(valid)
    p = ptr[rows, cols].astype(np.int64)
    dr = np.zeros_like(p)
    dc = np.zeros_like(p)
    for code, (a, b) in D8.items():
        dr[p == code], dc[p == code] = a, b
    nr_, nc_ = rows + dr, cols + dc
    flows = p > 0
    off = flows & ((nr_ < 0) | (nr_ >= nr) | (nc_ < 0) | (nc_ >= nc))
    inside = flows & ~off
    tr, tc = nr_[inside], nc_[inside]
    to_invalid = ~valid[tr, tc]
    idx = np.nonzero(inside)[0][to_invalid]
    to_est = estuary[nr_[idx], nc_[idx]]
    dest[rows[idx[to_est]], cols[idx[to_est]]] = DEST_ESTUARY
    dest[rows[idx[~to_est]], cols[idx[~to_est]]] = DEST_SEA
    dest[rows[off], cols[off]] = DEST_EDGE
    # Pointer 0 (no lower valid neighbour): the cell ends a flow path. Classify it
    # by its neighbourhood: estuary first, then other nodata (sea), then grid edge;
    # otherwise it is an unresolved interior pit.
    zr, zc = rows[~flows], cols[~flows]
    pad_est = np.pad(estuary, 1, constant_values=False)
    pad_inv = np.pad(~valid, 1, constant_values=False)
    near_est = np.zeros(zr.shape, bool)
    near_inv = np.zeros(zr.shape, bool)
    for a, b in D8.values():
        near_est |= pad_est[zr + 1 + a, zc + 1 + b]
        near_inv |= pad_inv[zr + 1 + a, zc + 1 + b]
    border = (zr == 0) | (zr == nr - 1) | (zc == 0) | (zc == nc - 1)
    cls = np.full(zr.shape, DEST_PIT, np.int8)
    cls[border] = DEST_EDGE
    cls[near_inv & ~near_est] = DEST_SEA
    cls[near_est] = DEST_ESTUARY
    dest[zr, zc] = cls
    return dest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("config")
    ap.add_argument("tile_dir")
    ap.add_argument("out_name")
    ap.add_argument("--cell", type=float, default=30.0)
    ap.add_argument("--min-width", type=float, default=100.0)
    ap.add_argument("--breach-dist", type=int, default=100)
    ap.add_argument("--snap-dist", type=float, default=1500.0)
    a = ap.parse_args(argv)

    cfg = load_config(a.config)
    crs = cfg.region.projected_crs
    if crs is None or cfg.region.estuary_polygon is None or cfg.region.outlet_inventory is None:
        raise SystemExit("config needs region.projected_crs, estuary_polygon and outlet_inventory")
    if a.cell < cfg.terrain.max_native_pixel_size_m:
        raise SystemExit("--cell finer than the native threshold would create false resolution")
    tile_dir = cfg.resolve(cfg.paths.raw) / a.tile_dir
    out = cfg.resolve(cfg.paths.processed) / a.out_name
    out.mkdir(parents=True, exist_ok=True)
    f = {
        k: out / v
        for k, v in dict(
            native="dem_native_wgs84.tif",
            derived="dem_derived.tif",
            masked="dem_masked.tif",
            breached="dem_breached.tif",
            filled="dem_conditioned.tif",
            ptr="d8_pointer.tif",
            acc="d8_accum_cells.tif",
            dest="terminal_dest.tif",
            pour="pour_points.tif",
            basins_dest="basins_by_destination.tif",
            basins="catchments_outlets.tif",
        ).items()
    }

    info: dict[str, object] = {
        "started_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "params": vars(a),
        "crs": crs,
    }
    info["native"] = mosaic_tiles(tile_dir, f["native"])
    reproject(f["native"], f["derived"], crs, a.cell)

    with rasterio.open(f["derived"]) as src:
        dem = src.read(1)
        prof = src.profile
        transform = src.transform
    geom, mstats = estuary_mask_geom(cfg.resolve(cfg.region.estuary_polygon), crs, a.min_width)
    info["estuary_mask"] = mstats
    est = rasterize(
        [(mapping(geom), 1)], out_shape=dem.shape, transform=transform, fill=0, dtype="uint8"
    ).astype(bool)
    masked = np.where(est, NODATA, dem).astype(np.float32)
    with rasterio.open(f["masked"], "w", **prof) as dst:
        dst.write(masked, 1)

    wbt(
        "BreachDepressionsLeastCost",
        f"--dem={f['masked']}",
        f"--output={f['breached']}",
        f"--dist={a.breach_dist}",
        "--min_dist",
    )
    wbt("FillDepressions", f"--dem={f['breached']}", f"--output={f['filled']}", "--fix_flats")
    wbt("D8Pointer", f"--dem={f['filled']}", f"--output={f['ptr']}")
    wbt(
        "D8FlowAccumulation",
        f"--input={f['ptr']}",
        f"--output={f['acc']}",
        "--pntr",
        "--out_type=cells",
    )

    with rasterio.open(f["filled"]) as src:
        filled = src.read(1)
    with rasterio.open(f["ptr"]) as src:
        ptr = src.read(1)
        iprof = src.profile
    with rasterio.open(f["acc"]) as src:
        acc = src.read(1)
    valid = filled != NODATA
    ptr = np.where(valid, ptr, 0)
    dest = terminal_destinations(ptr, valid, est)
    cell_km2 = a.cell * a.cell / 1e6
    iprof.update(dtype="int32", nodata=0, compress="deflate")
    with rasterio.open(f["dest"], "w", **iprof) as dst:
        dst.write(dest.astype(np.int32), 1)
    wbt(
        "Watershed",
        f"--d8_pntr={f['ptr']}",
        f"--pour_pts={f['dest']}",
        f"--output={f['basins_dest']}",
    )
    with rasterio.open(f["basins_dest"]) as src:
        bd = src.read(1)
    info["contributing_km2"] = {
        name: float((bd == code).sum() * cell_km2)
        for name, code in (
            ("estuary", DEST_ESTUARY),
            ("sea_or_nodata", DEST_SEA),
            ("grid_edge", DEST_EDGE),
            ("interior_pit", DEST_PIT),
        )
    }
    info["terminal_cells"] = {
        name: int((dest == code).sum())
        for name, code in (
            ("estuary", DEST_ESTUARY),
            ("sea_or_nodata", DEST_SEA),
            ("grid_edge", DEST_EDGE),
            ("interior_pit", DEST_PIT),
        )
    }

    # outlets
    tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    inv_t = ~transform
    est_term = dest == DEST_ESTUARY
    pour = np.zeros(dem.shape, np.int32)
    outlets = []
    with open(cfg.resolve(cfg.region.outlet_inventory), newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    rad = int(np.ceil(a.snap_dist / a.cell))
    for k, r in enumerate(rows, start=1):
        if r.get("crs", "EPSG:4326") != "EPSG:4326":
            raise SystemExit("outlet inventory must be EPSG:4326 lon/lat")
        x, y = tr.transform(float(r["lon"]), float(r["lat"]))
        cc, rr = (int(np.floor(v)) for v in inv_t * (x, y))
        r0, r1 = max(rr - rad, 0), min(rr + rad + 1, dem.shape[0])
        c0, c1 = max(cc - rad, 0), min(cc + rad + 1, dem.shape[1])
        yy, xx = np.mgrid[r0:r1, c0:c1]
        dist = np.hypot(yy - rr, xx - cc) * a.cell
        cand = est_term[r0:r1, c0:c1] & (dist <= a.snap_dist)
        rec: dict[str, object] = {"outlet_id": r["outlet_id"], "id": k}
        if not cand.any():
            rec["status"] = "no_estuary_terminal_cell_within_snap_dist"
        else:
            sub = np.where(cand, acc[r0:r1, c0:c1], -1)
            i, j = np.unravel_index(np.argmax(sub), sub.shape)
            sr, sc = r0 + i, c0 + j
            if pour[sr, sc]:
                rec["status"] = f"same_cell_as_id_{pour[sr, sc]}"
            else:
                pour[sr, sc] = k
                rec["status"] = "snapped"
            rec.update(
                snap_distance_m=float(dist[i, j]),
                accum_km2=float(acc[sr, sc] * cell_km2),
                snapped_row=int(sr),
                snapped_col=int(sc),
            )
        outlets.append(rec)
    with rasterio.open(f["pour"], "w", **iprof) as dst:
        dst.write(pour, 1)
    wbt("Watershed", f"--d8_pntr={f['ptr']}", f"--pour_pts={f['pour']}", f"--output={f['basins']}")
    with rasterio.open(f["basins"]) as src:
        bas = src.read(1)
    for rec in outlets:
        rec["catchment_km2"] = float((bas == rec["id"]).sum() * cell_km2)
        cells = bas == rec["id"]
        rec["touches_grid_edge"] = bool(
            cells[0].any() or cells[-1].any() or cells[:, 0].any() or cells[:, -1].any()
        )
    info["outlets"] = outlets
    est_area = info["contributing_km2"]["estuary"]  # type: ignore[index]
    assigned = sum(float(o["catchment_km2"]) for o in outlets)  # type: ignore[arg-type]
    info["estuary_contributing_assigned_km2"] = assigned
    info["estuary_contributing_unassigned_km2"] = est_area - assigned
    info["finished_utc"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    (out / "pilot_summary.json").write_text(
        json.dumps(info, indent=1, default=str), encoding="utf-8"
    )
    print(json.dumps(info, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
