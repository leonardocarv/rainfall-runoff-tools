# Phase 2 terrain pilot, run v1 (2026-12-01)

Authorised by the user ("Pode seguir", 2026-12-01) after D012 approval. This is a pilot: all
parameters are trial values, nothing here is an adopted default, and no result is validated
(there are no independent observations of catchment areas or flows in this run).

## Inputs
- **DEM:** ANADEM v1 basin subset (D001), 96 native tiles, mosaicked verbatim
  (`dem_native_wgs84.tif`, 0.000269495° grid).
- **Derived grid:** one bilinear reprojection to EPSG:32723 at 30 m (`dem_derived.tif`). Derived, not native.
- **Estuary mask:** `configs/guanabara/estuary_delft3d_ldb.geojson` after a 100 m morphological
  opening (option i). Main part 352.5 km²; 4.8 km² of narrow reaches removed (6 parts after opening,
  largest kept). Wider tidal channels (Iguaçu/Sarapuí, Caceribu) remain in the mask.
- **Outlets:** 14 Delft3D river cells (`configs/guanabara/outlets_delft3d.csv`).
- **Hydrography (QC):** IBGE BC25_RJ EDGV 3.0, 4 layers fetched by byte range (D013).
  - Source: `.../bc25/rj/versao2018_edgv_3.0/shapefile/bc25_rj_2018_edgv3.0_2023-06-12.shape.zip`.
  - Download: 115.9 MB compressed, 340.8 MB on disk (20 files), CRC32 verified per member; sha256 values in
    `data/raw/ibge_bc25/rj_2018_edgv3.0/fetch_manifest.json`.
  - CRS: EPSG:4674. 262,461 drainage reaches with a `nome` attribute.

## Method (D012)
- **Breaching:** WhiteboxTools 2.4.0 `BreachDepressionsLeastCost` (dist 100 cells, `--min_dist`).
- **Filling:** `FillDepressions --fix_flats`.
- **Routing:** `D8Pointer`, then `D8FlowAccumulation`.
- **Terminal-cell classification:** each terminal cell is labelled by where it drains: estuary mask,
  other nodata (sea), grid edge, or interior pit.
- **Outlet snapping:** each Delft cell goes to the estuary terminal cell with the largest
  accumulation within 1,500 m, one cell per outlet. Then `Watershed` delineates the catchments.
- **Reproducibility:** script `tools/pilot/terrain_pilot.py`; outputs in
  `data/processed/terrain_pilot_v1/` (git-ignored), summary in `pilot_summary.json`.
  Runtime 1.5 min.

## Results
| Check | Result |
|---|---|
| Area draining to the estuary mask | **4,076.2 km²** |
| Area draining to the grid edge (truncation) | 0.64 km² (1 terminal cell); the basin subset is large enough |
| Interior unresolved pits | 0 |
| Area assigned to the 14 Delft outlets | 836.9 km² (20.5 %) |
| Unassigned area draining to the bay | 3,239.3 km² |

The largest DEM outlets into the bay:

| DEM outlet | Area | Nearest Delft cell |
|---|---|---|
| -43.00543, -22.71353 | **2,229 km²** | rio_caceribu, 2.26 km (head of the Caceribu tidal channel) |
| -43.25715, -22.73625 | 564 km² | rio_sarapui, 1.87 km (head of the Iguaçu/Sarapuí tidal channel) |
| rio_estrela | 341.5 km² | 83 m |
| -43.28903, -22.80270 | 171.8 km² | rio_sao_joao_meriti, 1.50 km (head of its channel) |
| -43.25767, -22.74113 | 153.1 km² | rio_sarapui, 1.64 km |
| rio_guapi_macacu | 134.7 km² | 128 m |
| rio_surui | 79.0 km² | 166 m |
| canal_cunha | 56.9 km² | 71 m |

The 25 largest DEM outlets hold 3,915 km² (96 %).

## Findings
1. **Snapping fails where the Delft cell sits at the seaward end of a tidal channel.** The DEM
   river enters the mask at the channel head, 1.5–2.3 km inland. Iguaçu (1.3 km²), Sarapuí
   (6.2 km²), Caceribu (1.1 km²) and Irajá were snapped to small side streams. São João de Meriti
   only reached its river at exactly the 1,500 m limit.
2. **The DEM routes the Macacu into the Caceribu channel.** In BC25, the Macacu meanders north to
   the Guapi-Macacu mouth (Delft cell `rio_guapi_macacu`). On the 30 m DEM, the large flat lets
   accumulation follow a southern path into the Caceribu channel. This produces the single
   2,229 km² outlet, and `rio_guapi_macacu` receives only 134.7 km². This is the case C3 (burning)
   anticipated in D012. See `docs/audit/figures/phase2_pilot_v1_lowlands.png`, right panel:
   orange/red = DEM streams > 2 km², cyan = BC25 named rivers.
3. **Delft splits one DEM mouth into two boundaries.**
   - Iguaçu and Sarapuí share the same tidal channel; in BC25 the Sarapuí canal joins the Iguaçu
     near the mouth.
   - `canal_de_mage` and `rio_roncador` snapped to the same cell.

   Assigning one DEM catchment to two Delft boundaries needs an explicit split rule.
4. **Total contributing area.** 4,076 km² is of the order of commonly quoted values for the
   Guanabara basin (~4,000 km²). That figure is not yet sourced from the user's library or an
   official reference (D008 pending), so this is not a validation.
5. **Breaching side effects in the Baixada (not yet checked).** Breaching through road and rail
   embankments in the Baixada has not yet been checked against BC25 culverts/channels.

## Proposals for the next run (need approval)
- **P1, outlet assignment along the tidal channel.**
  - Snap each Delft cell to the estuary terminal cell with the largest accumulation that is
    connected to it *through the estuary mask* (path inside the water polygon, max ~3 km),
    instead of a straight-line radius.
  - A Delft cell with no own DEM river gets an explicit `shares_with` entry in the outlet
    inventory.
- **P2, splitting shared mouths.**
  - Where two Delft boundaries share one DEM mouth (Iguaçu/Sarapuí; Roncador/Canal de Magé), split
    the flow by the areas of their own sub-catchments above the confluence, delineated at BC25
    confluence points.
  - Alternative: assign everything to one boundary and leave the other at zero or at the Delft
    constant Q.
- **P3, burning (C3) of selected BC25 main channels only** (e.g. Macacu, Guapimirim/Guapi-Macacu,
  Caceribu, Iguaçu, Sarapuí, Estrela, Meriti).
  - Lower the DEM along the rasterised lines by a fixed depth (trial 5 m, sensitivity 2–10 m)
    before breaching.
  - Burning all 262k reaches is not proposed, because misaligned small lines would cut false
    channels.
- **P4, a second-run checks table:** per-outlet area vs BC25-derived sub-basin topology, plus the
  fraction of BC25 main channels within 60 m of a DEM stream.

## Open items
- BC25 licence: not stated in the technical note; IBGE terms of use still to be checked (D013).
- Supplementary reference for the total basin area (D008).
