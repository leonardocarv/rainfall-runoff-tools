"""Figures for the Phase 0–2 technical report (docs/report/report.tex).

Case-specific (Guanabara) presentation script, not part of the toolkit. It only
reads existing raw data and pilot outputs; it computes nothing that feeds the
model chain.

Usage (inside the project env):
    python tools/report/make_figures.py OUT_DIR
"""

from __future__ import annotations

import csv
import json
import os
import sys
import zipfile
from collections import deque
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
import numpy as np  # noqa: E402
import pyogrio  # noqa: E402
import rasterio  # noqa: E402
import shapely  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.colors import LightSource, LinearSegmentedColormap, ListedColormap  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from pyproj import Transformer  # noqa: E402
from rasterio.features import rasterize, shapes  # noqa: E402
from rasterio.warp import Resampling, reproject  # noqa: E402
from shapely.geometry import mapping, shape  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "pilot"))
import terrain_pilot as tp  # noqa: E402

PROC = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"
CFG = ROOT / "configs" / "guanabara"
CRS = "EPSG:32723"
CELL_KM2 = 0.0009
DPI = 300

# palette (dataviz reference instance, light mode)
SLOT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK = "#191919"
INK2 = "#666666"
GRID = "#d9d9d9"
WATER = "#dce8f3"
WATER_EDGE = "#9bb7d1"
NEUTRAL = "#bdbdbd"
SEQ_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

plt.rcParams.update(
    {
        "font.family": "Nimbus Sans",
        "font.size": 8,
        "axes.edgecolor": INK2,
        "axes.labelcolor": INK,
        "axes.linewidth": 0.6,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "xtick.major.width": 0.5,
        "ytick.major.width": 0.5,
        "legend.frameon": False,
        "savefig.dpi": DPI,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.02,
        "pdf.fonttype": 42,
    }
)

# outlet colour follows the entity (fixed across all figures)
COLOR = {
    "rio_guapi_macacu": SLOT[0],
    "rio_caceribu": SLOT[1],
    "rio_iguacu": SLOT[2],
    "rio_estrela": SLOT[3],
    "rio_sao_joao_meriti": SLOT[4],
    "rio_sarapui": SLOT[5],
    "rio_guaxindiba": SLOT[6],
    "rio_rocandor": SLOT[7],
}

D8 = tp.D8


# ----------------------------------------------------------------------------- data
class Ctx:
    def __init__(self) -> None:
        self._c: dict[str, Any] = {}
        with open(CFG / "outlets_delft3d.csv", newline="", encoding="utf-8") as fh:
            self.outlets = list(csv.DictReader(fh))
        self.ids = [o["outlet_id"] for o in self.outlets]
        self.num = {k: i + 1 for i, k in enumerate(self.ids)}
        fw = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
        self.oxy = {
            o["outlet_id"]: fw.transform(float(o["lon"]), float(o["lat"])) for o in self.outlets
        }

    def raster(self, run: str, name: str) -> np.ndarray:
        key = f"{run}/{name}"
        if key not in self._c:
            with rasterio.open(PROC / run / f"{name}.tif") as src:
                self._c[key] = src.read(1)
                self._c["transform"] = src.transform
                self._c["shape"] = src.shape
        return self._c[key]

    @property
    def transform(self) -> Any:
        self.raster("terrain_pilot_v3_b10", "dem_derived")
        return self._c["transform"]

    @property
    def extent_full(self) -> tuple[float, float, float, float]:
        t = self.transform
        h, w = self._c["shape"]
        return (t.c, t.c + w * t.a, t.f + h * t.e, t.f)

    def summary(self, run: str) -> dict[str, Any]:
        key = f"summary/{run}"
        if key not in self._c:
            self._c[key] = json.loads((PROC / run / "pilot_summary.json").read_text("utf-8"))
        return self._c[key]

    def hillshade(self) -> np.ndarray:
        if "hs" not in self._c:
            dem = self.raster("terrain_pilot_v3_b10", "dem_derived").astype(float)
            z = np.where(dem == tp.NODATA, np.nan, dem)
            zf = np.where(np.isnan(z), 0, z)
            ls = LightSource(azdeg=315, altdeg=35)
            hs = ls.hillshade(zf, vert_exag=2.0, dx=30, dy=30)
            self._c["hs"] = np.where(np.isnan(z), np.nan, hs)
            self._c["z"] = z
        return self._c["hs"]

    def elevation(self) -> np.ndarray:
        self.hillshade()
        return self._c["z"]

    def estuary(self) -> tuple[Any, np.ndarray]:
        if "est" not in self._c:
            geom, _ = tp.estuary_mask_geom(CFG / "estuary_delft3d_ldb.geojson", CRS, 100.0)
            t = self.transform
            est = rasterize(
                [(mapping(geom), 1)], out_shape=self._c["shape"], transform=t, dtype="uint8"
            ).astype(bool)
            self._c["est"] = (geom, est)
        return self._c["est"]

    def full_polygon(self) -> Any:
        if "poly" not in self._c:
            gj = json.loads((CFG / "estuary_delft3d_ldb.geojson").read_text("utf-8"))
            g = shape(gj["features"][0]["geometry"])
            fw = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
            self._c["poly"] = shapely.transform(
                g, lambda x, y: fw.transform(x, y), interleaved=False
            )
        return self._c["poly"]

    def bay_basin(self) -> Any:
        if "basin" not in self._c:
            bd = self.raster("terrain_pilot_v3_b10", "basins_by_destination")
            m = (bd == tp.DEST_ESTUARY).astype("uint8")
            polys = [shape(g) for g, v in shapes(m, mask=m.astype(bool), transform=self.transform)]
            self._c["basin"] = shapely.union_all(polys)
        return self._c["basin"]

    def bc25(self) -> Any:
        if "bc25" not in self._c:
            x0, x1, y0, y1 = self.extent_full
            inv = Transformer.from_crs(CRS, "EPSG:4674", always_xy=True)
            xs, ys = inv.transform([x0, x1], [y0, y1])
            g = pyogrio.read_dataframe(
                RAW / "ibge_bc25/rj_2018_edgv3.0/hid_trecho_drenagem_l.shp",
                bbox=(xs[0], ys[0], xs[1], ys[1]),
                columns=["nome", "regime"],
            ).to_crs(CRS)
            self._c["bc25"] = g
        return self._c["bc25"]

    def catchment_labels(self, run: str) -> np.ndarray:
        """Per-outlet label raster (1..14 in inventory order), with shared mouths
        split spatially at the tributary's own-river outlet."""
        key = f"lab/{run}"
        if key in self._c:
            return self._c[key]
        bas = self.raster(run, "catchments_outlets")
        s = self.summary(run)
        lab = np.zeros(bas.shape, np.int16)
        if "group_id" not in s["outlets"][0]:
            for o in s["outlets"]:
                lab[bas == o["id"]] = self.num[o["outlet_id"]]
            self._c[key] = lab
            return lab
        groups: dict[int, list[dict[str, Any]]] = {}
        for o in s["outlets"]:
            groups.setdefault(o["group_id"], []).append(o)
        ptr = self.raster(run, "d8_pointer")
        acc = self.raster(run, "d8_accum_cells")
        g25 = self.bc25()
        for gid, members in groups.items():
            region = bas == gid
            if len(members) == 1:
                lab[region] = self.num[members[0]["outlet_id"]]
                continue
            main = [m for m in members if m.get("split") == "main_stem_remainder"]
            lab[region] = self.num[(main or members)[0]["outlet_id"]]
            for m in members:
                if m.get("split") != "tributary_own_area":
                    continue
                geoms = g25.geometry[g25["nome"].isin(m["bc25_names"])]
                cells = (
                    rasterize(
                        [(mapping(x), 1) for x in geoms],
                        out_shape=bas.shape,
                        transform=self.transform,
                        dtype="uint8",
                    ).astype(bool)
                    & region
                )
                if not cells.any():
                    continue
                rr, cc = np.unravel_index(np.argmax(np.where(cells, acc, -1)), acc.shape)
                lab[upstream(ptr, int(rr), int(cc))] = self.num[m["outlet_id"]]
        self._c[key] = lab
        return lab


def upstream(ptr: np.ndarray, r0: int, c0: int) -> np.ndarray:
    """Cells draining to (r0, c0) through the D8 pointer (WhiteboxTools codes)."""
    nr, nc = ptr.shape
    out = np.zeros(ptr.shape, bool)
    out[r0, c0] = True
    q = deque([(r0, c0)])
    inflow = {code: (-dr, -dc) for code, (dr, dc) in D8.items()}
    while q:
        r, c = q.popleft()
        for code, (dr, dc) in inflow.items():
            rr, cc = r + dr, c + dc
            if 0 <= rr < nr and 0 <= cc < nc and not out[rr, cc] and ptr[rr, cc] == code:
                out[rr, cc] = True
                q.append((rr, cc))
    return out


# --------------------------------------------------------------------------- helpers
TERRAIN = LinearSegmentedColormap.from_list(
    "muted_terrain",
    [
        (0.00, "#d9e6cf"),
        (0.04, "#c8dcb6"),
        (0.15, "#dfe0b4"),
        (0.35, "#d8c497"),
        (0.60, "#bf9d77"),
        (0.82, "#9f8370"),
        (1.00, "#efe9e4"),
    ],
)

NAMES = {
    "canal_cunha": "Canal do Cunha",
    "rio_iraja": "Irajá",
    "rio_sao_joao_meriti": "São João de Meriti",
    "rio_sarapui": "Sarapuí",
    "rio_iguacu": "Iguaçu",
    "rio_estrela": "Estrela",
    "rio_surui": "Suruí",
    "rio_iriri": "Iriri",
    "rio_rocandor": "Roncador",
    "canal_de_mage": "Canal de Magé",
    "rio_guapi_macacu": "Guapi-Macacu",
    "rio_guarai": "Guaraí",
    "rio_caceribu": "Caceribu",
    "rio_guaxindiba": "Guaxindiba",
}


def window(
    ctx: Ctx, x0: float, x1: float, y0: float, y1: float
) -> tuple[slice, slice, list[float]]:
    t = ctx.transform
    c0 = max(int((x0 - t.c) / t.a), 0)
    c1 = int((x1 - t.c) / t.a)
    r0 = max(int((y1 - t.f) / t.e), 0)
    r1 = int((y0 - t.f) / t.e)
    ext = [t.c + c0 * t.a, t.c + c1 * t.a, t.f + r1 * t.e, t.f + r0 * t.e]
    return slice(r0, r1), slice(c0, c1), ext


def basemap(ax: Any, ctx: Ctx, rs: slice, cs: slice, ext: list[float], tint: bool = True) -> None:
    hs = ctx.hillshade()[rs, cs]
    z = ctx.elevation()[rs, cs]
    ax.set_facecolor(WATER)
    if tint:
        rgb = TERRAIN(np.clip(z / 1800.0, 0, 1))[..., :3]
        shade = 0.55 + 0.45 * np.nan_to_num(hs, nan=1.0)[..., None]
        img = np.clip(rgb * shade, 0, 1)
        alpha = (~np.isnan(z)).astype(float)
        ax.imshow(np.dstack([img, alpha]), extent=ext, interpolation="bilinear", zorder=0)
    else:
        ax.imshow(hs, cmap="Greys_r", vmin=-0.2, vmax=1.15, extent=ext, interpolation="bilinear")
    _, est = ctx.estuary()
    e = est[rs, cs]
    ax.imshow(
        np.ma.masked_where(~e, np.ones_like(e, float)),
        cmap=ListedColormap([WATER]),
        extent=ext,
        interpolation="nearest",
        zorder=1,
    )
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[2], ext[3])
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_edgecolor(INK2)
        s.set_linewidth(0.5)


def plot_geom(ax: Any, geom: Any, **kw: Any) -> None:
    polys = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    for p in polys:
        if p.geom_type != "Polygon":
            continue
        for ring in [p.exterior, *p.interiors]:
            x, y = ring.xy
            ax.plot(x, y, **kw)


def scalebar(ax: Any, km: float, loc: str = "lr", color: str = INK) -> None:
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    w, h = x1 - x0, y1 - y0
    L = km * 1000
    if loc == "lr":
        xs, ys = x1 - 0.05 * w - L, y0 + 0.05 * h
    else:
        xs, ys = x0 + 0.05 * w, y0 + 0.05 * h
    ax.add_patch(Rectangle((xs, ys), L / 2, 0.008 * h, color=color, lw=0, zorder=20))
    ax.add_patch(
        Rectangle(
            (xs + L / 2, ys),
            L / 2,
            0.008 * h,
            facecolor="white",
            edgecolor=color,
            lw=0.5,
            zorder=20,
        )
    )
    ax.text(
        xs + L / 2,
        ys + 0.018 * h,
        f"{km:g} km",
        ha="center",
        va="bottom",
        fontsize=6.5,
        color=color,
        zorder=20,
    )


def north(ax: Any, color: str = INK) -> None:
    ax.annotate(
        "N",
        xy=(0.955, 0.93),
        xytext=(0.955, 0.86),
        xycoords="axes fraction",
        ha="center",
        va="center",
        fontsize=7,
        color=color,
        fontweight="bold",
        arrowprops=dict(arrowstyle="-|>", color=color, lw=0.8),
    )


def panel(ax: Any, letter: str, dark: bool = False) -> None:
    ax.text(
        0.02,
        0.975,
        letter,
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=9,
        fontweight="bold",
        color="white" if dark else INK,
        bbox=dict(
            boxstyle="round,pad=0.2", fc=(0, 0, 0, 0.35) if dark else (1, 1, 1, 0.8), ec="none"
        ),
    )


def outlet_marks(
    ax: Any,
    ctx: Ctx,
    ids: list[str] | None = None,
    label: bool = True,
    size: float = 22,
    fs: float = 6.0,
) -> None:
    for k in ids or ctx.ids:
        x, y = ctx.oxy[k]
        ax.scatter(x, y, s=size, marker="o", facecolor="white", edgecolor=INK, lw=0.8, zorder=30)
        if label:
            ax.text(
                x,
                y,
                str(ctx.num[k]),
                ha="center",
                va="center",
                fontsize=fs * 0.75,
                color=INK,
                zorder=31,
                fontweight="bold",
                clip_on=True,
            )


def catch_rgba(ctx: Ctx, lab: np.ndarray, alpha: float = 0.62) -> np.ndarray:
    rgba = np.zeros((*lab.shape, 4))
    for k in ctx.ids:
        col = COLOR.get(k, NEUTRAL)
        m = lab == ctx.num[k]
        rgba[m] = (*matplotlib.colors.to_rgb(col), alpha)
    return rgba


def label_edges(lab: np.ndarray) -> np.ndarray:
    e = np.zeros(lab.shape, bool)
    e[:-1] |= lab[:-1] != lab[1:]
    e[:, :-1] |= lab[:, :-1] != lab[:, 1:]
    return e & ((lab > 0) | np.roll(lab > 0, 1, 0) | np.roll(lab > 0, 1, 1))


def catchment_layer(
    ax: Any, ctx: Ctx, lab: np.ndarray, rs: slice, cs: slice, ext: list[float], alpha: float = 0.62
) -> None:
    sub = lab[rs, cs]
    ax.imshow(catch_rgba(ctx, sub, alpha), extent=ext, interpolation="nearest", zorder=2)
    edges = label_edges(sub)
    ax.imshow(
        np.ma.masked_where(~edges, np.ones(sub.shape)),
        cmap=ListedColormap(["white"]),
        extent=ext,
        interpolation="nearest",
        zorder=3,
        alpha=0.95,
    )


def basin_extent(ctx: Ctx, margin: float = 4000) -> tuple[float, float, float, float]:
    b = ctx.bay_basin().bounds
    return b[0] - margin, b[2] + margin, b[1] - margin, b[3] + margin


def save(fig: Any, out: Path, name: str) -> None:
    fig.savefig(out / name)
    plt.close(fig)
    print("wrote", name)


# --------------------------------------------------------------------------- figures
def fig_study_area(ctx: Ctx, out: Path) -> None:
    x0, x1, y0, y1 = basin_extent(ctx, 6000)
    rs, cs, ext = window(ctx, x0, x1, y0, y1)
    fig, ax = plt.subplots(figsize=(7.0, 5.2))
    basemap(ax, ctx, rs, cs, ext)
    plot_geom(ax, ctx.bay_basin(), color=INK, lw=0.9, zorder=5)
    plot_geom(ax, ctx.full_polygon(), color=WATER_EDGE, lw=0.4, zorder=4)
    outlet_marks(ax, ctx, size=34, fs=7)
    # graticule ticks in degrees
    inv = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
    fw = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    ym = (ext[2] + ext[3]) / 2
    lons = np.arange(-43.8, -42.3, 0.2)
    xt = [fw.transform(lo, inv.transform((ext[0] + ext[1]) / 2, ym)[1])[0] for lo in lons]
    keep = [(x, lo) for x, lo in zip(xt, lons, strict=True) if ext[0] < x < ext[1]]
    ax.set_xticks([k[0] for k in keep], [f"{-k[1]:.1f}°W" for k in keep], fontsize=6.5)
    xm = (ext[0] + ext[1]) / 2
    lats = np.arange(-23.1, -22.1, 0.2)
    yt = [fw.transform(inv.transform(xm, ym)[0], la)[1] for la in lats]
    keepy = [(y, la) for y, la in zip(yt, lats, strict=True) if ext[2] < y < ext[3]]
    ax.set_yticks([k[0] for k in keepy], [f"{-k[1]:.1f}°S" for k in keepy], fontsize=6.5)
    ax.tick_params(length=2)
    scalebar(ax, 20)
    north(ax)
    # elevation colourbar
    sm = plt.cm.ScalarMappable(cmap=TERRAIN, norm=plt.Normalize(0, 1800))
    cb = fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.015)
    cb.set_label("m", fontsize=7, rotation=0, labelpad=6)
    cb.outline.set_linewidth(0.4)
    cb.ax.tick_params(labelsize=6, length=2)
    save(fig, out, "fig01_study_area.png")


def fig_data_sources(ctx: Ctx, out: Path) -> None:
    x0, x1, y0, y1 = basin_extent(ctx, 6000)
    rs, cs, ext = window(ctx, x0, x1, y0, y1)
    fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.45), gridspec_kw=dict(wspace=0.04))
    # (a) ANADEM tile footprints
    ax = axs[0]
    basemap(ax, ctx, rs, cs, ext)
    m = json.loads((RAW / "anadem_v1/23K_subset_guanabara_basin/fetch_manifest.json").read_text())
    psx, psy = m["pixel_scale_deg"]
    ox, oy = m["origin_lonlat_upper_left"]
    fw = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    for t in m["tiles"]:
        lo0 = ox + t["col"] * 512 * psx
        la1 = oy - t["row"] * 512 * psy
        xs, ys = fw.transform(
            [lo0, lo0 + 512 * psx, lo0 + 512 * psx, lo0, lo0],
            [la1, la1, la1 - 512 * psy, la1 - 512 * psy, la1],
        )
        ax.plot(xs, ys, color=SLOT[0], lw=0.35, alpha=0.9, zorder=6)
    plot_geom(ax, ctx.bay_basin(), color=INK, lw=0.6, zorder=5)
    panel(ax, "a")
    # (b) BC25 network, burned rivers emphasised
    ax = axs[1]
    basemap(ax, ctx, rs, cs, ext, tint=False)
    ax.images[0].set_alpha(0.35)
    g = ctx.bc25()
    burn = [
        ln.strip()
        for ln in (CFG / "burn_rivers_bc25_v3.txt").read_text("utf-8").splitlines()
        if ln.strip() and not ln.startswith("#")
    ]
    allseg = [
        np.asarray(geom.coords)
        for geom in g.geometry.explode(index_parts=False)
        if geom is not None
    ]
    ax.add_collection(
        LineCollection(allseg, colors=SEQ_BLUE[3], linewidths=0.12, alpha=0.7, zorder=4)
    )
    b = g[g["nome"].isin(burn)].geometry.explode(index_parts=False)
    ax.add_collection(
        LineCollection(
            [np.asarray(x.coords) for x in b], colors=SEQ_BLUE[6], linewidths=0.9, zorder=6
        )
    )
    plot_geom(ax, ctx.bay_basin(), color=INK, lw=0.6, zorder=5)
    panel(ax, "b")
    # (c) ERA5 January 2024 total precipitation
    ax = axs[2]
    basemap(ax, ctx, rs, cs, ext, tint=False)
    ax.images[0].set_alpha(0.5)
    lat, lon, tot, _, _ = era5_totals()
    dl = 0.25
    LO, LA = np.meshgrid(
        np.r_[lon - dl / 2, lon[-1] + dl / 2], np.r_[lat + dl / 2, lat[-1] - dl / 2]
    )
    X, Y = fw.transform(LO, LA)
    cmap = LinearSegmentedColormap.from_list("seq", SEQ_BLUE)
    pc = ax.pcolormesh(
        X, Y, tot, cmap=cmap, alpha=0.72, edgecolors="white", linewidth=0.3, zorder=3
    )
    plot_geom(ax, ctx.bay_basin(), color=INK, lw=0.6, zorder=5)
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[2], ext[3])
    cax = ax.inset_axes([0.62, 0.07, 0.33, 0.035])
    cb = fig.colorbar(pc, cax=cax, orientation="horizontal")
    cb.set_label("mm", fontsize=6, labelpad=1)
    cb.ax.tick_params(labelsize=5.5, length=1.5, pad=1)
    cb.outline.set_linewidth(0.3)
    panel(ax, "c")
    for a in axs:
        a.set_aspect("equal")
    scalebar(axs[0], 20, loc="ll")
    save(fig, out, "fig02_data_sources.png")


_ERA5: dict[str, Any] = {}


def era5_totals() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    if not _ERA5:
        import xarray as xr

        ds = xr.open_dataset(
            RAW / "era5/era5_tp_202401_m22.0_m44.0_m23.25_m42.5.grib",
            engine="cfgrib",
            backend_kwargs={"indexpath": ""},
        )
        tp_ = ds["tp"]
        vt = ds["valid_time"].values.ravel()
        arr = tp_.values.reshape(-1, tp_.shape[-2], tp_.shape[-1]) * 1000.0  # m -> mm (1 h window)
        # 1 h windows ending 2024-01-01T00 ... 2024-01-31T23 (all present in the sample;
        # the window ending 2024-02-01T00 was not requested and is not shown)
        ok = (vt >= np.datetime64("2024-01-01T00:00")) & (vt <= np.datetime64("2024-01-31T23:00"))
        order = np.argsort(vt[ok])
        arr = arr[ok][order]
        vt = vt[ok][order]
        _ERA5.update(lat=ds["latitude"].values, lon=ds["longitude"].values, hourly=arr, vt=vt)
        if np.isnan(arr).any():
            raise SystemExit("unexpected missing ERA5 values in the plotted window")
        _ERA5["tot"] = arr.sum(axis=0)
    return _ERA5["lat"], _ERA5["lon"], _ERA5["tot"], _ERA5["hourly"], _ERA5["vt"]


def fig_era5_series(ctx: Ctx, out: Path) -> None:
    _, _, _, hourly, vt = era5_totals()
    mean = hourly.mean(axis=(1, 2))
    cum = np.cumsum(mean)
    t_end = vt.astype("datetime64[m]")
    fig, axs = plt.subplots(
        2, 1, figsize=(7.0, 2.9), sharex=True, gridspec_kw=dict(height_ratios=[1.5, 1], hspace=0.08)
    )
    ax = axs[0]
    ax.bar(
        t_end - np.timedelta64(30, "m"), mean, width=np.timedelta64(52, "m"), color=SLOT[0], lw=0
    )
    ax.set_ylabel("mm h$^{-1}$")
    ax = axs[1]
    ax.plot(t_end, cum, color=SLOT[0], lw=1.6)
    ax.fill_between(t_end, 0, cum, color=SLOT[0], alpha=0.12, lw=0)
    ax.set_ylabel("mm")
    for a in axs:
        a.spines[["top", "right"]].set_visible(False)
        a.grid(axis="y", color=GRID, lw=0.5)
        a.set_axisbelow(True)
        a.tick_params(labelsize=7, length=2)
    axs[1].set_xlim(np.datetime64("2023-12-31T23:00"), np.datetime64("2024-02-01"))
    import matplotlib.dates as mdates

    axs[1].xaxis.set_major_locator(mdates.DayLocator(bymonthday=[1, 8, 15, 22, 29]))
    axs[1].xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    panel(axs[0], "a")
    panel(axs[1], "b")
    save(fig, out, "fig04_era5_series.pdf")


def fig_dem_comparison(ctx: Ctx, out: Path) -> None:
    z = RAW / "ibge_rj25/mde_27452ne_v2/mde_27452ne_v2.zip"
    with zipfile.ZipFile(z) as zf:
        tif = [n for n in zf.namelist() if n.lower().endswith(".tif")][0]
    with rasterio.open(f"/vsizip/{z}/{tif}") as src:
        rj = src.read(1).astype(float)
        if src.nodata is not None:
            rj[rj == src.nodata] = np.nan
        rt, rcrs = src.transform, src.crs
    with rasterio.open(PROC / "terrain_pilot_v3_b10/dem_native_wgs84.tif") as src:
        an = np.full(rj.shape, np.nan)
        reproject(
            src.read(1),
            an,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=tp.NODATA,
            dst_transform=rt,
            dst_crs=rcrs,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
    d = rj - an
    fig = plt.figure(figsize=(7.0, 2.7))
    gs = fig.add_gridspec(1, 3, width_ratios=[1, 1, 1.05], wspace=0.08)
    ext = [rt.c, rt.c + rj.shape[1] * rt.a, rt.f + rj.shape[0] * rt.e, rt.f]
    ls = LightSource(azdeg=315, altdeg=35)
    for i, (arr, letter) in enumerate(((rj, "a"), (an, "b"))):
        ax = fig.add_subplot(gs[i])
        hs = ls.hillshade(np.nan_to_num(arr), vert_exag=2, dx=abs(rt.a), dy=abs(rt.e))
        rgb = TERRAIN(np.clip(arr / 1800, 0, 1))[..., :3] * (0.55 + 0.45 * hs[..., None])
        ax.imshow(np.clip(rgb, 0, 1), extent=ext, interpolation="bilinear")
        ax.set_xticks([])
        ax.set_yticks([])
        panel(ax, letter)
        if i == 0:
            scalebar(ax, 5, loc="ll", color="white")
    ax = fig.add_subplot(gs[2])
    ok = np.isfinite(d) & np.isfinite(an)
    hb = ax.hexbin(
        an[ok],
        d[ok],
        gridsize=70,
        bins="log",
        cmap=LinearSegmentedColormap.from_list("s", ["#f2f6fb", *SEQ_BLUE[1:]]),
        mincnt=1,
        linewidths=0,
        extent=(0, 2000, -40, 60),
    )
    edges = np.arange(0, 2001, 100)
    idx = np.digitize(an[ok], edges)
    med = [
        np.median(d[ok][idx == k]) if (idx == k).sum() > 50 else np.nan
        for k in range(1, len(edges))
    ]
    ax.plot(edges[:-1] + 50, med, color=SLOT[1], lw=1.4)
    ax.axhline(0, color=INK2, lw=0.6, ls=(0, (3, 2)))
    ax.set_xlim(0, 2000)
    ax.set_ylim(-40, 60)
    ax.set_xlabel("ANADEM (m)")
    ax.set_ylabel("RJ25 − ANADEM (m)")
    ax.yaxis.set_label_position("right")
    ax.yaxis.tick_right()
    ax.tick_params(labelsize=6.5, length=2)
    ax.spines[["top", "left"]].set_visible(False)
    panel(ax, "c")
    _ = hb
    save(fig, out, "fig03_dem_comparison.png")


def fig_estuary_mask(ctx: Ctx, out: Path) -> None:
    poly = ctx.full_polygon()
    geom, _ = ctx.estuary()
    removed = poly.difference(geom)
    b = poly.bounds
    fig, axs = plt.subplots(
        1, 3, figsize=(7.2, 3.0), gridspec_kw=dict(width_ratios=[1.35, 1, 1], wspace=0.05)
    )
    zooms = [(672000, 684000, 7477000, 7489000), (697500, 709500, 7480000, 7492000)]
    for i, ax in enumerate(axs):
        if i == 0:
            x0, x1, y0, y1 = b[0] - 2500, max(b[2], zooms[1][1]) + 1500, b[1] - 2500, b[3] + 2500
        else:
            x0, x1, y0, y1 = zooms[i - 1]
        rs, cs, ext = window(ctx, x0, x1, y0, y1)
        basemap(ax, ctx, rs, cs, ext)
        for p in geom.geoms if hasattr(geom, "geoms") else [geom]:
            ax.fill(*p.exterior.xy, color=WATER, ec=WATER_EDGE, lw=0.4, zorder=2)
            for h in p.interiors:
                ax.fill(*h.xy, color="#e7e4d8", ec=WATER_EDGE, lw=0.3, zorder=2)
        for p in removed.geoms if hasattr(removed, "geoms") else [removed]:
            if p.geom_type == "Polygon":
                ax.fill(*p.exterior.xy, color=SLOT[7], lw=0, zorder=3)
        outlet_marks(ax, ctx, size=20 if i == 0 else 34, fs=6 if i == 0 else 7)
        panel(ax, "abc"[i])
        if i == 0:
            for z in zooms:
                ax.add_patch(
                    Rectangle(
                        (z[0], z[2]),
                        z[1] - z[0],
                        z[3] - z[2],
                        fill=False,
                        ec=INK,
                        lw=0.6,
                        zorder=25,
                    )
                )
            scalebar(ax, 10)
        else:
            scalebar(ax, 2)
    save(fig, out, "fig06_estuary_mask.png")


def _maxabs(d: np.ndarray, size: int) -> np.ndarray:
    """Widen sparse signed changes for display: keep the larger-magnitude value."""
    from scipy.ndimage import maximum_filter, minimum_filter

    z = np.nan_to_num(d, nan=0.0)
    mx = maximum_filter(z, size=size)
    mn = minimum_filter(z, size=size)
    out = np.where(mx >= -mn, mx, mn)
    return np.where(out == 0, np.nan, out)


def fig_conditioning(ctx: Ctx, out: Path) -> None:
    run = "terrain_pilot_v3_b10"
    cond = ctx.raster(run, "dem_conditioned").astype(float)
    masked = ctx.raster(run, "dem_masked").astype(float)
    derived = ctx.raster(run, "dem_derived").astype(float)
    nod = (cond == tp.NODATA) | (masked == tp.NODATA)
    d_cond = np.where(nod, np.nan, cond - masked)
    d_burn = np.where(nod | (derived == tp.NODATA), np.nan, masked - derived)
    x0, x1, y0, y1 = basin_extent(ctx, 3000)
    zooms = (668000, 692000, 7480000, 7500000)
    fig, axs = plt.subplots(
        1, 2, figsize=(7.2, 3.3), gridspec_kw=dict(width_ratios=[1.45, 1], wspace=0.04)
    )
    div = LinearSegmentedColormap.from_list(
        "div", ["#0e3d7e", "#2370cd", "#84b9f3", "#efefef", "#f4a3a3", "#ec4647", "#9e1b1c"]
    )
    norm = matplotlib.colors.SymLogNorm(linthresh=0.5, vmin=-20, vmax=20, base=10)
    for i, ax in enumerate(axs):
        if i == 0:
            rs, cs, ext = window(ctx, x0, x1, y0, y1)
        else:
            rs, cs, ext = window(ctx, *zooms)
        basemap(ax, ctx, rs, cs, ext, tint=False)
        ax.images[0].set_alpha(0.55)
        dd = d_cond[rs, cs].copy()
        dd[np.abs(dd) < 0.05] = np.nan
        dd = _maxabs(dd, 5 if i == 0 else 2)
        im = ax.imshow(dd, cmap=div, norm=norm, extent=ext, interpolation="nearest", zorder=3)
        if i == 1:
            burn = d_burn[rs, cs]
            ax.imshow(
                np.ma.masked_where(~(burn < -0.5), np.ones(burn.shape)),
                cmap=ListedColormap([INK]),
                extent=ext,
                interpolation="nearest",
                zorder=4,
                alpha=0.8,
            )
        plot_geom(ax, ctx.bay_basin(), color=INK, lw=0.5, zorder=5)
        ax.set_xlim(ext[0], ext[1])
        ax.set_ylim(ext[2], ext[3])
        panel(ax, "ab"[i])
        if i == 0:
            ax.add_patch(
                Rectangle(
                    (zooms[0], zooms[2]),
                    zooms[1] - zooms[0],
                    zooms[3] - zooms[2],
                    fill=False,
                    ec=INK,
                    lw=0.7,
                    zorder=25,
                )
            )
            scalebar(ax, 20)
        else:
            scalebar(ax, 5)
    cax = axs[1].inset_axes([1.03, 0.1, 0.035, 0.8])
    cb = fig.colorbar(im, cax=cax, ticks=[-20, -5, -1, 0, 1, 5, 20])
    cb.ax.set_yticklabels(["−20", "−5", "−1", "0", "1", "5", "20"])
    cb.set_label("Δz (m)", fontsize=7)
    cb.ax.tick_params(labelsize=6, length=2)
    cb.outline.set_linewidth(0.3)
    save(fig, out, "fig07_conditioning.png")
    inb = ctx.raster(run, "basins_by_destination") == tp.DEST_ESTUARY
    dc = d_cond[inb]
    br = -dc[dc < -0.05]
    fl = dc[dc > 0.05]
    st = {
        "scope": "cells draining to the estuary (run v3, 10 m)",
        "breach_cells": int(br.size),
        "fill_cells": int(fl.size),
        "breach_p50_m": float(np.median(br)),
        "breach_p99_m": float(np.percentile(br, 99)),
        "breach_max_m": float(br.max()),
        "breach_gt10m_cells": int((br > 10).sum()),
        "fill_p50_m": float(np.median(fl)),
        "fill_p99_m": float(np.percentile(fl, 99)),
        "fill_max_m": float(fl.max()),
    }
    (out / "conditioning_stats.json").write_text(json.dumps(st, indent=1))


def fig_accumulation(ctx: Ctx, out: Path) -> None:
    acc = ctx.raster("terrain_pilot_v3_b10", "d8_accum_cells") * CELL_KM2
    x0, x1, y0, y1 = basin_extent(ctx, 3000)
    rs, cs, ext = window(ctx, x0, x1, y0, y1)
    fig, ax = plt.subplots(figsize=(7.0, 5.0))
    bg = "#0b1420"
    ax.set_facecolor(bg)
    hs = ctx.hillshade()[rs, cs]
    ax.imshow(
        hs,
        cmap=LinearSegmentedColormap.from_list("d", ["#0b1420", "#2a3443"]),
        extent=ext,
        interpolation="bilinear",
    )
    _, est = ctx.estuary()
    ax.imshow(
        np.ma.masked_where(~est[rs, cs], np.ones(hs.shape)),
        cmap=ListedColormap(["#16283d"]),
        extent=ext,
        interpolation="nearest",
    )
    a = acc[rs, cs]
    la = np.log10(np.maximum(a, 1e-6))
    cmap = LinearSegmentedColormap.from_list(
        "glow", ["#1d4f8f", "#2f86e0", "#6fc0ff", "#c7ecff", "#ffffff"]
    )
    from scipy.ndimage import maximum_filter

    base = np.where(a >= 0.25, la, -np.inf)
    w1 = maximum_filter(np.where(a >= 20, la, -np.inf), size=3)
    w2 = maximum_filter(np.where(a >= 300, la, -np.inf), size=5)
    lw = np.maximum(base, np.maximum(w1, w2))
    show = np.ma.masked_where(~np.isfinite(lw), lw)
    ax.imshow(
        show,
        cmap=cmap,
        vmin=np.log10(0.25),
        vmax=np.log10(1500),
        extent=ext,
        interpolation="nearest",
    )
    plot_geom(ax, ctx.bay_basin(), color="#8aa0b8", lw=0.5)
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[2], ext[3])
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    scalebar(ax, 20, color="#c9d4e0")
    north(ax, color="#c9d4e0")
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(np.log10(0.25), np.log10(1500)))
    cax = ax.inset_axes([0.04, 0.06, 0.25, 0.022])
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal", ticks=np.log10([1, 10, 100, 1000]))
    cb.ax.set_xticklabels(["1", "10", "100", "1000"], color="#c9d4e0")
    cb.set_label("km²", color="#c9d4e0", fontsize=6.5, labelpad=1)
    cb.ax.tick_params(labelsize=6, length=1.5, color="#c9d4e0")
    cb.outline.set_edgecolor("#c9d4e0")
    cb.outline.set_linewidth(0.3)
    fig.patch.set_facecolor(bg)
    fig.savefig(out / "fig08_flow_accumulation.png", facecolor=bg)
    plt.close(fig)
    print("wrote fig08_flow_accumulation.png")


def fig_snapping(ctx: Ctx, out: Path) -> None:
    geom, est = ctx.estuary()
    inv = tp._read_inventory(CFG / "outlets_delft3d.csv")
    rivers = tp._read_outlet_rivers(CFG / "outlet_rivers_bc25.csv", inv)
    groups = sorted({rivers[r["outlet_id"]]["group"] for r in inv})
    gid = {g: i + 1 for i, g in enumerate(groups)}
    t = ctx.transform
    srcs: dict[int, list[tuple[int, int]]] = {}
    for r in inv:
        rr, cc = tp._cell_of(float(r["lon"]), float(r["lat"]), CRS, t)
        win = est[rr - 10 : rr + 11, cc - 10 : cc + 11]
        yy, xx = np.nonzero(win)
        k = int(np.argmin(np.hypot(yy - 10, xx - 10)))
        srcs.setdefault(gid[rivers[r["outlet_id"]]["group"]], []).append(
            (int(yy[k] + rr - 10), int(xx[k] + cc - 10))
        )
    _, wdist = tp._water_distance(est, srcs, 30.0, 3000.0)
    zooms = [(666000, 684000, 7474000, 7492000), (697000, 715000, 7477000, 7495000)]
    fig, axs = plt.subplots(2, 2, figsize=(7.0, 6.9), gridspec_kw=dict(wspace=0.03, hspace=0.03))
    dmap = LinearSegmentedColormap.from_list("w", SEQ_BLUE[::-1])
    for col, z in enumerate(zooms):
        rs, cs, ext = window(ctx, *z)
        for row, run in enumerate(("terrain_pilot_v1", "terrain_pilot_v3_b10")):
            ax = axs[row, col]
            basemap(ax, ctx, rs, cs, ext)
            acc = ctx.raster(run, "d8_accum_cells")[rs, cs] * CELL_KM2
            la = np.ma.masked_where(acc < 2, np.log10(np.maximum(acc, 1)))
            ax.imshow(
                la,
                cmap=LinearSegmentedColormap.from_list("r", ["#6aabf1", "#0e3d7e"]),
                vmin=0.3,
                vmax=3.2,
                extent=ext,
                interpolation="nearest",
                zorder=4,
            )
            s = ctx.summary(run)
            if row == 1:
                wd = wdist[rs, cs]
                ax.imshow(
                    np.ma.masked_where(~np.isfinite(wd), wd),
                    cmap=dmap,
                    vmin=0,
                    vmax=3000,
                    extent=ext,
                    interpolation="nearest",
                    zorder=2,
                    alpha=0.85,
                )
                for o in s["outlets"]:
                    for mth in o["largest_mouths"][:1]:
                        x, y = t * (mth["col"] + 0.5, mth["row"] + 0.5)
                        x0_, y0_ = ctx.oxy[o["outlet_id"]]
                        if z[0] < x < z[1] and z[2] < y < z[3]:
                            ax.plot([x0_, x], [y0_, y], color=SLOT[1], lw=0.9, zorder=28)
                            ax.scatter(
                                x, y, s=26, marker="D", color=SLOT[1], ec="white", lw=0.6, zorder=29
                            )
            else:
                for o in s["outlets"]:
                    if "snapped_row" not in o:
                        continue
                    x, y = t * (o["snapped_col"] + 0.5, o["snapped_row"] + 0.5)
                    x0_, y0_ = ctx.oxy[o["outlet_id"]]
                    if z[0] < x < z[1] and z[2] < y < z[3]:
                        ax.plot([x0_, x], [y0_, y], color=SLOT[7], lw=0.9, zorder=28)
                        ax.scatter(
                            x, y, s=26, marker="D", color=SLOT[7], ec="white", lw=0.6, zorder=29
                        )
            outlet_marks(ax, ctx, size=40, fs=7.5)
            ax.set_xlim(ext[0], ext[1])
            ax.set_ylim(ext[2], ext[3])
            panel(ax, "abcd"[row * 2 + col])
            if row == 1 and col == 1:
                scalebar(ax, 3)
                cax = ax.inset_axes([0.05, 0.06, 0.32, 0.025])
                sm = plt.cm.ScalarMappable(cmap=dmap, norm=plt.Normalize(0, 3))
                cb = fig.colorbar(sm, cax=cax, orientation="horizontal", ticks=[0, 1, 2, 3])
                cb.set_label("km", fontsize=6, labelpad=1)
                cb.ax.tick_params(labelsize=5.5, length=1.5, pad=1)
                cb.outline.set_linewidth(0.3)
    save(fig, out, "fig09_snapping.png")


def fig_evolution(ctx: Ctx, out: Path) -> None:
    x0, x1, y0, y1 = basin_extent(ctx, 2500)
    rs, cs, ext = window(ctx, x0, x1, y0, y1)
    fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.25), gridspec_kw=dict(wspace=0.03))
    for i, run in enumerate(("terrain_pilot_v1", "terrain_pilot_v2", "terrain_pilot_v3_b10")):
        ax = axs[i]
        basemap(ax, ctx, rs, cs, ext, tint=False)
        ax.images[0].set_alpha(0.45)
        catchment_layer(ax, ctx, ctx.catchment_labels(run), rs, cs, ext, alpha=0.72)
        plot_geom(ax, ctx.bay_basin(), color=INK, lw=0.4, zorder=5)
        ax.set_xlim(ext[0], ext[1])
        ax.set_ylim(ext[2], ext[3])
        panel(ax, "abc"[i])
    scalebar(axs[2], 20)
    save(fig, out, "fig10_catchments_evolution.png")


def fig_final(ctx: Ctx, out: Path) -> None:
    run = "terrain_pilot_v3_b10"
    x0, x1, y0, y1 = basin_extent(ctx, 4000)
    rs, cs, ext = window(ctx, x0, x1, y0, y1)
    lab = ctx.catchment_labels(run)
    fig, ax = plt.subplots(figsize=(7.0, 5.2))
    basemap(ax, ctx, rs, cs, ext)
    catchment_layer(ax, ctx, lab, rs, cs, ext, alpha=0.58)
    acc = ctx.raster(run, "d8_accum_cells")[rs, cs] * CELL_KM2
    st = np.ma.masked_where(acc < 15, np.ones(acc.shape))
    ax.imshow(
        st,
        cmap=ListedColormap(["#0e3d7e"]),
        extent=ext,
        interpolation="nearest",
        zorder=4,
        alpha=0.9,
    )
    plot_geom(ax, ctx.bay_basin(), color=INK, lw=0.8, zorder=6)
    outlet_marks(ax, ctx, size=34, fs=7)
    # catchment numbers at label centroids (large catchments only)
    t = ctx.transform
    for k in ctx.ids:
        m = lab == ctx.num[k]
        if m.sum() * CELL_KM2 < 60:
            continue
        rr, cc = np.nonzero(m)
        x, y = t * (np.median(cc) + 0.5, np.median(rr) + 0.5)
        ax.text(
            x,
            y,
            str(ctx.num[k]),
            ha="center",
            va="center",
            fontsize=11,
            color="white",
            fontweight="bold",
            zorder=26,
            path_effects=[matplotlib.patheffects.withStroke(linewidth=2.2, foreground=INK)],
        )
    scalebar(ax, 20)
    north(ax)
    save(fig, out, "fig11_catchments_final.png")


def dot_rows(
    ctx: Ctx,
    values: dict[str, list[float]],
    series: list[str],
    colors: list[str],
    markers: list[str],
    fname: str,
    out: Path,
    xlabel: str,
) -> None:
    order = sorted(ctx.ids, key=lambda k: -values[k][-1])
    fig, ax = plt.subplots(figsize=(5.6, 3.6))
    y = np.arange(len(order))[::-1]
    for yi, k in zip(y, order, strict=True):
        v = [max(x, 0.05) for x in values[k]]
        ax.plot([min(v), max(v)], [yi, yi], color=GRID, lw=2.2, zorder=1, solid_capstyle="round")
    for j, (_name, col, mk) in enumerate(zip(series, colors, markers, strict=True)):
        raw = np.array([values[k][j] for k in order])
        xs = np.maximum(raw, 0.05)
        pos = raw > 0
        ax.scatter(
            xs[pos],
            y[pos],
            s=30,
            color=col,
            marker=mk,
            ec="white",
            lw=0.8,
            zorder=3 + j,
            label=series[j],
        )
        ax.scatter(
            xs[~pos], y[~pos], s=30, facecolor="white", marker=mk, ec=col, lw=1.0, zorder=3 + j
        )
    ax.set_xscale("log")
    ax.set_yticks(y, [f"{NAMES[k]}  {ctx.num[k]}" for k in order], fontsize=7)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xlabel(xlabel, fontsize=7.5)
    ax.grid(axis="x", color=GRID, lw=0.5, which="major")
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", labelsize=7, length=2)
    ax.legend(loc="lower right", fontsize=7, handletextpad=0.3, borderaxespad=0.2)
    save(fig, out, fname)


def fig_areas(ctx: Ctx, out: Path) -> None:
    vals: dict[str, list[float]] = {k: [] for k in ctx.ids}
    for run in ("terrain_pilot_v1", "terrain_pilot_v2", "terrain_pilot_v3_b10"):
        for o in ctx.summary(run)["outlets"]:
            vals[o["outlet_id"]].append(float(o["catchment_km2"]))
    dot_rows(
        ctx,
        vals,
        ["v1", "v2", "v3"],
        [SLOT[7], SLOT[3], SLOT[0]],
        ["o", "s", "D"],
        "fig12_areas_by_run.pdf",
        out,
        "km²",
    )


def fig_sensitivity(ctx: Ctx, out: Path) -> None:
    vals: dict[str, list[float]] = {k: [] for k in ctx.ids}
    for d in (2, 5, 10):
        for o in ctx.summary(f"terrain_pilot_v3_b{d}")["outlets"]:
            vals[o["outlet_id"]].append(float(o["catchment_km2"]))
    dot_rows(
        ctx,
        vals,
        ["2 m", "5 m", "10 m"],
        [SLOT[2], SLOT[6], SLOT[0]],
        ["o", "s", "D"],
        "fig13_burn_sensitivity.pdf",
        out,
        "km²",
    )


def fig_roncador(ctx: Ctx, out: Path) -> None:
    z = (690500, 706500, 7486500, 7512500)
    rs, cs, ext = window(ctx, *z)
    g = ctx.bc25()
    ron = g[g["nome"].isin(["Rio Santo Aleixo Roncador", "Rio Santo Aleixo ou Roncador"])]
    sur = g[g["nome"] == "Rio Suruí"]
    link_pts = [(700895, 7499919), (698651, 7500219)]
    fig, axs = plt.subplots(1, 2, figsize=(6.2, 5.0), gridspec_kw=dict(wspace=0.03))
    for i, d in enumerate((5, 10)):
        ax = axs[i]
        run = f"terrain_pilot_v3_b{d}"
        basemap(ax, ctx, rs, cs, ext)
        catchment_layer(ax, ctx, ctx.catchment_labels(run), rs, cs, ext, alpha=0.55)
        for gg, col, lw in ((ron, SLOT[7], 1.4), (sur, INK, 1.1)):
            ax.add_collection(
                LineCollection(
                    [np.asarray(x.coords) for x in gg.geometry.explode(index_parts=False)],
                    colors=col,
                    linewidths=lw,
                    zorder=7,
                )
            )
        temp = g[(g["regime"] == "Temporário") & g["nome"].isna()]
        near = temp[temp.distance(shapely.LineString(link_pts)) < 400]
        ax.add_collection(
            LineCollection(
                [np.asarray(x.coords) for x in near.geometry.explode(index_parts=False)],
                colors=SLOT[3],
                linewidths=1.6,
                linestyles=(0, (2, 1.2)),
                zorder=8,
            )
        )
        outlet_marks(
            ax, ctx, ["rio_surui", "rio_iriri", "rio_rocandor", "canal_de_mage"], size=40, fs=7.5
        )
        ax.set_xlim(ext[0], ext[1])
        ax.set_ylim(ext[2], ext[3])
        panel(ax, "ab"[i])
    scalebar(axs[1], 3)
    save(fig, out, "fig14_roncador.png")


# ------------------------------------------------------------------ discharge (illustrative)
DISCHARGE_RUN = os.environ.get("RRT_DISCHARGE_RUN", "discharge_pilot_v1")


def _dq() -> tuple[np.ndarray, dict[str, np.ndarray], dict[str, Any], np.ndarray, dict[str, Any]]:
    run = ROOT / "runs" / DISCHARGE_RUN
    with open(run / "discharge_hourly_m3s.csv", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    t = np.array([r[0][:13] for r in rows[1:]], dtype="datetime64[h]")
    data = np.array([[float(x) for x in r[1:]] for r in rows[1:]])
    cols = {h: data[:, i] for i, h in enumerate(head[1:])}
    summ = json.loads((run / "summary.json").read_text("utf-8"))
    with open(run / "catchment_forcing_hourly_mm.csv", encoding="utf-8") as fh:
        frows = list(csv.reader(fh))
    ft = np.array([r[0][:13] for r in frows[1:]], dtype="datetime64[h]")
    fdat = np.array([[float(x) for x in r[1:]] for r in frows[1:]])
    fcols = {h: fdat[:, i] for i, h in enumerate(frows[0][1:])}
    return t, cols, summ, ft, fcols


def _delft_q(ctx: Ctx) -> dict[str, float]:
    return {o["outlet_id"]: float(o["delft3d_constant_q_m3s"]) for o in ctx.outlets}


def _daily(t: np.ndarray, v: np.ndarray, how: str = "mean") -> tuple[np.ndarray, np.ndarray]:
    # hourly interval ends -> calendar day of the interval start
    d = (t - np.timedelta64(1, "h")).astype("datetime64[D]")
    days = np.unique(d)
    f = np.mean if how == "mean" else np.sum
    return days, np.array([f(v[d == x]) for x in days])


def _date_axis(ax: Any, days: np.ndarray) -> None:
    import matplotlib.dates as mdates

    span = int((days[-1] - days[0]).astype("timedelta64[D]").astype(int))
    if span <= 70:
        ax.xaxis.set_major_locator(mdates.DayLocator(interval=max(1, span // 8)))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    else:
        ax.xaxis.set_major_locator(mdates.MonthLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))


def fig_dq_forcing(ctx: Ctx, out: Path) -> None:
    _, _, summ, ft, fc = _dq()
    area = np.array([summ["outlets"][k]["area_km2"] for k in ctx.ids])
    wts = area / area.sum()
    P = sum(fc[f"{k}_P"] * w for k, w in zip(ctx.ids, wts, strict=True))
    E = sum(fc[f"{k}_ET0"] * w for k, w in zip(ctx.ids, wts, strict=True))
    m = (ft - np.timedelta64(1, "h")).astype("datetime64[M]")
    months = np.unique(m)
    pm = np.array([P[m == x].sum() for x in months])
    em = np.array([E[m == x].sum() for x in months])
    fig, ax = plt.subplots(figsize=(7.0, 2.4))
    x = np.arange(months.size)
    ax.bar(x - 0.2, pm, 0.38, color=SLOT[0], label="P", lw=0)
    ax.bar(x + 0.2, em, 0.38, color=SLOT[1], label="ET$_0$", lw=0)
    wu = np.datetime64(summ["params"]["warmup_end"][:7], "M")
    nwu = int((months < wu).sum())
    ax.axvspan(-0.6, nwu - 0.5, color="#f0f0f0", zorder=0, lw=0)
    ax.set_xticks(x, [str(mm)[2:4] + "/" + str(mm)[5:7] for mm in months], fontsize=6.5)
    ax.set_xlim(-0.6, months.size - 0.4)
    ax.set_ylabel("mm month$^{-1}$")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.legend(loc="upper right", ncol=2, fontsize=7)
    ax.tick_params(length=2, labelsize=7)
    save(fig, out, "fig15_forcing_monthly.pdf")


MAIN_OUT = [
    "rio_guapi_macacu",
    "rio_caceribu",
    "rio_iguacu",
    "rio_estrela",
    "rio_sao_joao_meriti",
    "rio_sarapui",
]


def fig_dq_hydrographs(ctx: Ctx, out: Path) -> None:
    t, c, _, ft, fc = _dq()
    dq = _delft_q(ctx)
    fig, axs = plt.subplots(
        len(MAIN_OUT), 1, figsize=(7.0, 7.4), sharex=True, gridspec_kw=dict(hspace=0.12)
    )
    for ax, k in zip(axs, MAIN_OUT, strict=True):
        col = COLOR[k]
        d, lo = _daily(t, c[f"{k}_p10"])
        _, me = _daily(t, c[f"{k}_p50"])
        _, hi = _daily(t, c[f"{k}_p90"])
        ax.fill_between(d, lo, hi, color=col, alpha=0.25, lw=0, step="mid")
        ax.plot(d, me, color=col, lw=1.2, drawstyle="steps-mid")
        ax.axhline(dq[k], color=INK2, lw=0.8, ls=(0, (3, 2)))
        dd, pp = _daily(ft, fc[f"{k}_P"], "sum")
        sel = dd >= d[0]
        ax2 = ax.inset_axes([0, 0.72, 1, 0.28], sharex=ax)
        ax2.bar(dd[sel], pp[sel], width=0.8, color=SEQ_BLUE[2], lw=0)
        ax2.invert_yaxis()
        ax2.axis("off")
        ax.set_ylim(0, max(hi.max(), dq[k]) * 1.45)
        ax.text(
            0.005,
            0.62,
            f"{ctx.num[k]}  {k_name(k)}",
            transform=ax.transAxes,
            fontsize=7,
            color=INK,
            va="top",
        )
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=6.5, length=2)
        ax.set_ylabel("m$^3$ s$^{-1}$", fontsize=7)

    _date_axis(axs[-1], d)
    save(fig, out, "fig16_hydrographs.pdf")


def k_name(k: str) -> str:
    return NAMES[k]


def fig_dq_total(ctx: Ctx, out: Path) -> None:
    t, c, _, _, _ = _dq()
    dq = _delft_q(ctx)
    d, lo = _daily(t, c["bay_total_p10"])
    _, me = _daily(t, c["bay_total_p50"])
    _, hi = _daily(t, c["bay_total_p90"])
    fig, ax = plt.subplots(figsize=(7.0, 2.4))
    ax.fill_between(d, lo, hi, color=SLOT[0], alpha=0.2, lw=0, step="mid")
    ax.plot(d, me, color=SLOT[0], lw=1.4, drawstyle="steps-mid")
    ax.axhline(sum(dq.values()), color=INK2, lw=0.8, ls=(0, (3, 2)))
    ax.set_ylabel("m$^3$ s$^{-1}$")
    ax.set_ylim(0, None)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(labelsize=7, length=2)

    _date_axis(ax, d)
    save(fig, out, "fig17_bay_total.pdf")


def fig_dq_means(ctx: Ctx, out: Path) -> None:
    _, _, summ, _, _ = _dq()
    dq = _delft_q(ctx)
    order = sorted(ctx.ids, key=lambda k: -summ["outlets"][k]["Q_mean_m3s"]["p50"])
    fig, ax = plt.subplots(figsize=(5.6, 3.6))
    y = np.arange(len(order))[::-1]
    for yi, k in zip(y, order, strict=True):
        q = summ["outlets"][k]["Q_mean_m3s"]
        ax.plot(
            [q["p10"], q["p90"]],
            [yi, yi],
            color=COLOR.get(k, NEUTRAL),
            lw=3.2,
            solid_capstyle="round",
            alpha=0.45,
        )
        ax.scatter(q["p50"], yi, s=30, color=COLOR.get(k, "#8a8a8a"), ec="white", lw=0.8, zorder=3)
        ax.scatter(dq[k], yi, s=26, marker="|", color=INK, lw=1.4, zorder=4)
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_yticks(y, [f"{NAMES[k]}  {ctx.num[k]}" for k in order], fontsize=7)
    ax.set_xlabel("m$^3$ s$^{-1}$", fontsize=7.5)
    ax.grid(axis="x", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", labelsize=7, length=2)
    save(fig, out, "fig18_mean_discharge.pdf")


HOURLY_OUT = MAIN_OUT + ["canal_cunha", "rio_iraja"]


def fig_dq_hourly_event(ctx: Ctx, out: Path) -> None:
    """Hourly discharge around the largest bay-total event of the analysis period."""
    t, c, _, ft, fc = _dq()
    peak = t[int(np.argmax(c["bay_total_p50"]))]
    t0 = peak - np.timedelta64(5 * 24, "h")
    t1 = peak + np.timedelta64(5 * 24, "h")
    sel = (t >= t0) & (t <= t1)
    fsel = (ft >= t0) & (ft <= t1)
    tt = t[sel] - np.timedelta64(30, "m")  # plot at interval centre
    fig, axs = plt.subplots(
        4, 2, figsize=(7.2, 7.0), sharex=True, gridspec_kw=dict(hspace=0.16, wspace=0.18)
    )
    for ax, k in zip(axs.T.ravel(), HOURLY_OUT, strict=True):
        col = COLOR.get(k, "#8a8a8a")
        lo, me, hi = (c[f"{k}_p{p}"][sel] for p in (10, 50, 90))
        ax.fill_between(tt, lo, hi, color=col, alpha=0.25, lw=0)
        ax.plot(tt, me, color=col, lw=1.1)
        ax.set_ylim(0, hi.max() * 1.55)
        ax2 = ax.inset_axes([0, 0.7, 1, 0.3], sharex=ax)
        ax2.bar(
            ft[fsel] - np.timedelta64(30, "m"),
            fc[f"{k}_P"][fsel],
            width=np.timedelta64(50, "m"),
            color=SEQ_BLUE[2],
            lw=0,
        )
        ax2.invert_yaxis()
        ax2.axis("off")
        ax.text(
            0.01,
            0.66,
            f"{ctx.num[k]}  {NAMES[k]}",
            transform=ax.transAxes,
            fontsize=7,
            va="top",
            color=INK,
        )
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=6.5, length=2)
    for ax in axs[:, 0]:
        ax.set_ylabel("m$^3$ s$^{-1}$", fontsize=7)
    import matplotlib.dates as mdates

    for ax in axs[-1]:
        ax.xaxis.set_major_locator(mdates.DayLocator(interval=2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    save(fig, out, "fig19_hourly_event.pdf")
    (out / "hourly_event.json").write_text(
        json.dumps({"peak_interval_end_utc": str(peak), "start": str(t0), "end": str(t1)})
    )


GAUGE_RUN = os.environ.get("RRT_GAUGE_RUN", "gauge_59240000_2018")


def fig_gauge(ctx: Ctx, out: Path) -> None:
    """Uncalibrated ensemble vs observed daily discharge at one gauge (D014)."""
    import matplotlib.dates as mdates

    run = ROOT / "runs" / GAUGE_RUN
    if not (run / "daily_comparison.csv").exists():
        print("skip fig20 (no gauge run)")
        return
    with open(run / "daily_comparison.csv", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))[1:]
    d = np.array([r[0] for r in rows], dtype="datetime64[D]")
    obs, lo, me, hi, p = (np.array([float(r[i]) for r in rows]) for i in range(1, 6))
    sim = np.load(run / "daily_sim_members.npy")
    col = COLOR.get("rio_guapi_macacu", SLOT[0])

    fig = plt.figure(figsize=(7.0, 5.4))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.35, 1], hspace=0.32, wspace=0.25)
    ax = fig.add_subplot(gs[0, :])
    ax.fill_between(d, lo, hi, color=col, alpha=0.25, lw=0, step="mid", label="ensemble 10–90 %")
    ax.plot(d, me, color=col, lw=1.0, drawstyle="steps-mid", label="ensemble median")
    ax.plot(d, obs, color=INK, lw=0.9, drawstyle="steps-mid", label="observed (ANA)")
    ax.set_yscale("log")
    ax.set_ylim(0.5, 400)
    ax.set_ylabel("m$^3$ s$^{-1}$", fontsize=7)
    ax2 = ax.inset_axes([0, 0.80, 1, 0.20], sharex=ax)
    ax2.bar(d, p, width=0.9, color=SEQ_BLUE[2], lw=0)
    ax2.invert_yaxis()
    ax2.axis("off")
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.set_xlim(d[0], d[-1])
    ax.legend(loc="lower left", fontsize=6.5, ncol=3, frameon=False)
    panel(ax, "a")

    axm = fig.add_subplot(gs[1, 0])
    mon = d.astype("datetime64[M]")
    months = np.unique(mon)
    mo = np.array([obs[mon == m].mean() for m in months])
    ms = np.array([sim[mon == m].mean(axis=0) for m in months])  # (12, M)
    x = np.arange(months.size)
    q10, q50, q90 = np.percentile(ms, [10, 50, 90], axis=1)
    axm.bar(x, q90 - q10, bottom=q10, width=0.6, color=col, alpha=0.3, lw=0)
    axm.scatter(x, q50, marker="_", s=60, color=col, lw=1.5, zorder=3)
    axm.scatter(x, mo, s=14, color=INK, zorder=4)
    axm.set_xticks(x, [str(m)[5:7] for m in months], fontsize=6.5)
    axm.set_ylabel("monthly mean, m$^3$ s$^{-1}$", fontsize=7)
    panel(axm, "b")

    axf = fig.add_subplot(gs[1, 1])
    ex = (np.arange(1, obs.size + 1) - 0.44) / (obs.size + 0.12) * 100  # Gringorten
    sims = -np.sort(-sim, axis=0)
    f10, f50, f90 = np.percentile(sims, [10, 50, 90], axis=1)
    axf.fill_between(ex, f10, f90, color=col, alpha=0.25, lw=0)
    axf.plot(ex, f50, color=col, lw=1.0)
    axf.plot(ex, -np.sort(-obs), color=INK, lw=1.0)
    axf.set_yscale("log")
    axf.set_xlabel("exceedance, %", fontsize=7)
    axf.set_ylabel("m$^3$ s$^{-1}$", fontsize=7)
    panel(axf, "c")
    for a in (ax, axm, axf):
        a.spines[["top", "right"]].set_visible(False)
        a.tick_params(labelsize=6.5, length=2)
        a.grid(axis="y", color=GRID, lw=0.4)
        a.set_axisbelow(True)
    save(fig, out, "fig20_gauge_parque_ribeira.pdf")


RAIN_RUN = os.environ.get("RRT_RAIN_RUN", "rain_check_59240000_2018")


def fig_rain_check(ctx: Ctx, out: Path) -> None:
    """ERA5 catchment rainfall vs ANA rain gauges, Parque Ribeira catchment (D014)."""
    import matplotlib.dates as mdates

    run = ROOT / "runs" / RAIN_RUN
    if not (run / "daily_rain.csv").exists():
        print("skip fig21 (no rain check)")
        return
    with open(run / "daily_rain.csv", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head, rows = rows[0], rows[1:]
    d = np.array([r[0] for r in rows], dtype="datetime64[D]")
    vals = np.array([[float(x) for x in r[1:]] for r in rows])
    codes = head[1:-2]
    summ = json.loads((run / "summary.json").read_text("utf-8"))
    gth, era = vals[:, -2], vals[:, -1]
    fig, (ax, axs) = plt.subplots(
        1, 2, figsize=(7.0, 2.9), gridspec_kw=dict(width_ratios=[1.7, 1], wspace=0.28)
    )
    ends = []
    for j, c in enumerate(codes):
        ax.plot(d, np.cumsum(vals[:, j]), color=NEUTRAL, lw=0.8)
        ends.append((float(np.cumsum(vals[:, j])[-1]), summ["per_gauge"][c]["altitude_m"]))
    ypos = -1e9
    for yv, alt in sorted(ends):  # de-clutter the end labels (gauge altitude)
        ypos = max(yv, ypos + 140)
        ax.text(d[-1], ypos, f" {alt:.0f} m", fontsize=5.5, color=INK2, va="center")
    ax.plot(d, np.cumsum(gth), color=INK, lw=1.4, label="gauges (Thiessen)")
    ax.plot(d, np.cumsum(era), color=SLOT[0], lw=1.4, label="ERA5 (area-weighted)")
    ax.set_ylabel("cumulative rainfall, mm", fontsize=7)
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 3, 5, 7, 9, 11]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.set_xlim(d[0], d[-1] + np.timedelta64(40, "D"))
    ax.legend(loc="lower right", fontsize=6.5, frameon=False)
    panel(ax, "a")
    lim = max(gth.max(), era.max()) * 1.05
    axs.scatter(gth, era, s=6, color=SLOT[0], alpha=0.6, lw=0)
    axs.plot([0, lim], [0, lim], color=INK2, lw=0.6, ls=(0, (3, 2)))
    axs.set_xlim(0, lim)
    axs.set_ylim(0, lim)
    axs.set_aspect("equal")
    axs.set_xlabel("gauges (Thiessen), mm d$^{-1}$", fontsize=7)
    axs.set_ylabel("ERA5, mm d$^{-1}$", fontsize=7)
    panel(axs, "b")
    for a in (ax, axs):
        a.spines[["top", "right"]].set_visible(False)
        a.tick_params(labelsize=6.5, length=2)
        a.grid(color=GRID, lw=0.4)
        a.set_axisbelow(True)
    save(fig, out, "fig21_rain_check.pdf")


CALIB_RUN = os.environ.get("RRT_CALIB_RUN", "calib_59240000")


def fig_calibration(ctx: Ctx, out: Path) -> None:
    """Split-sample calibration at one gauge (D004): calibration vs validation."""
    import matplotlib.dates as mdates

    run = ROOT / "runs" / CALIB_RUN
    if not (run / "daily_split.csv").exists():
        print("skip fig22 (no calibration run)")
        return
    with open(run / "daily_split.csv", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))[1:]
    d = np.array([r[0] for r in rows], dtype="datetime64[D]")
    per = np.array([r[1] for r in rows])
    obs, best, lo, hi = (np.array([float(r[i]) for r in rows]) for i in range(2, 6))
    col = COLOR.get("rio_guapi_macacu", SLOT[0])
    fig = plt.figure(figsize=(7.0, 5.2))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.3, 1], hspace=0.33, wspace=0.25)
    ax = fig.add_subplot(gs[0, :])
    # gaps between observed days are left as gaps (missing data are not zero)
    full = np.arange(d[0], d[-1] + 1)
    pos = np.searchsorted(d, full)
    have = (pos < d.size) & (d[np.minimum(pos, d.size - 1)] == full)

    def on_full(v: np.ndarray) -> np.ndarray:
        x = np.full(full.size, np.nan)
        x[have] = v[pos[have]]
        return x

    vstart = d[per == "val"][0]
    ax.axvspan(vstart, d[-1], color="#f2f2f2", lw=0, zorder=0)
    ax.fill_between(full, on_full(lo), on_full(hi), color=col, alpha=0.3, lw=0, step="mid")
    ax.plot(full, on_full(best), color=col, lw=0.8, drawstyle="steps-mid", label="calibrated")
    ax.plot(full, on_full(obs), color=INK, lw=0.7, drawstyle="steps-mid", label="observed (ANA)")
    ax.set_yscale("log")
    ax.set_ylabel("m$^3$ s$^{-1}$", fontsize=7)
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_xlim(full[0], full[-1])
    ax.text(0.30, 0.95, "calibration", transform=ax.transAxes, fontsize=7, color=INK2, ha="center")
    ax.text(0.80, 0.95, "validation", transform=ax.transAxes, fontsize=7, color=INK2, ha="center")
    ax.legend(loc="lower left", fontsize=6.5, ncol=2, frameon=False)
    panel(ax, "a")
    for j, tag in enumerate(("cal", "val")):
        a2 = fig.add_subplot(gs[1, j])
        m = per == tag
        ex = (np.arange(1, m.sum() + 1) - 0.44) / (m.sum() + 0.12) * 100
        a2.plot(ex, -np.sort(-best[m]), color=col, lw=1.0)
        a2.plot(ex, -np.sort(-obs[m]), color=INK, lw=1.0)
        a2.set_yscale("log")
        a2.set_xlabel("exceedance, %", fontsize=7)
        if j == 0:
            a2.set_ylabel("m$^3$ s$^{-1}$", fontsize=7)
        a2.set_title("calibration" if tag == "cal" else "validation", fontsize=7, color=INK2)
        panel(a2, "bc"[j])
    for a3 in fig.axes:
        a3.spines[["top", "right"]].set_visible(False)
        a3.tick_params(labelsize=6.5, length=2)
        a3.grid(axis="y", color=GRID, lw=0.4)
        a3.set_axisbelow(True)
    save(fig, out, "fig22_calibration.pdf")


def _read_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    return rows[0], rows[1:]


def fig_inea_2023(ctx: Ctx, out: Path) -> None:
    """Uncalibrated and transferred GR4H vs INEA daily discharge, Apr 2023-Jan 2024 (D004)."""
    import matplotlib.dates as mdates

    gauges = (("cedae", "(a) Barragem da CEDAE (Macacu)"), ("japuiba", "(b) Japuíba (Macacu)"))
    if not all(
        (ROOT / "runs" / f"inea_{g}_2023" / "daily_comparison.csv").exists() for g, _ in gauges
    ):
        print("skip fig23 (no INEA 2023 runs)")
        return
    fig, axs = plt.subplots(2, 1, figsize=(7.0, 4.6), sharex=True, gridspec_kw=dict(hspace=0.18))
    for ax, (g, title) in zip(axs, gauges, strict=True):
        _, rows = _read_csv(ROOT / "runs" / f"inea_{g}_2023" / "daily_comparison.csv")
        d = np.array([r[0] for r in rows], dtype="datetime64[D]")
        obs, lo, med, hi = (np.array([float(r[i]) for r in rows]) for i in (1, 2, 3, 4))
        full = np.arange(d[0], d[-1] + 1)
        pos = np.searchsorted(d, full)
        have = (pos < d.size) & (d[np.minimum(pos, d.size - 1)] == full)

        def on_full(
            v: np.ndarray, have: np.ndarray = have, pos: np.ndarray = pos, n: int = full.size
        ) -> np.ndarray:
            x = np.full(n, np.nan)
            x[have] = v[pos[have]]
            return x

        ax.fill_between(full, on_full(lo), on_full(hi), color=SLOT[0], alpha=0.25, lw=0, step="mid")
        ax.plot(
            full,
            on_full(med),
            color=SLOT[0],
            lw=0.9,
            drawstyle="steps-mid",
            label="uncalibrated (median, 10–90 %)",
        )
        tf = ROOT / "runs" / f"inea_{g}_2023_from_59240000" / "daily_comparison.csv"
        if tf.exists():
            _, tr_rows = _read_csv(tf)
            tmed = np.array([float(r[3]) for r in tr_rows])
            ax.plot(
                full,
                on_full(tmed),
                color=SLOT[1],
                lw=0.9,
                drawstyle="steps-mid",
                label="transferred from Parque Ribeira (median)",
            )
        ax.plot(
            full, on_full(obs), color=INK, lw=0.8, drawstyle="steps-mid", label="observed (INEA)"
        )
        ax.set_yscale("log")
        ax.set_ylabel("m$^3$ s$^{-1}$", fontsize=7)
        ax.set_title(title, fontsize=7.5, color=INK2, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=6.5, length=2)
        ax.grid(axis="y", color=GRID, lw=0.4)
        ax.set_axisbelow(True)
    axs[0].legend(
        loc="lower center", bbox_to_anchor=(0.5, 1.1), fontsize=6.2, ncol=3, frameon=False
    )
    axs[1].xaxis.set_major_locator(mdates.MonthLocator())
    axs[1].xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    save(fig, out, "fig23_inea_2023.pdf")


def fig_wb_audit(ctx: Ctx, out: Path) -> None:
    """(P - Q)/ET0 per gauge-year, with ERA5 and with gauge rainfall (D016)."""
    f = ROOT / "runs" / "water_balance_audit" / "water_balance.csv"
    if not f.exists():
        print("skip fig24 (no audit)")
        return
    with open(f, encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r["Q_mm"] and r["resid_over_ET0_era5"]]
    labels = [
        f"{r['series'].replace('INEA ', '').replace('ANA 59240000 ', 'ANA ')} {r['year']}"
        for r in rows
    ]
    y = np.arange(len(rows))[::-1]
    fig, ax = plt.subplots(figsize=(6.2, 0.17 * len(rows) + 0.9))
    ax.axvspan(0.6, 1.0, color="#eef4ea", lw=0, zorder=0)
    for yi, r in zip(y, rows, strict=True):
        e = float(r["resid_over_ET0_era5"])
        g = float(r["resid_over_ET0_gauge"]) if r["resid_over_ET0_gauge"] else None
        if g is not None:
            ax.plot([e, g], [yi, yi], color=NEUTRAL, lw=0.8, zorder=1)
            ax.scatter(g, yi, s=18, color=INK, zorder=3, lw=0)
        ax.scatter(e, yi, s=18, facecolor="white", edgecolor=SLOT[0], lw=1.0, zorder=2)
    ax.scatter([], [], s=18, facecolor="white", edgecolor=SLOT[0], lw=1.0, label="ERA5 rain")
    ax.scatter([], [], s=18, color=INK, lw=0, label="gauge rain")
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=6)
    ax.set_xlabel("(P − Q) / ET$_0$", fontsize=7)
    ax.axvline(1.0, color=INK2, lw=0.5, ls=(0, (3, 2)))
    ax.legend(loc="upper right", fontsize=6.5, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="x", labelsize=6.5, length=2)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color=GRID, lw=0.4)
    ax.set_axisbelow(True)
    save(fig, out, "fig24_water_balance_audit.pdf")


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    import matplotlib.patheffects  # noqa: F401

    ctx = Ctx()
    only = set(sys.argv[2:])
    figs = [
        fig_study_area,
        fig_data_sources,
        fig_dem_comparison,
        fig_era5_series,
        fig_estuary_mask,
        fig_conditioning,
        fig_accumulation,
        fig_snapping,
        fig_evolution,
        fig_final,
        fig_areas,
        fig_sensitivity,
        fig_roncador,
        fig_dq_forcing,
        fig_dq_hydrographs,
        fig_dq_total,
        fig_dq_means,
        fig_dq_hourly_event,
        fig_gauge,
        fig_rain_check,
        fig_calibration,
        fig_inea_2023,
        fig_wb_audit,
    ]
    for f in figs:
        if not only or f.__name__ in only:
            f(ctx, out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
