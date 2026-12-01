"""Audit helper: lon/lat of Delft3D-4 type-T boundary cells.

Usage: python -I delft3d_bnd_to_lonlat.py <grid.grd> <rivers.bnd>

The water-level point (m, n) is the mean of its surrounding grid corners
(m-1..m, n-1..n), skipping corners equal to the grid's missing value. Format
rules follow deflt3d-operational docs/DELFT3D_CONVENTIONS.md (rdrgf.f90,
bndfil.f90): '*' comment lines, keyword records until "MC NC", one skipped
"0 0 0" record, then "ETA= n" rows for x and then for y.
"""

from __future__ import annotations

import sys

import numpy as np


def read_grd(path: str) -> tuple[np.ndarray, np.ndarray, float | None]:
    lines = [ln for ln in open(path, encoding="latin-1").read().splitlines()
             if not ln.startswith("*")]
    missing = None
    i = 0
    while "=" in lines[i]:
        key, value = (s.strip() for s in lines[i].split("=", 1))
        if key.lower() == "missing value":
            missing = float(value)
        i += 1
    mc, nc = (int(v) for v in lines[i].split()[:2])
    values: list[float] = []
    for ln in lines[i + 2 :]:
        tok = ln.split()
        if tok and tok[0].startswith("ETA"):
            tok = tok[2:]
        values.extend(float(v) for v in tok)
    a = np.asarray(values)
    if a.size != 2 * mc * nc:
        raise ValueError(f"expected {2 * mc * nc} coordinates, read {a.size}")
    return a[: mc * nc].reshape(nc, mc), a[mc * nc :].reshape(nc, mc), missing


def main(grd: str, bnd: str) -> None:
    x, y, missing = read_grd(grd)
    nc, mc = x.shape
    bad = (x == 0) & (y == 0)
    if missing is not None:
        bad |= (x == missing) & (y == missing)
    print("name,m,n,lon,lat,corners_used")
    for ln in open(bnd, encoding="latin-1"):
        if ln.startswith("*") or not ln.strip():
            continue
        name, tok = ln[:20].strip(), ln[20:].split()
        if tok[0] != "T":
            continue
        m, n = int(tok[2]), int(tok[3])
        corners = [(mm, nn) for mm in (m - 1, m) for nn in (n - 1, n)
                   if 1 <= mm <= mc and 1 <= nn <= nc and not bad[nn - 1, mm - 1]]
        lon = np.mean([x[nn - 1, mm - 1] for mm, nn in corners])
        lat = np.mean([y[nn - 1, mm - 1] for mm, nn in corners])
        print(f"{name},{m},{n},{lon:.5f},{lat:.5f},{len(corners)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
