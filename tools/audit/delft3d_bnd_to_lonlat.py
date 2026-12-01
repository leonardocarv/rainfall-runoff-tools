"""Audit helper: lon/lat of Delft3D-4 type-T boundary cells (mean of the surrounding .grd corners).

Usage: python -I delft3d_bnd_to_lonlat.py <grid.grd> <rivers.bnd>
"""
import sys, re, numpy as np
grd, bnd = sys.argv[1], sys.argv[2]
lines = open(grd, encoding="latin-1").read().splitlines()
i = 0
while lines[i].startswith("*") or "=" in lines[i].split("ETA")[0] and not lines[i].strip().startswith("ETA"):
    i += 1
mc, nc = map(int, lines[i].split()[:2]); i += 2
vals = []; 
for ln in lines[i:]:
    t = ln.split()
    if not t: continue
    if t[0].startswith("ETA"): t = t[2:]
    vals += [float(v) for v in t]
a = np.array(vals); assert a.size == 2*mc*nc, (a.size, mc, nc)
X = a[:mc*nc].reshape(nc, mc); Y = a[mc*nc:].reshape(nc, mc)   # [n-1, m-1]
mv = next((float(l.split("=")[1]) for l in lines if l.lower().startswith("missing value")), None)
miss = ((X == 0) & (Y == 0)) | ((X == mv) & (Y == mv) if mv is not None else False)
print("name,m,n,lon,lat,corners_used")
for ln in open(bnd, encoding="latin-1"):
    if ln.startswith("*") or not ln.strip(): continue
    name = ln[:20].strip(); t = ln[20:].split()
    if t[0] != "T": continue
    m, n = int(t[2]), int(t[3])
    cs = [(mm, nn) for mm in (m-1, m) for nn in (n-1, n) if 1 <= mm <= mc and 1 <= nn <= nc and not miss[nn-1, mm-1]]
    lon = np.mean([X[nn-1, mm-1] for mm, nn in cs]); lat = np.mean([Y[nn-1, mm-1] for mm, nn in cs])
    print(f"{name},{m},{n},{lon:.5f},{lat:.5f},{len(cs)}")
