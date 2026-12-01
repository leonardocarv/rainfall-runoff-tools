"""Audit helper: estuary (bay water) polygon from a Delft3D land-boundary (.ldb) file.

Usage: python -I ldb_to_estuary.py <file.ldb> <out.geojson> <interior_lon> <interior_lat>
       <mouth_box_w> <mouth_box_s> <mouth_box_e> <mouth_box_n> <split_lon>

All closed .ldb polylines are treated as land (mainland and islands). Water is
the complement inside the land bounding box. The bay mouth is the shortest
segment between a land vertex west of ``split_lon`` and one east of it, both
inside the mouth search box, that crosses only water. The estuary is the
water piece that contains the interior point, after cutting along the mouth.
The output is GeoJSON in EPSG:4326, and areas are reported in EPSG:32723.
"""

from __future__ import annotations

import json
import sys

import shapely
from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, box, mapping
from shapely.ops import split, unary_union


def read_ldb(path: str) -> list[list[tuple[float, float]]]:
    lines = open(path, encoding="latin-1").read().splitlines()
    out, i = [], 0
    while i < len(lines):
        ln = lines[i].strip()
        if not ln or ln.startswith("*"):
            i += 1
            continue
        nrow = int(lines[i + 1].split()[0])
        pts = [tuple(map(float, lines[i + 2 + k].split()[:2])) for k in range(nrow)]
        out.append(pts)
        i += 2 + nrow
    return out


def main() -> None:
    ldb, out = sys.argv[1], sys.argv[2]
    ix, iy, w, s, e, n, split_lon = map(float, sys.argv[3:10])
    polys = [Polygon(p) for p in read_ldb(ldb) if len(p) >= 4]
    land = unary_union([p if p.is_valid else p.buffer(0) for p in polys])
    water = box(*land.bounds).difference(land)
    cand = [(x, y) for p in polys for x, y in p.exterior.coords if w <= x <= e and s <= y <= n]
    west = [c for c in cand if c[0] < split_lon]
    east = [c for c in cand if c[0] >= split_lon]
    best = None
    inner = water.buffer(1e-6)
    for a in west:
        for b in east:
            seg = LineString([a, b])
            if best is not None and seg.length >= best.length:
                continue
            if inner.contains(seg):
                best = seg
    if best is None:
        raise SystemExit("no water-only mouth segment found in the search box")
    a, b = best.coords
    ext = LineString([(a[0] - (b[0] - a[0]) * 1e-3, a[1] - (b[1] - a[1]) * 1e-3),
                      (b[0] + (b[0] - a[0]) * 1e-3, b[1] + (b[1] - a[1]) * 1e-3)])
    pieces = split(water, ext)
    bay = [g for g in pieces.geoms if g.contains(Point(ix, iy))]
    if len(bay) != 1:
        raise SystemExit(f"interior point falls in {len(bay)} pieces")
    estuary = bay[0]
    tr = Transformer.from_crs("EPSG:4326", "EPSG:32723", always_xy=True)

    def to_utm(g):  # type: ignore[no-untyped-def]
        return shapely.transform(g, lambda x, y: tr.transform(x, y), interleaved=False)

    area_km2 = to_utm(estuary).area / 1e6
    mouth_m = to_utm(best).length
    props = {
        "source_ldb": ldb.rsplit("/", 1)[-1],
        "mouth_lonlat": [list(a), list(b)],
        "mouth_width_m": round(mouth_m, 1),
        "area_km2_epsg32723": round(area_km2, 2),
        "n_holes": len(estuary.interiors),
    }
    feat = {"type": "FeatureCollection", "crs_note": "EPSG:4326",
            "features": [{"type": "Feature", "properties": props, "geometry": mapping(estuary)}]}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(feat, fh)
    print(json.dumps(props, indent=1))
    print("mouth segment WKT:", best.wkt)
    print("estuary bounds:", tuple(round(v, 4) for v in estuary.bounds))


if __name__ == "__main__":
    main()
