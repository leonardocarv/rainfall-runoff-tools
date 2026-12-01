"""Case-specific QC figure for pilot run v2 (Guanabara): catchments, DEM streams, BC25 names.

Not part of the toolkit. Usage:
    python tools/pilot/pilot_map_v2.py OUT.png X0 X1 Y0 Y1 [RUN_NAME]
X/Y in EPSG:32723; RUN_NAME defaults to terrain_pilot_v2.
"""

import csv
import sys

import geopandas as gpd
import matplotlib
import numpy as np
import pyogrio
import rasterio

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from rasterio.plot import plotting_extent

P = f"data/processed/{sys.argv[6] if len(sys.argv) > 6 else 'terrain_pilot_v2'}/"
src = rasterio.open(P + "catchments_outlets.tif")
bas = src.read(1)
T = src.transform
ext = plotting_extent(src)
acc = rasterio.open(P + "d8_accum_cells.tif").read(1) * 0.0009
dem = rasterio.open(P + "dem_masked.tif").read(1)
x0, x1, y0, y1 = [float(v) for v in sys.argv[2:6]]
c0, r0 = ~T * (x0, y1)
c1, r1 = ~T * (x1, y0)
r0, r1, c0, c1 = int(r0), int(r1), int(c0), int(c1)
e = (T * (c0, 0))[0], (T * (c1, 0))[0], (T * (0, r1))[1], (T * (0, r0))[1]
fig, ax = plt.subplots(figsize=(14, 11))
b = bas[r0:r1, c0:c1].astype(float)
b[b == 0] = np.nan
ax.imshow(b % 20, cmap="tab20", alpha=0.45, extent=e, interpolation="nearest")
ax.imshow(
    np.ma.masked_where(dem[r0:r1, c0:c1] != -9999, np.ones_like(b)),
    cmap="Blues",
    vmin=0,
    vmax=2,
    extent=e,
)
a = acc[r0:r1, c0:c1]
ax.imshow(
    np.ma.masked_where(a < 5, np.log10(np.maximum(a, 1))),
    cmap="autumn_r",
    extent=e,
    interpolation="nearest",
)
g = pyogrio.read_dataframe(
    "data/raw/ibge_bc25/rj_2018_edgv3.0/hid_trecho_drenagem_l.shp",
    bbox=(-43.4, -22.95, -42.7, -22.5),
    columns=["nome"],
).to_crs("EPSG:32723")
key = [
    "Rio Macacu",
    "Rio Caceribu ou Cacerebu",
    "Rio Guaxindiba",
    "Rio do Alcântara",
    "Canal Imunana",
    "Rio Guapi",
    "Rio Guapimirim",
    "Rio Santo Aleixo ou Roncador",
    "Canal de Magé",
    "Rio Guapiaçú",
]
cols = dict(
    zip(
        key,
        ["red", "green", "purple", "pink", "magenta", "cyan", "blue", "black", "grey", "orange"],
        strict=True,
    )
)
for n, c in cols.items():
    s = g[g.nome == n]
    if len(s):
        s.plot(ax=ax, color=c, lw=1.3, label=n)
o = list(csv.DictReader(open("configs/guanabara/outlets_delft3d.csv")))
p = gpd.GeoSeries.from_xy(
    [float(r["lon"]) for r in o], [float(r["lat"]) for r in o], crs="EPSG:4326"
).to_crs("EPSG:32723")
for r, pt in zip(o, p, strict=True):
    ax.plot(pt.x, pt.y, "k^")
    ax.annotate(r["outlet_id"], (pt.x, pt.y), fontsize=8)
ax.set_xlim(x0, x1)
ax.set_ylim(y0, y1)
ax.legend(fontsize=7, loc="lower right")
ax.set_title(
    f"{P.split('/')[-2]}: catchments (colours), DEM streams >5 km2 (orange/red), "
    "BC25 names, Delft cells"
)
plt.tight_layout()
plt.savefig(sys.argv[1], dpi=85)
