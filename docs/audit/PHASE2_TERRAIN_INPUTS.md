# Phase 2 terrain inputs: ANADEM for the basin and the bay polygon

Authorised by the user on 2026-11-30 ("Pode seguir"): bay polygon from the Delft model land boundary, and the ANADEM subset for the whole basin within the D009 budget.

## 1. Estuary polygon (`configs/guanabara/estuary_delft3d_ldb.geojson`)
- **Source:** `deflt3d-operational/data/guanabara/coastline/kml/Baia_Guanabara_spherical.ldb`. This is the user's Delft land boundary (header: "Converter Shapefile to Delft3d, 2021"), sha256 bb720f440b06db876bb41a782714febe3bfd7f9496df14889a0f9a5f2a1da825. It is not tracked by git in that repository.
- **Interpretation, verified by point tests:** it holds 45 closed polylines. L00000 is the mainland (contains Petrópolis and the Tijuca forest); the other 44 are islands (e.g. Ilha do Governador).
- **Method** (`tools/audit/ldb_to_estuary.py`):
  1. Water is the complement of the land within the land bounding box.
  2. The mouth is the shortest water-only segment between land vertices west and east of lon −43.14, inside the box lon −43.19…−43.09, lat −22.96…−22.90.
  3. The estuary is the water piece containing (−43.15, −22.80).
- **Result:**
  - Mouth from (−43.15102, −22.94053) to (−43.13541, −22.93817), **1,622 m** wide.
  - Water area **357.3 km²** (EPSG:32723), with 27 island holes. The secondary reference figure is ~384 km², which probably includes islands; not reconciled.
  - Bounds lon −43.371…−42.979, lat −22.953…−22.664.
  - Output sha256 f16ac3445fe06e63bc693f90922d4f2f621fb6996e6b4cef9e876519d61eca96.
  - A map was reviewed visually by the lead.
- **Caution:** the Delft coastline includes **narrow canalised river reaches** extending inland, e.g. the Sarapuí/Iguaçu canals to about −43.37 and the Guapi-Macacu channels. These reaches are part of the polygon now. How to treat them is part of D012.

## 2. ANADEM v1 subset for the basin (`data/raw/anadem_v1/23K_subset_guanabara_basin/`)
- **Request:** bounding box lon −43.85…−42.30, lat −23.05…−22.10. This is the lead's estimate of the contributing area plus a buffer, to be confirmed by the delineation: divides must not touch the edge.
- **Download:** 96 internal tiles (rows 42–49, cols 30–41), 52,446,517 bytes, fetched by HTTP range from `anadem_v1_23K.tif` with no resampling at 2026-12-01T02:25:27Z. Per-tile sha256 values are in `fetch_manifest.json` (sha256 87cad25d…550e). Re-hashing found 0 mismatches.
- **Mosaic:** 6144 × 4096 cells, lon −43.8619…−42.2061, lat −23.1577…−22.0538.
- **Values:**
  - Elevation 0.0 to 2277.5 m, mean 417.8 m.
  - Nodata (−9999) covers 17.1 % of cells, the open ocean only.
  - **The bay is not nodata.** It has elevation ≈ 0, with 452,555 cells ≤ 0 in the mosaic. Conditioning must therefore mask the bay explicitly, with the estuary polygon.
- **Raw data total:** 59 MB, against the 15 GB raw budget.
