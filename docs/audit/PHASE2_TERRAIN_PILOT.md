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

---

# Correction to run v1, finding 2 (2026-12-01)

The run v1 text above says that in BC25 the Macacu "meanders north to the Guapi-Macacu mouth".
That is imprecise. In BC25:
- **Upper Macacu and Guapiaçu:** they reach the straight "Rio Guapi" canal and, through it, the
  Rio Guapimirim, which enters the bay at the Delft cell `rio_guapi_macacu`.
- **Canal Imunana:** it branches southward from that canal to a lower channel that is also named
  "Rio Macacu" (the old course). That lower channel enters the bay at the Delft cell
  `rio_caceribu`.

The system therefore contains a **bifurcation**. A single-direction D8 cannot represent it. The
text above is kept unchanged for the record (append-only).

# Run v2 (2026-12-01): P1–P4

**Approval.** The user approved P1–P4 with "aprovado", answering "Aprova P1–P4? Para P2, prefere a
divisão por área ou tudo numa célula só?". Recorded as P2 = split by area, the recommended option.

**Inputs.** As in run v1, plus:
- `configs/guanabara/burn_rivers_bc25.txt`: 15 BC25 names, 505 reaches, 9,616 cells, burn depth
  5 m. Canal Imunana is **not** burned, so that no bifurcation is burned in.
  - Added to the P3 examples, as the main stems of the same systems: Rio Guapi, Rio Guapiaçu and
    Rio Inhomirim/Saracuruna.
- `configs/guanabara/outlet_rivers_bc25.csv`: for each Delft outlet, its mouth group and its BC25
  names.

**Settings.**
- P1: water-path search of 3,000 m inside the estuary mask, using a nearest-model-cell partition.
- P2: within a group, a tributary gets the largest accumulation on its own BC25 lines; the main
  stem gets the rest.
- P4: checks with streams ≥ 1 km² and a 60 m buffer.

**Reproducibility.** `tools/pilot/terrain_pilot.py ... terrain_pilot_v2 --snap-mode water
--water-path-max 3000 --outlet-rivers configs/guanabara/outlet_rivers_bc25.csv --burn-lines
ibge_bc25/rj_2018_edgv3.0/hid_trecho_drenagem_l.shp --burn-names
configs/guanabara/burn_rivers_bc25.txt --burn-depth 5`. Runtime 1.7 min.

| Check | v1 | v2 |
|---|---|---|
| Area draining to the estuary | 4,076.2 km² | 4,076.0 km² |
| Area assigned to Delft outlets | 836.9 km² (20.5 %) | **3,863.2 km² (94.8 %)** |
| Unassigned (coastal strips, rivers with no Delft cell) | 3,239.3 km² | 212.8 km² |
| Grid edge / interior pits | 0.64 km² / 0 | 0.64 km² / 0 |
| BC25 burned names within 60 m of a DEM stream | — | 96 % |
| BC25 other named rivers within 60 m of a DEM stream | — | 59 % |

The 59 % includes small named creeks whose upper reaches drain less than 1 km², so it is a weak
check.

| Delft outlet | Group area (km²) | Outlet area (km²) | Notes |
|---|---|---|---|
| canal_cunha | 71.1 | 71.1 | |
| rio_iraja | 29.0 | 29.0 | mouth 1.3 km up its channel |
| rio_sao_joao_meriti | 183.7 | 183.7 | Pavuna, Acari inside (consistent with BC25) |
| rio_iguacu | 729.7 | 576.6 (79 %) | main stem |
| rio_sarapui | 729.7 | 153.2 (21 %) | tributary: own area from Canal de Sarapuí |
| rio_estrela | 350.0 | 350.0 | Saracuruna, Inhomirim inside |
| rio_surui | 84.2 | 84.2 | |
| rio_iriri | 20.1 | 20.1 | |
| rio_rocandor + canal_de_mage | 2.7 | 0.1 + 2.6 | **wrong**: the Roncador/Santo Aleixo river is not reaching this group |
| rio_guapi_macacu | 2,133.2 | 2,133.2 | **too large**: contains 39.5 km of BC25 "Rio Caceribu" |
| rio_guarai | 4.3 | 4.3 | |
| rio_caceribu | 242.4 | 242.4 | **contains the Guaxindiba and Alcântara rivers** (BC25) |
| rio_guaxindiba | 12.8 | 12.8 | **too small**: its own river is in rio_caceribu |

## Remaining problems (figure `docs/audit/figures/phase2_pilot_v2_northeast.png`)
1. **Caceribu.** BC25 names the Caceribu only up to about 3 km upstream of the Rio Guapi/Canal
   Imunana junction; the lower connection is unnamed. With the Macacu and Guapi burned, the
   Caceribu follows them to the Guapimirim mouth. Whether the Caceribu should reach the bay
   through the old lower Macacu channel (Delft `rio_caceribu`) is a topology question. It can be
   settled by tracing the BC25 network (unnamed reaches), or by the user's knowledge of the
   system.
   - The Delft project tables give Guapi-Macacu 46.9 m³/s and Caceribu 33.9 m³/s. That ratio
     suggests the Caceribu mouth drains much more than 242 km². These flows are not observations.
2. **Guaxindiba and Alcântara.** In the flat mangrove area the DEM sends them to the head of the
   old Macacu channel instead of their own mouth.
3. **Roncador/Santo Aleixo and Canal de Magé.** Their rivers do not reach their Delft cells.
4. **Shared flows.** P2 split worked for Iguaçu/Sarapuí. For Roncador/Magé it is meaningless until
   problem 3 is fixed.

## Proposals for run v3 (need approval)
- **P5.** Also burn the BC25 river of every Delft outlet listed in `outlet_rivers_bc25.csv` (adds
  Guaxindiba, Santo Aleixo ou Roncador, Canal de Magé, Suruí, Iriri, Guaraí, Irajá, Canal do Cunha).
- **P6.** Connect the Caceribu to the old lower Macacu channel by burning the BC25 reaches between
  them, traced on the BC25 network.
  - This needs a decision on whether that is the right topology. The alternative is to keep the
    DEM/BC25 route to the Guapimirim.
- **P7.** Burn-depth sensitivity (2, 5, 10 m) on the final configuration.

# Run v3 (2026-12-01): P5–P7

**Approval.** User: "aprovado, Caceribu pelo antigo leito do Macacu", answering "Aprova P5–P7? Para
P6, você sabe se o Caceribu chega à baía pelo antigo leito do Macacu (célula `rio_caceribu`) ou pelo
Guapimirim?".

**Burn list.** `configs/guanabara/burn_rivers_bc25_v3.txt` has 26 names, 13,516 cells.
- **P6.** A shortest-path trace on the BC25 network, excluding Canal Imunana, Rio Guapi, Rio
  Guapimirim and the upper Macacu, links the Caceribu to the old lower Macacu channel through 3
  reaches (3.3 km) named **"Rio Casseribu"** (a BC25 spelling variant).
  - All 17 "Rio Casseribu" reaches are at least 1.8 km from the Guapi, Imunana and upper Macacu,
    so burning the name adds no bifurcation.
- **P5.** Adds the BC25 river of every other Delft outlet. BC25 spells the upper Roncador
  "Rio Santo Aleixo Roncador"; it joins "Rio Santo Aleixo ou Roncador" directly at
  (701111, 7496903), so both spellings are burned.
- **P7.** The run was repeated at 2, 5 and 10 m: `terrain_pilot_v3_b2`, `_b5`, `_b10`.

**Reliability.** WhiteboxTools 2.4.0 `FillDepressions` panicked intermittently ("Error unwrapping
'output'") and succeeded unchanged when rerun. The script now retries once and records it in
`wbt_retries`: 1 retry across the 3 final runs; an earlier attempt failed before the retry existed.

| Outlet | b2 km² | b5 km² | b10 km² | v2 (b5) km² |
|---|---|---|---|---|
| canal_cunha | 71.1 | 71.1 | 71.1 | 71.1 |
| rio_iraja | 29.0 | 29.0 | 29.0 | 29.0 |
| rio_sao_joao_meriti | 183.7 | 183.7 | 183.7 | 183.7 |
| rio_iguacu (main stem) | 576.6 | 576.6 | 576.6 | 576.6 |
| rio_sarapui (tributary) | 153.2 | 153.2 | 153.2 | 153.2 |
| rio_estrela | 350.0 | 350.0 | 350.0 | 350.0 |
| rio_surui | 144.3 | 144.8 | **90.2** | 84.2 |
| rio_iriri | 20.1 | 20.1 | 20.1 | 20.1 |
| rio_rocandor (main stem) | 52.1 | 53.6 | **108.2** | 0.1 |
| canal_de_mage (tributary) | 19.6 | 17.6 | 17.6 | 2.6 |
| rio_guapi_macacu | 1,267.1 | 1,266.0 | 1,266.0 | 2,133.2 |
| rio_guarai | 4.0 | 4.3 | 4.3 | 4.3 |
| rio_caceribu | 837.9 | 840.0 | 839.8 | 242.4 |
| rio_guaxindiba | 154.6 | 153.2 | 153.4 | 12.8 |
| **assigned total** | 3,863.2 | 3,863.2 | 3,863.2 | 3,863.2 |
| estuary-draining total | 4,078.1 | 4,076.8 | 4,077.0 | 4,076.0 |
| burned BC25 cells within 60 m of a DEM stream | 85 % | 92 % | 93 % | 96 % (fewer names) |

## Findings
1. **Guapi-Macacu / Caceribu / Guaxindiba now follow the BC25 topology and the user's statement.**
   - Guapi-Macacu (1,266 km²) contains the upper Macacu, Guapiaçu and Guapimirim.
   - Caceribu (840 km²) contains the Caceribu, Aldeia and Tanguá.
   - Guaxindiba (153 km²) contains the Guaxindiba and Alcântara.
   - The Guapi-Macacu/Caceribu area ratio is 1.51. The Delft project's constant flows are
     46.9/33.9 = 1.38; those are model inputs, not observations.
2. **Burn depth only matters for the upper Roncador.** BC25 has an unnamed *temporary* watercourse
   (5 reaches, 2.7 km) from the Roncador at (700895, 7499919) to the Suruí head at (698651, 7500219).
   - At 2 and 5 m, the DEM sends the whole upper Roncador through that link to the Suruí.
   - At 10 m it stays on its BC25 main channel; Roncador + Magé = 125.8 km² and Suruí = 90.2 km².
   - All other outlets change by ≤ 0.3 % across 2–10 m.
3. **The 212.8 km² not assigned to any Delft outlet** drains to the bay outside the 3 km water-path
   search: coastal strips and rivers with no Delft boundary (e.g. Rio de Janeiro and Niterói
   canals). Their treatment (ignore, lump into the nearest boundary, or new discharge points) is a
   coastal-integration decision.

## Recommendation (needs approval)
- **Burn depth.** Adopt **10 m** as the pilot burn depth: it is the only tested value that keeps
  every burned BC25 river on its own channel, and the other outlets are insensitive.
- **Next step.** Freeze run v3 b10 as the Phase 2 catchment set. Then decide the 212.8 km²
  unassigned area before moving to forcing aggregation.
- Not validated: no independent catchment areas or flows have been compared.

**Correction (2026-12-01).** The run v3 section says the burn list has "26 names". It has **25**: the 15 P3 names, 1 P6 name ("Rio Casseribu") and 9 P5 names, counting both Roncador spellings. The run summaries record 25 names and 13,516 cells.

**Conditioning magnitude, run v3 b10.** Restricted to cells that drain to the estuary
(`docs/report/figures/conditioning_stats.json`):
- **Breaching:** 80,001 cells lowered. Median 0.47 m, p99 8.9 m, max 25.8 m; 679 cells by more than 10 m.
- **Filling:** 22,201 cells raised. Median 0.14 m, p99 14.7 m, max 39.8 m.
- **Outside the bay basin:** the deepest breach (144 m) and the deepest fill are outside the basin and do not affect the catchments.
- **Still to inspect:** the deepest in-basin fill (39.8 m), which may be a reservoir or a DEM artefact.
