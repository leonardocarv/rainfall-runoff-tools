# D012 — Terrain engine, grid and DEM conditioning (Phase 2)
- Date proposed: 2026-11-30
- Status: **approved** 2026-12-01 (see addendum; originally proposed 2026-11-30)
- Evidence: docs/audit/PHASE2_TERRAIN_INPUTS.md; conda-forge metadata checked 2026-11-30 (no installation).

Citations marked [S] are supplementary literature outside the user's library. They have not been catalogued and must be verified before use (D008 is still pending).

## Context
- **Base DEM:** ANADEM v1 (D001), in geographic WGS 84 at ~29.8 × 27.7 m.
- **Bay:** about 0 m in the DEM, not nodata.
- **Lowlands:** Baixada Fluminense and the Guapimirim mangroves are very flat, and many rivers are canalised.
- **Outlets:** 14 Delft river cells (D005) at the bay edge.
- **Spec baseline:** D8 flow directions, flow accumulation in m², nested incremental basins, and diffuse coastal drainage represented explicitly.

## A. Engine (conda-forge, Python 3.12 builds available)
| Option | Version / licence | Strengths | Weaknesses |
|---|---|---|---|
| A1 WhiteboxTools | 2.4.0, MIT | One binary called through a subprocess; least-cost breaching, fill, stream burning, D8/D∞/FD8, pour-point snapping, watersheds, subbasins, stream order | External binary (version must be pinned); file-based workflow |
| A2 pysheds | 0.5, GPL-3.0-or-later | Pure Python/numba, in-memory, D8/D∞/MFD, pit/depression fill, flat resolution, catchment per outlet | GPL; fewer conditioning options (no least-cost breach) |
| A3 TauDEM | 5.3.8, GPL-3.0-only | MPI, robust on large grids, D8/D∞, threshold streams | GPL; separate executables; fill only |
| A4 richdem | 2.4.3, GPL-3.0-only | Priority-flood fill/breach, flat resolution | No outlet-based delineation; GPL |

Licence note: the project licence is not yet defined. Importing a GPL Python library (A2, A4) may impose GPL terms on distribution. Calling an executable (A1 MIT, A3 GPL) through a subprocess is the less entangled option. To be checked with the user.

## B. Working grid
- **B1:** keep the native geographic grid and compute cell areas per row (geodesic). No resampling, but some tools assume square projected cells.
- **B2:** reproject once to EPSG:32723 at 30 m with bilinear interpolation. This is a derived grid at spacing ≥ native, documented as reprojected, **never called native**. Metric areas and lengths work in every tool.

## C. Conditioning
| Option | Description | Risk |
|---|---|---|
| C1 | Fill only (priority-flood [S] Barnes et al. 2014) | Large artificial flats in the Baixada and mangroves |
| C2 | Least-cost breaching with fill of residual pits ([S] Lindsay 2016) | Can cut through real ridges if unconstrained |
| C3 | C2 + burning of official hydrography (IBGE BC25 1:25,000) | Needs a separate source approval and download; misaligned lines burn wrong channels |
| Bay mask (with any option) | Estuary polygon cells set as the drainage sink. Narrow canalised reaches (width below a threshold) are either (i) removed from the mask so that rivers reach the bay at the Delft cells, or (ii) kept as tidal water | (ii) moves outlets inland, away from the Delft boundary cells |
| Flats | Gradient towards lower terrain ([S] Garbrecht & Martz 1997), or the engine's built-in method | — |

## Lead recommendation (not adopted)
- **Engine:** A1 WhiteboxTools 2.4.0, pinned in the lock.
- **Grid:** B2.
- **Conditioning:** C2 plus the bay mask with option (i), removing reaches narrower than about 100 m. Then D8 baseline with a comparison against D∞ on a sub-area.
- **C3 (burning):** only after the IBGE BC25 source is approved separately. I would ask for that approval next, because canalised rivers in the Baixada are the main risk.

To be proposed later, with evidence from the pilot (not set now):
- drainage threshold area (sensitivity runs);
- maximum outlet snapping distance;
- acceptance checks (area closure, divides off the bounding-box edge, comparison with BC25/BHO).

## Approval
pending — approval cannot be inferred from silence.

## Addendum 2026-12-01: project licence
User, answering "Licença do projeto: MIT, GPL ou ainda indefinida?": "Pode fazer licença indefinida".
The project licence stays **undefined** (no LICENSE file is added). Consequence for this proposal: keep the licence choice open by not importing GPL Python libraries (A2 pysheds, A4 richdem) into the package; a GPL tool, if ever needed, is called as a separate executable. This favours A1 (MIT) but does not approve D012, which remains **pending**.

## Addendum 2026-12-01: approval
Question put to the user: D012 as recommended (WhiteboxTools; derived EPSG:32723 30 m grid; least-cost breaching with residual fill; bay as sink; canal reaches narrower than ~100 m removed from the mask, option (i)) — "Aprova assim, ou prefere a opção (ii) para os canais?"
User: "Canais opção 1, hidrografia pode usar o ibge".
Recorded as **approved**: A1 WhiteboxTools, B2, C2 + bay mask option (i), D8 baseline with D∞ comparison. The reply chose option (i) between the two offered alternatives ("assim" vs option (ii)); if the user meant only the canal choice, this record is to be corrected. C3 (burning) becomes possible because the IBGE BC25 source was approved in the same reply (D013); the burning method itself (depth, which layers) is still to be proposed with pilot evidence. Not set: drainage threshold, snapping distance, acceptance checks.

## Addendum 2026-12-01: pilot run v1
whitebox_tools 2.4.0 (conda-forge, py312hc767a74_4) added to environment.yml and the lock (no other package changed). Pilot results and proposals P1–P4 (outlet assignment through the estuary mask, splitting shared mouths, selective BC25 burning, checks) in docs/audit/PHASE2_TERRAIN_PILOT.md; they need approval before run v2.

## Addendum 2026-12-01: P1–P4 approved, run v2
User: "aprovado" (P1–P4; P2 recorded as split by area, the recommended option). Run v2 assigns 94.8 % of the estuary-draining area to Delft outlets; remaining routing problems (Caceribu, Guaxindiba, Roncador/Magé) and proposals P5–P7 in docs/audit/PHASE2_TERRAIN_PILOT.md. The run v1 description of the Macacu in BC25 was corrected there (bifurcation at Canal Imunana).

## Addendum 2026-12-01: P5–P7 approved, run v3
User: "aprovado, Caceribu pelo antigo leito do Macacu". Run v3 (26 burned BC25 names incl. "Rio Casseribu" link and both Roncador spellings; depths 2/5/10 m) in docs/audit/PHASE2_TERRAIN_PILOT.md. Recommendation pending approval: burn depth 10 m (only depth keeping the upper Roncador on its channel); freeze v3 b10 as the Phase 2 catchment set.

## Addendum 2026-12-01: correction
The run v3 addendum says "26 burned BC25 names"; the correct count is 25 (see docs/audit/PHASE2_TERRAIN_PILOT.md, correction note).

## Addendum 2026-12-01 — freeze
User 2026-12-01 ("4. ok"): the 10 m burn depth is approved and run `terrain_pilot_v3_b10` is
frozen as the Phase 2 catchment set. The treatment of the 213 km² without a Delft3D boundary
remains open.
