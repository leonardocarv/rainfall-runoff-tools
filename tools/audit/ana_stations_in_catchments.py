"""List ANA fluviometric stations inside the delineated catchments (D014).

Usage (inside the project env):
    python tools/audit/ana_stations_in_catchments.py TERRAIN_RUN CATCHMENT_TIF OUT_JSON

For each station of data/raw/ana/inventory_RJ.json falling on a catchment cell,
records the ANA drainage area and the maximum D8 accumulation area within
+-SNAP cells of the inventory coordinates. The ANA area is not used to pick the
cell, so the comparison is an independent check of the terrain chain.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import rasterio
from pyproj import Transformer

SNAP = 3


def main(argv: list[str]) -> int:
    root = Path(__file__).resolve().parents[2]
    tdir = root / "data" / "processed" / argv[0]
    inv = json.loads((root / "data/raw/ana/inventory_RJ.json").read_text())["items"]
    with rasterio.open(argv[1]) as cat:
        lab, crs, tr = cat.read(1), cat.crs, cat.transform
    with rasterio.open(tdir / "d8_accum_cells.tif") as src:
        acc = src.read(1)
    cell_km2 = abs(tr.a * tr.e) / 1e6
    fw = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    rows = []
    for s in inv:
        if not str(s.get("Tipo_Estacao", "")).lower().startswith("fluv"):
            continue
        try:
            lat, lon = float(s["Latitude"]), float(s["Longitude"])
        except (TypeError, ValueError):
            continue
        r, c = rasterio.transform.rowcol(tr, *fw.transform(lon, lat))
        if not (SNAP <= r < lab.shape[0] - SNAP and SNAP <= c < lab.shape[1] - SNAP):
            continue
        if lab[r, c] <= 0:
            continue
        win = acc[r - SNAP : r + SNAP + 1, c - SNAP : c + SNAP + 1]
        a_ana = s.get("Area_Drenagem")
        rows.append(
            dict(
                code=s["codigoestacao"],
                name=s["Estacao_Nome"],
                river=s.get("Rio_Nome"),
                label=int(lab[r, c]),
                operating=s.get("Operando") == "1",
                operator=s.get("Operadora_Sigla"),
                lat=lat,
                lon=lon,
                ana_area_km2=float(a_ana) if a_ana not in (None, "") else None,
                d8_area_km2=round(float(win.max()) * cell_km2, 1),
            )
        )
    Path(argv[2]).write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    print(len(rows), "fluviometric stations in catchments")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
