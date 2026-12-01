# Phase 0 — Consolidated findings and gate-0 approval request

Date: 2026-11-30. Status: **PROPOSAL — nothing here is approved.** Evidence files:
`docs/audit/PHASE0_ENVIRONMENT.md`, `docs/audit/PHASE0_TERRAIN.md`, `docs/audit/PHASE0_FORCING_OBSERVATIONS.md`, `references/catalog.csv`, `references/notes/*.md` (incl. `_method_matrix.md`).
Library citations use the catalog ids (e.g. chiew1993). Statements tagged **[supplementary, not in library]** come from general domain knowledge, are not yet backed by a catalogued source, and need approved literature before they can support a decision.

## 1. Key findings
1. **Repository**: bootstrap only; no code to reuse. Base Python 3.9 lacks the geospatial stack; ~119 GiB free disk.
2. **Terrain gate (≤15 m native) is the critical blocker.** No free, whole-basin, compliant DEM was verified. IBGE RJ25 MDE is 20 m surface model (fails). Whole-basin compliant options are TanDEM-X 12 m (DSM, science licence) or WorldDEM Neo 5 m DTM (commercial). Municipal LiDAR (Rio, Niterói) covers only part of the area, and its access is unverified.
3. **Forcing**: ERA5 / IFS open / GFS are 0.25° (~6 cells over the basin); ERA5-Land and IMERG 0.1° (~35 cells). All are coarser than most catchments; accumulation semantics differ per product and are documented. Licences are open (CC-BY) except MARS IFS (not checked).
4. **Observations**: the ANA inventory lists ~25 stations with discharge-measurement periods on Guanabara rivers (upland Macacu/Guapiaçu/Iconha since 1976; urban Sarapuí/Pavuna/Maracanã etc.). Rating curves and series quality are not yet verified. Lowland stations are likely tidal/backwater affected. HidroWebService needs registration. Alerta Rio (33 gauges, 5-min) offers dense urban rainfall; download route unverified.
5. **Literature (6 papers)** supports event vs continuous trade-offs, hourly continuous conceptual structures (herrnegger2015 HBV-type; liu2002 TOPKAPI), daily continuous comparisons (chiew1993) and strict holdout design (loague1985). It **does not cover** GR4J/GR4H, standard HBV, SCS-CN, Muskingum, urban/tropical hourly modelling, regionalisation, DEM conditioning, NWP bias correction, FAO-56 PM, KGE or Delft3D/ROMS coupling. The only tropical evidence (chiew1993, catchment 118106) is negative: no model was acceptable daily and split-sample transfer failed.

## 2. Methodology alternatives (D002) — for discussion
| Option | Description | Library support | Pros | Cons |
|---|---|---|---|---|
| M0 Benchmarks | Runoff coefficient; area-ratio transfer of gauged flow; climatology | loague1985 (simple models competitive) | Transparent; mandatory comparison baseline | Not a predictive hydrograph model |
| M1 Event model | SCS-CN + unit hydrograph + separate baseflow | none (gap) | Familiar, few parameters, ungauged practice | Not continuous; antecedent moisture ad hoc; poor for inter-event freshwater forcing needed by estuary models |
| M2 Lumped/semi-distributed continuous conceptual, hourly | Soil store + ET + quickflow + baseflow + routing per incremental sub-basin. Candidates: HBV-type (herrnegger2015 structure); GR4H/GR5H **[supplementary, not in library]** | herrnegger2015, chiew1993, liu2002 (lumped TOPKAPI) | Continuous mass balance, restartable states, few parameters, fits forecast operations, regionalisable | Needs PET and some gauges; hourly tropical performance unproven; urban fraction needs explicit extension |
| M3 Distributed physically based | TOPKAPI-like grid model | liu2002, moore1991, loague1985 | Uses fine terrain directly; a-priori parameters | Heavy data needs (soils), costly; loague1985 shows poor skill despite physics; identifiability |

**Lead recommendation (for your decision):** M2 as the operational core, with M0 as mandatory benchmarks. Compare at least two M2 structures (HBV-type and GR-type) on gauged basins before choosing. Add an explicit impervious-area fast-runoff component for urban sub-basins. Before choosing, approve supplementary literature (D008). M1/M3 are kept as optional plugins, not as the core.

## 3. Strategy for ungauged catchments (D004) — alternatives
Most of the contributing area (urban Baixada, Niterói/São Gonçalo, diffuse coastal drainage) is ungauged or tidally affected; gauged basins are mostly upland and forested, so transfer to lowland urban basins is an **extrapolation** and must be labelled as such.
| Option | Description | Notes |
|---|---|---|
| U1 Spatial proximity / similarity donors | Transfer calibrated parameter sets from the most similar gauged basins (area, slope, land cover, impervious fraction, rainfall) | Simple; ensemble of donors gives spread |
| U2 Regional regression of parameters | Parameters as functions of catchment descriptors | Needs more gauged basins than are likely usable |
| U3 Joint/regional calibration | Calibrate shared parameter relations across all gauges at once | More robust with few gauges; more complex |
| U4 A-priori parameters | From soil, land cover, impervious fraction | No calibration; large uncertainty |
| U5 Area-ratio scaling of observed Q | Benchmark only | Ignores rainfall and land-cover differences |

**Lead recommendation (for your decision):** U1 combined with U3, with a multi-donor ensemble for uncertainty; U5 and M0 as benchmarks. Evaluate all of these by leave-one-basin-out pseudo-ungauged tests on usable gauges. Validate urban sub-basins separately (Sarapuí, Pavuna, Maracanã, Faria-Timbó), if rating curves prove usable. Where no valid discharge exists, outputs are labelled **unvalidated scenarios**.

## 4. Proposed phased implementation plan
| Phase | Scope | Exit criteria (thresholds to be proposed and approved before tests) |
|---|---|---|
| 0 (now) | Audit, catalog, alternatives | You approve or reject D001–D010 |
| 1 Data | Accounts; **small samples first**: one GRIB field per forcing product; ANA metadata and series for ~5 candidate stations; RJ25 single sheet for comparison only; terrain acquisition per D001 | Manifests with sha256/licence; rating curves and tidal flags inspected; storage budget respected |
| 1b Skeleton (in parallel, no science) | `pyproject`, locked env, config schema (pydantic), provider/model protocols, CLI stubs, provenance manifest, synthetic tests (accumulation de-bucketing, NaN≠0) | Tests pass in a clean env; Guanabara only in `configs/` |
| 2 Terrain pilot | Conditioning, outlets, nested incremental basins, diffuse coastal zone; compare with BC25/BHO | Area closure, topology, manual QC maps |
| 3 Forcing | Fractional weighting, de-accumulation, PET, gauge evaluation, bias-correction proposal | Real-sample and synthetic tests; gauge skill reported |
| 4 Engine | One minimal continuous baseline (approved structure) + benchmarks | Mass balance, restart equivalence, nonnegativity, timestep convergence |
| 5 Calibration / regionalisation | Temporal holdouts, leave-one-basin-out, ensembles | Metrics and failure cases published |
| 6 Export | CSV/CF-NetCDF; Delft3D-4 and ROMS adapters checked against your model samples; second synthetic estuary config | Volume conservation; zero core changes for the 2nd case |
| 7 Review / release | Independent review, clean-env reproduction | Your approval for release and any push |

## 5. Limitations of this audit
- No data were downloaded; coverage, rating curves and accumulation semantics marked U remain to be confirmed on samples.
- Terrain search does not prove absence of state or municipal LiDAR; formal requests are needed.
- Basin area (~4,080 km²) is from a secondary source.
- Scanned PDFs (loague1985, moore1991, chiew1993) were partly OCR-limited; specific tables and equations are flagged in their notes.
