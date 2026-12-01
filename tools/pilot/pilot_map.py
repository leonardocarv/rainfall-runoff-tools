"""Case-specific QC figure for the Phase 2 pilot (Guanabara run terrain_pilot_v1).

Not part of the toolkit: the zoom windows and river names below are a visual
check of one case and are kept only to make the figure in
docs/audit/figures/phase2_pilot_v1_lowlands.png reproducible.
Usage: python tools/pilot/pilot_map.py OUT.png
"""

import csv
import json
import sys

import matplotlib
import numpy as np
import pyogrio
import rasterio

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pyproj import Transformer

P = "data/processed/terrain_pilot_v1/"
src = rasterio.open(P + "d8_accum_cells.tif")
acc = src.read(1) * 0.0009
T = src.transform
dem = rasterio.open(P + "dem_masked.tif").read(1)
fw = Transformer.from_crs("EPSG:4326", "EPSG:32723", always_xy=True)
names = [
    "Rio Macacu",
    "Rio Iguaçu",
    "Rio Caceribu",
    "Rio Guapimirim",
    "Rio Guapi-Macacu",
    "Canal de Sarapuí",
    "Rio Sarapuí",
    "Rio Guaxindiba",
    "Canal de Imunana",
    "Rio Guapiaçu",
    "Rio Estrela",
    "Rio Inhomirim",
    "Rio Saracuruna",
    "Rio Suruí",
    "Rio Meriti",
    "Rio São João de Meriti",
    "Canal do Cunha",
    "Rio Irajá",
    "Canal de Magé",
    "Rio Roncador",
    "Rio Iriri",
    "Rio Guaraí",
]
g = pyogrio.read_dataframe(
    "data/raw/ibge_bc25/rj_2018_edgv3.0/hid_trecho_drenagem_l.shp",
    bbox=(-43.40, -22.95, -42.85, -22.55),
).to_crs("EPSG:32723")
outs = list(csv.DictReader(open("configs/guanabara/outlets_delft3d.csv")))
summ = json.load(open(P + "pilot_summary.json"))


def panel(ax, lon0, lon1, lat0, lat1, title):
    x0, y0 = fw.transform(lon0, lat0)
    x1, y1 = fw.transform(lon1, lat1)
    c0, r1 = ~T * (x0, y0)
    c1, r0 = ~T * (x1, y1)
    r0, r1, c0, c1 = int(r0), int(r1), int(c0), int(c1)
    ext = (T * (c0, r1))[0], (T * (c1, r0))[0], (T * (c0, r1))[1], (T * (c1, r0))[1]
    d = dem[r0:r1, c0:c1]
    a = acc[r0:r1, c0:c1]
    ax.imshow(
        np.where(d == -9999, np.nan, np.clip(d, 0, 60)),
        cmap="Greys",
        extent=(ext[0], ext[1], ext[2], ext[3]),
        origin="upper",
    )
    ax.imshow(
        np.ma.masked_where(d != -9999, np.ones_like(d)),
        cmap="Blues",
        vmin=0,
        vmax=3,
        extent=(ext[0], ext[1], ext[2], ext[3]),
        origin="upper",
    )
    s = np.ma.masked_where(a < 2, np.log10(a))
    ax.imshow(
        s,
        cmap="autumn_r",
        extent=(ext[0], ext[1], ext[2], ext[3]),
        origin="upper",
        interpolation="nearest",
    )
    sub = g.cx[ext[0] : ext[1], ext[2] : ext[3]]
    sub[sub.nome.isin(names)].plot(ax=ax, color="cyan", lw=0.8)
    for o in outs:
        x, y = fw.transform(float(o["lon"]), float(o["lat"]))
        if ext[0] < x < ext[1] and ext[2] < y < ext[3]:
            ax.plot(x, y, "k^", ms=7)
            ax.annotate(
                o["outlet_id"],
                (x, y),
                fontsize=7,
                color="k",
                xytext=(3, 3),
                textcoords="offset points",
            )
    for o in summ["outlets"]:
        if "snapped_row" in o:
            x, y = T * (o["snapped_col"] + 0.5, o["snapped_row"] + 0.5)
            if ext[0] < x < ext[1] and ext[2] < y < ext[3]:
                ax.plot(x, y, "mo", ms=4)
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[2], ext[3])
    ax.set_title(title, fontsize=9)
    ax.set_xticks([])
    ax.set_yticks([])


fig, axs = plt.subplots(1, 2, figsize=(16, 8))
panel(
    axs[0],
    -43.32,
    -43.18,
    -22.83,
    -22.70,
    "Baixada: DEM streams (orange, >2 km2), BC25 named rivers (cyan), Delft cells (^), snapped (o)",
)
panel(axs[1], -43.10, -42.95, -22.76, -22.64, "Guapimirim / Macacu / Caceribu")
plt.tight_layout()
plt.savefig(sys.argv[1], dpi=110)
