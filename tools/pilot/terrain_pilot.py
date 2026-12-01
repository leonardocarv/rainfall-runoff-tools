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
 7. Outlets. ``--snap-mode radius`` (run v1): each model cell is snapped to the
    terminal estuary cell with the largest accumulation within --snap-dist
    metres. ``--snap-mode water`` (run v2, P1/P2): every terminal estuary cell
    goes to the mouth group whose model cell is nearest along a path inside the
    estuary mask (at most --water-path-max); groups with several outlets are
    split by the areas of each outlet's own BC25 river (see _outlets_water).

Optional burning (D012 C3, P3): lines of --burn-lines whose ``nome`` is listed
in --burn-names are rasterised on the derived grid and lowered by --burn-depth
metres before masking and breaching. With BC25 lines given, run v2 also
reports the P4 checks (named BC25 rivers near DEM streams; rivers per catchment).

All parameters are pilot values for sensitivity testing; they are recorded in
the run manifest and are not adopted defaults.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import heapq
import json
import shutil
import subprocess
import sys
import zlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from shapely.geometry import MultiPolygon, Polygon, mapping, shape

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
        # WhiteboxTools 2.4.0 FillDepressions panicked once ("Error unwrapping
        # 'output'") and succeeded unchanged on rerun; retry once and record it.
        first = (res.stdout + res.stderr).strip()[-300:]
        res = subprocess.run(cmd, capture_output=True, text=True)
        WBT_RETRIES.append({"tool": tool, "first_error": first, "retry_ok": res.returncode == 0})
        if res.returncode != 0:
            raise RuntimeError(f"{tool} failed twice:\n{res.stdout}\n{res.stderr}")


WBT_RETRIES: list[dict[str, Any]] = []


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
    poly = shapely.transform(
        geoms[0] if len(geoms) == 1 else MultiPolygon(geoms),
        lambda x, y: tr.transform(x, y),
        interleaved=False,
    )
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


def _read_inventory(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        if r.get("crs", "EPSG:4326") != "EPSG:4326":
            raise SystemExit("outlet inventory must be EPSG:4326 lon/lat")
    return rows


def _read_outlet_rivers(path: Path, inventory: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = {r["outlet_id"]: r for r in csv.DictReader(fh)}
    ids = {r["outlet_id"] for r in inventory}
    if set(rows) != ids:
        raise SystemExit(f"outlet-rivers ids differ from the inventory: {sorted(ids ^ set(rows))}")
    return {
        k: {"group": r["mouth_group"], "names": [n for n in r["bc25_names"].split(";") if n]}
        for k, r in rows.items()
    }


def _read_lines(path: Path, crs: str, shape_: tuple[int, ...], transform: Affine) -> Any:
    import pyogrio

    info = pyogrio.read_info(path)
    h, w = shape_
    x0, y1 = transform * (0, 0)
    x1, y0 = transform * (w, h)
    to_src = Transformer.from_crs(crs, info["crs"], always_xy=True)
    xs, ys = to_src.transform([x0, x1, x0, x1], [y0, y0, y1, y1])
    gdf = pyogrio.read_dataframe(path, bbox=(min(xs), min(ys), max(xs), max(ys)), columns=["nome"])
    return gdf[gdf["nome"].notna()].to_crs(crs).reset_index(drop=True)


def _cell_of(lon: float, lat: float, crs: str, transform: Affine) -> tuple[int, int]:
    x, y = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(lon, lat)
    col, row = ~transform * (x, y)
    return int(np.floor(row)), int(np.floor(col))


def _watershed(f: dict[str, Path], pour: np.ndarray, iprof: dict[str, Any]) -> np.ndarray:
    with rasterio.open(f["pour"], "w", **iprof) as dst:
        dst.write(pour.astype(np.int32), 1)
    wbt("Watershed", f"--d8_pntr={f['ptr']}", f"--pour_pts={f['pour']}", f"--output={f['basins']}")
    with rasterio.open(f["basins"]) as src:
        return np.asarray(src.read(1))


def _outlets_radius(
    a: argparse.Namespace,
    inventory: list[dict[str, str]],
    crs: str,
    transform: Affine,
    dest: np.ndarray,
    acc: np.ndarray,
    f: dict[str, Path],
    iprof: dict[str, Any],
) -> tuple[list[dict[str, Any]], np.ndarray]:
    """Run v1 rule: largest estuary terminal cell within a straight-line radius."""
    cell_km2 = a.cell * a.cell / 1e6
    est_term = dest == DEST_ESTUARY
    pour = np.zeros(dest.shape, np.int32)
    outlets: list[dict[str, Any]] = []
    rad = int(np.ceil(a.snap_dist / a.cell))
    for k, r in enumerate(inventory, start=1):
        rr, cc = _cell_of(float(r["lon"]), float(r["lat"]), crs, transform)
        r0, r1 = max(rr - rad, 0), min(rr + rad + 1, dest.shape[0])
        c0, c1 = max(cc - rad, 0), min(cc + rad + 1, dest.shape[1])
        yy, xx = np.mgrid[r0:r1, c0:c1]
        dist = np.hypot(yy - rr, xx - cc) * a.cell
        cand = est_term[r0:r1, c0:c1] & (dist <= a.snap_dist)
        rec: dict[str, Any] = {"outlet_id": r["outlet_id"], "id": k}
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
    bas = _watershed(f, pour, iprof)
    for rec in outlets:
        rec["catchment_km2"] = float((bas == rec["id"]).sum() * cell_km2)
    return outlets, bas


def _water_distance(
    est: np.ndarray, sources: dict[int, list[tuple[int, int]]], cell: float, max_m: float
) -> tuple[np.ndarray, np.ndarray]:
    """Multi-source shortest path inside the estuary mask (8-connected).

    Returns the nearest source label and the path length in metres for every
    estuary cell reached within ``max_m`` (label 0 elsewhere).
    """
    label = np.zeros(est.shape, np.int32)
    dist = np.full(est.shape, np.inf)
    heap: list[tuple[float, int, int, int]] = []
    for lab, cells in sources.items():
        for r, c in cells:
            if dist[r, c] > 0:
                dist[r, c] = 0.0
                label[r, c] = lab
                heapq.heappush(heap, (0.0, r, c, lab))
    nr, nc = est.shape
    steps = [(dr, dc, cell * (2**0.5 if dr and dc else 1.0)) for dr, dc in D8.values()]
    while heap:
        d, r, c, lab = heapq.heappop(heap)
        if d > dist[r, c]:
            continue
        for dr, dc, w in steps:
            rr, cc = r + dr, c + dc
            if 0 <= rr < nr and 0 <= cc < nc and est[rr, cc]:
                nd = d + w
                if nd < dist[rr, cc] and nd <= max_m:
                    dist[rr, cc] = nd
                    label[rr, cc] = lab
                    heapq.heappush(heap, (nd, rr, cc, lab))
    return label, dist


def _outlets_water(
    a: argparse.Namespace,
    inventory: list[dict[str, str]],
    rivers: dict[str, dict[str, Any]],
    crs: str,
    transform: Affine,
    est: np.ndarray,
    dest: np.ndarray,
    acc: np.ndarray,
    f: dict[str, Path],
    iprof: dict[str, Any],
) -> tuple[list[dict[str, Any]], np.ndarray]:
    """Run v2 rule (P1/P2).

    P1: every estuary terminal cell is assigned to the mouth group whose model
    cell is nearest along a path inside the estuary mask, if that path is at
    most --water-path-max. P2: a group with several outlets is split by the
    areas of each outlet's own named river (largest accumulation on its BC25
    lines inside the group catchment); the member with the largest own area is
    the main stem and receives the remainder.
    """
    cell_km2 = a.cell * a.cell / 1e6
    groups = sorted({rivers[r["outlet_id"]]["group"] for r in inventory})
    gid = {g: i + 1 for i, g in enumerate(groups)}
    sources: dict[int, list[tuple[int, int]]] = {}
    seed_m: dict[str, float] = {}
    rad = int(np.ceil(300.0 / a.cell))
    for r in inventory:
        rr, cc = _cell_of(float(r["lon"]), float(r["lat"]), crs, transform)
        r0, c0 = max(rr - rad, 0), max(cc - rad, 0)
        win = est[r0 : rr + rad + 1, c0 : cc + rad + 1]
        if not win.any():
            raise SystemExit(f"{r['outlet_id']}: no estuary cell within 300 m of the model cell")
        yy, xx = np.nonzero(win)
        k = int(np.argmin(np.hypot(yy + r0 - rr, xx + c0 - cc)))
        seed = (int(yy[k] + r0), int(xx[k] + c0))
        seed_m[r["outlet_id"]] = float(np.hypot(seed[0] - rr, seed[1] - cc) * a.cell)
        sources.setdefault(gid[rivers[r["outlet_id"]]["group"]], []).append(seed)
    wlab, wdist = _water_distance(est, sources, a.cell, a.water_path_max)

    # terminal estuary cells take the label of their nearest labelled water neighbour
    tr_, tc_ = np.nonzero(dest == DEST_ESTUARY)
    pour = np.zeros(dest.shape, np.int32)
    pad_l = np.pad(wlab, 1)
    pad_d = np.pad(wdist, 1, constant_values=np.inf)
    best_d = np.full(tr_.shape, np.inf)
    best_l = np.zeros(tr_.shape, np.int32)
    for dr, dc in D8.values():
        d = pad_d[tr_ + 1 + dr, tc_ + 1 + dc]
        lab = pad_l[tr_ + 1 + dr, tc_ + 1 + dc]
        better = (lab > 0) & (d < best_d)
        best_d[better], best_l[better] = d[better], lab[better]
    pour[tr_, tc_] = best_l
    bas = _watershed(f, pour, iprof)

    group_info: dict[int, dict[str, Any]] = {}
    for g, i in gid.items():
        sel = best_l == i
        a_term = acc[tr_[sel], tc_[sel]] * cell_km2
        top = np.argsort(-a_term)[:3]
        group_info[i] = {
            "group": g,
            "catchment_km2": float((bas == i).sum() * cell_km2),
            "terminal_cells": int(sel.sum()),
            "largest_mouths": [
                {
                    "accum_km2": float(a_term[t]),
                    "water_path_m": float(best_d[sel][t]),
                    "row": int(tr_[sel][t]),
                    "col": int(tc_[sel][t]),
                }
                for t in top
            ],
        }
    outlets: list[dict[str, Any]] = []
    for k, r in enumerate(inventory, start=1):
        g = rivers[r["outlet_id"]]["group"]
        outlets.append(
            {
                "outlet_id": r["outlet_id"],
                "id": k,
                "group": g,
                "group_id": gid[g],
                "seed_offset_m": seed_m[r["outlet_id"]],
                "bc25_names": rivers[r["outlet_id"]]["names"],
                "group_catchment_km2": group_info[gid[g]]["catchment_km2"],
                "largest_mouths": group_info[gid[g]]["largest_mouths"],
            }
        )
    _split_groups(a, outlets, bas, acc, transform)
    return outlets, bas


def _split_groups(
    a: argparse.Namespace,
    outlets: list[dict[str, Any]],
    bas: np.ndarray,
    acc: np.ndarray,
    transform: Affine,
) -> None:
    cell_km2 = a.cell * a.cell / 1e6
    by_group: dict[int, list[dict[str, Any]]] = {}
    for o in outlets:
        by_group.setdefault(o["group_id"], []).append(o)
    lines = None
    for members in by_group.values():
        total = members[0]["group_catchment_km2"]
        if len(members) == 1:
            members[0].update(catchment_km2=total, share=1.0, split="single")
            continue
        if lines is None:
            if a.burn_lines is None:
                raise SystemExit("splitting shared mouths needs --burn-lines (BC25 names)")
            lines = _LINES_CACHE["gdf"]
        own: dict[str, float] = {}
        for o in members:
            geoms = lines.geometry[lines["nome"].isin(o["bc25_names"])]
            if geoms.empty:
                own[o["outlet_id"]] = float("nan")
                continue
            cells = rasterize(
                [(mapping(g), 1) for g in geoms],
                out_shape=bas.shape,
                transform=transform,
                fill=0,
                dtype="uint8",
            ).astype(bool) & (bas == o["group_id"])
            own[o["outlet_id"]] = float(acc[cells].max() * cell_km2) if cells.any() else 0.0
        if any(np.isnan(v) or v <= 0 for v in own.values()):
            for o in members:
                o.update(catchment_km2=float("nan"), share=float("nan"), split="unresolved")
                o["own_river_km2"] = own[o["outlet_id"]]
            continue
        main = max(own, key=lambda k: own[k])
        tribs = sum(v for k, v in own.items() if k != main)
        for o in members:
            area = total - tribs if o["outlet_id"] == main else own[o["outlet_id"]]
            o.update(
                catchment_km2=float(area),
                share=float(area / total),
                own_river_km2=own[o["outlet_id"]],
                split="main_stem_remainder" if o["outlet_id"] == main else "tributary_own_area",
            )


_LINES_CACHE: dict[str, Any] = {}


def _checks(
    a: argparse.Namespace,
    lines: Any,
    burn_names: list[str],
    transform: Affine,
    acc: np.ndarray,
    bas: np.ndarray,
    bd: np.ndarray,
    outlets: list[dict[str, Any]],
) -> dict[str, Any]:
    """P4 checks: BC25 named rivers near DEM streams, and rivers inside each catchment."""
    from scipy.ndimage import binary_dilation

    cell_km2 = a.cell * a.cell / 1e6
    names = sorted(lines["nome"].unique())
    code = {n: i + 1 for i, n in enumerate(names)}
    rast = rasterize(
        [(mapping(g), code[n]) for g, n in zip(lines.geometry, lines["nome"], strict=True)],
        out_shape=bas.shape,
        transform=transform,
        fill=0,
        dtype="int32",
    )
    in_bay = bd == DEST_ESTUARY
    streams = acc * cell_km2 >= 1.0
    near = binary_dilation(streams, iterations=2)
    burned_codes = [code[n] for n in burn_names if n in code]
    is_burned = np.isin(rast, burned_codes)
    named = (rast > 0) & in_bay
    out: dict[str, Any] = {
        "stream_threshold_km2": 1.0,
        "buffer_m": 2 * a.cell,
        "burned_named_cells_near_stream": float(near[named & is_burned].mean()),
        "other_named_cells_near_stream": float(near[named & ~is_burned].mean()),
    }
    per_group: dict[str, list[tuple[str, float]]] = {}
    for o in outlets:
        g = o.get("group", o["outlet_id"])
        if g in per_group:
            continue
        gidv = o.get("group_id", o["id"])
        vals, counts = np.unique(rast[(bas == gidv) & (rast > 0)], return_counts=True)
        top = np.argsort(-counts)[:6]
        per_group[g] = [
            (names[vals[t] - 1], round(float(counts[t] * a.cell / 1000), 1)) for t in top
        ]
    out["bc25_rivers_in_catchment_km_of_line"] = per_group
    return out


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
    ap.add_argument("--snap-dist", type=float, default=1500.0, help="radius mode only")
    ap.add_argument("--snap-mode", choices=("radius", "water"), default="radius")
    ap.add_argument("--water-path-max", type=float, default=3000.0, help="water mode (m)")
    ap.add_argument("--outlet-rivers", help="CSV outlet_id,mouth_group,bc25_names (water mode)")
    ap.add_argument("--burn-lines", help="line vector with a 'nome' field, relative to paths.raw")
    ap.add_argument("--burn-names", help="text file: one line name per row to burn")
    ap.add_argument("--burn-depth", type=float, default=0.0, help="metres; 0 disables burning")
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
    bc25 = None
    burn_names: list[str] = []
    if a.burn_lines is not None:
        if a.burn_names is None:
            raise SystemExit("--burn-lines needs --burn-names")
        burn_names = [
            ln.strip()
            for ln in Path(a.burn_names).read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")
        ]
        bc25 = _read_lines(cfg.resolve(cfg.paths.raw) / a.burn_lines, crs, dem.shape, transform)
        _LINES_CACHE["gdf"] = bc25
        burn = bc25["nome"].isin(burn_names).to_numpy()
        if a.burn_depth > 0 and burn.any():
            burned = rasterize(
                [(mapping(g), 1) for g in bc25.geometry[burn]],
                out_shape=dem.shape,
                transform=transform,
                fill=0,
                dtype="uint8",
            ).astype(bool) & (dem != NODATA)
            dem = np.where(burned, dem - a.burn_depth, dem).astype(np.float32)
            missing = sorted(set(burn_names) - set(bc25["nome"][burn]))
            info["burning"] = {
                "names": burn_names,
                "names_not_found": missing,
                "reaches": int(burn.sum()),
                "cells": int(burned.sum()),
                "depth_m": a.burn_depth,
            }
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
    inventory = _read_inventory(cfg.resolve(cfg.region.outlet_inventory))
    if a.snap_mode == "radius":
        outlets, bas = _outlets_radius(a, inventory, crs, transform, dest, acc, f, iprof)
    else:
        if a.outlet_rivers is None:
            raise SystemExit("--snap-mode water needs --outlet-rivers")
        rivers = _read_outlet_rivers(Path(a.outlet_rivers), inventory)
        outlets, bas = _outlets_water(
            a, inventory, rivers, crs, transform, est, dest, acc, f, iprof
        )
        if bc25 is not None:
            info["checks"] = _checks(a, bc25, burn_names, transform, acc, bas, bd, outlets)
    info["outlets"] = outlets
    for rec in outlets:
        cells = bas == rec["group_id"] if "group_id" in rec else bas == rec["id"]
        rec["touches_grid_edge"] = bool(
            cells[0].any() or cells[-1].any() or cells[:, 0].any() or cells[:, -1].any()
        )
    est_area = info["contributing_km2"]["estuary"]  # type: ignore[index]
    assigned = float((bas > 0).sum() * cell_km2)
    info["estuary_contributing_assigned_km2"] = assigned
    info["estuary_contributing_unassigned_km2"] = est_area - assigned
    info["wbt_retries"] = WBT_RETRIES
    info["finished_utc"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    (out / "pilot_summary.json").write_text(
        json.dumps(info, indent=1, default=str), encoding="utf-8"
    )
    print(json.dumps(info, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
