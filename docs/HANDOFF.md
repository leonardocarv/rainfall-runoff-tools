# Current handoff
Status: Phase 0 audit delivered 2026-11-30 (see session entry below); D006, D009, D010 and D011 approved 2026-11-30; D001–D005, D007, D008 awaiting approval. Work is on branch phase0-audit (not merged, not pushed). No scientific decision approved. User requirement: generic estuary rainfall–runoff toolkit; first case Guanabara; terrain native <=30 m (relaxed from 15 m, D011 2026-11-30); IFS/ERA5/GFS forcing; user library review. Open blockers: article path, verified terrain coverage, discharge records, target dates and export version. 
## Session entry template (append; do not erase history)
- UTC / session / git revision:
- Objective / gate / approved decision IDs:
- Files changed / commands / tests (actual outcomes):
- Data acquired (manifest IDs) / references read (page citations):
- Scientific results / limitations / failed checks:
- Proposed decisions / questions for user:
- Remaining tasks / exact restart command:
- Review status / commit hash (if any):

## Session 2026-11-30 — Phase 0 audit
- UTC / session / git revision: 2026-11-30; Claude Code lead session; HEAD 2cc8326 (uncommitted working tree).
- Objective / gate / approved decision IDs: Gate 0 audit; **no decisions approved**.
- Files changed: created docs/audit/PHASE0_{ENVIRONMENT,TERRAIN,FORCING_OBSERVATIONS,PROPOSAL}.md; docs/decisions/2026-11-30_D001…D010_*.md; references/catalog.csv (6 rows); references/notes/{sitterson2018,loague1985,moore1991,chiew1993,herrnegger2015,liu2002,_method_matrix}.md; updated DECISIONS.md table. No code, no packages installed, no commits.
- Commands / tests: read-only environment inspection; PDF text extraction to scratchpad; web documentation/metadata lookups; sha256 of PDFs re-verified by lead. No tests exist yet.
- Data acquired: none (no rasters, GRIB or time series downloaded). Metadata only: GRIB .idx inventories, ANA station inventory XML (scratchpad, not in repo).
- References read: all 6 library PDFs; scanned PDFs partly OCR-limited (see notes).
- Scientific results / limitations: terrain gate currently FAILS for free sources (RJ25 = 20 m DSM); whole-basin compliant options are TanDEM-X 12 m DSM (science licence) or WorldDEM Neo 5 m DTM (commercial); municipal LiDAR partial and unverified. ~25 ANA stations with discharge periods (rating curves unverified; lowland ones likely tidal). Library lacks GR4J/GR4H, SCS-CN, regionalisation, DEM conditioning, NWP bias correction, Delft3D/ROMS.
- Proposed decisions / questions for user: D001–D010 (see docs/audit/PHASE0_PROPOSAL.md).
- Blockers: compliant DEM; ANA HidroWebService credentials; CDS licence acceptance; Earthdata/INMET accounts; INEA/Alerta Rio agreements; user's Delft3D-4/ROMS sample configs; supplementary literature; git attribution confirmation.
- Remaining tasks / restart: after user approvals, start Phase 1 (samples-first acquisition) and Phase 1b (package skeleton + synthetic tests). Restart: `claude` at repo root, read docs/HANDOFF.md and docs/audit/PHASE0_PROPOSAL.md.
- Review status / commit hash: independent review of the audit not yet run; nothing committed.
- 2026-11-30 addendum: at user request, D009 revised. The flat 50 GiB was an unjustified round margin; replaced by an itemised estimate (~7–8 GB persistent raw) and proposed budget raw ≤15 GB, processed ≤15 GB, cache ≤10 GB, ceiling 40 GB; point clouds and forecast archives need item-specific approval. Status remains **proposed**. The user asked for the record to be updated, which is not an explicit approval of the budget.
- 2026-11-30 addendum: user approved revised D009 with the reply "Aprovado". Scope: storage budget (raw ≤15 GB, processed ≤15 GB, cache ≤10 GB, 40 GB ceiling) and samples-first policy; it does not approve any dataset or download.
- 2026-11-30 addendum: user relaxed the terrain threshold ("Vamos relaxar o D001, use até 30m") → D011 approved; SPECIFICATION, ROADMAP, guanabara config and D001 updated (append-only). D001 source choice still proposed. Open question: whether 1″ products (~30.9 m N–S at 23°S) count as ≤30 m.
- 2026-11-30 addendum: user authorised two terrain samples ("sim, pode baixar as duas amostras"). Downloaded IBGE RJ25 sheet 27452-NE (548 KB), the RJ25 index and the released/classified-sheet list, and a 5.8 MB byte-range subset (9 internal tiles) of the ANADEM v1 23K tile. The full tile is 2.05 GB and was not downloaded. Record: docs/audit/PHASE1_TERRAIN_SAMPLES.md; helper: tools/audit/fetch_tiff_tiles_by_range.py. Findings: RJ25 averages 12 m above ANADEM (+2.8 m in the lowlands, ~+16–18 m on slopes), consistent with a surface model vs a terrain model; RJ25 is Int16 with 1 m quantisation and a 1 m minimum (artificial flats); the RJ25 file CRS is EPSG:32723, not SIRGAS 2000; ANADEM grid is 0.000269° (~29.8 × 27.7 m at the site) but derived from 1″ GLO-30; ANADEM data licence unstated; base geopandas broken. D001 still proposed.
- 2026-11-30 addendum: read the RJ25 classified-sheet map. 17 of the 19 flagged sheets are now downloadable from the FTP. 2744-4-SE and 2745-3-SO (Tijuca massif / Zona Sul / Jacarepaguá) are missing from the index and the FTP (404), which leaves a partial RJ25 gap in the Guanabara basin (Tijuca north slopes). Details in docs/audit/PHASE1_TERRAIN_SAMPLES.md.
- 2026-11-30 addendum: user: "Pode avançar com esses dados. Pode deixar em uma branch separada, depois fazemos o merge. Siga o meu padrão de commit messages". Recorded D006 and D010 as approved. Created branch phase0-audit; the bootstrap zip is now git-ignored. The phrase "com esses dados" is NOT recorded as approval of a D001 source or of the 1″ question; this needs explicit confirmation.
- 2026-11-30 addendum: D006 executed. Created conda env `rainfall-runoff` (conda-forge, Python 3.12.16, 1.3 GB) with environment.yml and an exact conda-linux-64.lock; imports verified and EPSG:31983 transform verified via `conda run`. Pitfall: running the env python without activation inherits base PROJ_DATA. Next: Phase 1b skeleton needs explicit go-ahead (gate 0 not fully approved).
- 2026-11-30 addendum: user authorised Phase 1b skeleton ("Yes", answering "Shall I start Phase 1b?"). Scope: pyproject, config schema, protocols, CLI, provenance, storage check, generic de-accumulation utilities and synthetic tests. No scientific method or data provider selected. D001 source and the D006 confirmation remain unanswered.
- 2026-11-30 addendum: Phase 1b skeleton implemented. It contains pyproject, src/rainfall_runoff (config schema, provenance/storage, generic de-accumulation, model and provider protocols, water-balance checks, `rrt` CLI with validate-config and storage) and tests (70 passed; ruff and mypy --strict clean). The independent review found 3 major and many minor issues; all were fixed or justified in docs/audit/PHASE1B_REVIEW.md. The Guanabara config now uses paths relative to the config file and carries the D009 storage section. Next: user decisions D001 (source; 1″ question), D002–D005, D007, D008; confirm D006.
- 2026-11-30 addendum: user answered: (1) 1″ products accepted (D011 addendum); D001 source still to confirm (ANADEM recommended). (2) D006 confirmed. (3) D003, D005 and D007 adopted provisionally as in the Delft model (ERA5 hindcast, GFS forecast, no bias correction, EPSG:32723, d3dops river-spec contract); D002, D004, D008, PET and ROMS have no Delft counterpart and stay pending. (4) ANA credentials not available. Outlet candidates come from the 14 Delft river boundaries (configs/guanabara/outlets_delft3d.csv; unverified model cells). Config gained forcing.forecast_provider. Details: docs/audit/DELFT3D_INTEGRATION.md. Next: confirm D001 source, then the ERA5 sample (D003, within D009 budget) and the Phase 2 terrain pilot.
- 2026-11-30 addendum: user "Yes to both": D001 source approved (ANADEM v1 base, RJ25 comparison only; conditioning pending), and a one-month ERA5 sample authorised.
- 2026-11-30 addendum: ERA5 sample fetched (Jan 2024, tp, 143 KB, sha256 in docs/audit/FORCING_SAMPLE_ERA5.md). The GRIB encodes 1 h windows from 06/18 UTC bases (steps 0-1 … 11-12), so the record valid at 00 UTC is the previous day 23-24 h. De-accumulation: 744 contiguous 1 h intervals, no flags. cdsapi 0.7.7 added to env and lock. 71 tests pass. Delft helper rewritten (identical output).
- 2026-11-30 addendum: user "Pode seguir" to: (1) estuary polygon from the Delft model land boundary (.ldb), (2) ANADEM tile subset for the whole basin plus buffer (~40-60 MB, D009), (3) prepare (not execute) the terrain-engine and conditioning proposal.
- 2026-11-30 addendum: built the estuary polygon from the Delft .ldb (mouth 1,622 m, water 357.3 km², 27 islands; it includes narrow canal reaches). Fetched the ANADEM basin subset (96 tiles, 52.4 MB, 0 hash mismatches; the bay is ~0 m, not nodata). D012 proposal written (engine/grid/conditioning; recommendation WhiteboxTools + EPSG:32723 30 m derived grid + least-cost breach + bay mask). Awaiting user approval of D012 and of the IBGE BC25 hydrography source.
- 2026-12-01 addendum: user: "Pode fazer licença indefinida". Project licence left undefined (no LICENSE file); to keep it open, GPL Python libraries are not imported into the package (D012 addendum). D012 itself and the IBGE BC25 hydrography source are still awaiting approval.
- 2026-12-01 addendum: user: "Canais opção 1, hidrografia pode usar o ibge". D012 recorded as approved (WhiteboxTools, derived EPSG:32723 30 m grid, least-cost breach + bay mask, canals option (i)). D013 created: IBGE BC25_RJ hydrography source approved; survey done (EDGV 3.0 shapefile zip 2.05 GB with byte ranges; hydrography layers 129 MB compressed; licence not stated in the technical note). Download plan (byte-range fetch of 4 hid_* layers, ~116 MB) awaits approval. Next: Phase 2 terrain pilot (install whitebox_tools 2.4.0 into env and lock).
- 2026-12-01 addendum: user "Pode seguir" (BC25 download + Phase 2 pilot). whitebox_tools 2.4.0 installed (env + lock). BC25 4 hydrography layers fetched by byte range (115.9 MB, CRC verified). Pilot v1 (tools/pilot/terrain_pilot.py; docs/audit/PHASE2_TERRAIN_PILOT.md): 4,076 km² drain to the bay, 0.64 km² to the grid edge, 0 pits; but only 837 km² assigned to the 14 Delft cells because Delft cells sit at the seaward end of tidal channels (snap fails) and the DEM routes the Macacu into the Caceribu channel. Proposals P1–P4 await approval. Not validated.
- 2026-12-01 addendum: user "aprovado" (P1–P4). Pilot v2: BC25 burning (15 names, 5 m), water-path snapping (3 km), split of shared mouths by area. Assigned area 20.5 % → 94.8 % of 4,076 km². Problems: Caceribu routed to Guapi-Macacu, Guaxindiba/Alcântara into the Caceribu mouth, Roncador/Magé not reached. Corrected run v1 statement on Macacu (BC25 bifurcation at Canal Imunana). Proposals P5–P7 await approval. Independent review of the pilot code not yet run.
- 2026-12-01 addendum: user "aprovado, Caceribu pelo antigo leito do Macacu" (P5–P7). Pilot v3: Caceribu linked to the old lower Macacu via BC25 "Rio Casseribu"; P5 burns every Delft outlet's river (both Roncador spellings). Areas at 10 m: Guapi-Macacu 1,266, Caceribu 840, Iguaçu 577, Estrela 350, Meriti 184, Sarapuí 153, Guaxindiba 153, Roncador 108, Suruí 90, Cunha 71, Irajá 29, Iriri 20, Magé 18, Guaraí 4 km²; 212.8 km² unassigned. Only the upper Roncador is depth-sensitive (goes to the Suruí at 2–5 m through a BC25 temporary link). WhiteboxTools FillDepressions panics intermittently; one retry added and logged. Awaiting approval: 10 m burn depth, freeze v3 b10, treatment of the unassigned 212.8 km².
- 2026-12-01 addendum: user asked for a compiled LaTeX report (methodology, data, everything done) with high-end figures for presentation; approval of the 10 m burn depth deferred by the user until they evaluate. Written docs/report/report.tex (English, per project docs rule), 13 figures + TikZ workflow from tools/report/make_figures.py, tables from tools/report/make_tables.py; compiled with tectonic (19 pages). PDF and figures are git-ignored (regenerable). Also corrected: run v3 burn list has 25 names (not 26); D013 status updated (download approved and executed); conditioning statistics restricted to the bay basin (max breach 25.8 m, max fill 39.8 m to inspect).
- 2026-12-01 addendum: user: "aprovado GR4H, use Penman-Monteith calculada com variáveis do ERA5, aprovo ERA5 e ponderação dos dados". D002 GR4H approved (HBV comparison and impervious component still pending); D003 PET = FAO-56 PM hourly from ERA5, ERA5 13 months 2023-01..2024-01 (8 vars), fractional area weighting approved. Goal: illustrative, uncalibrated discharge in the report.
- 2026-12-01 addendum: user asked for the discharge section in the report now ("ponha a seção de vazão") and an hourly figure. Report compiled (26 pages) with section 7 from the PRELIMINARY run runs/discharge_test_202301 (January 2023 only, 14-day warm-up, 50 members), flagged in the text by \dqRunNote. Hourly event figure added (fig19). ERA5 13-month download in progress (1/13 done; 5 requests queued at CDS). Next: run discharge_pilot.py for 2023-01..2024-01 (warm-up to 2023-09-01, 300 members), regenerate figures/tables, recompile.

## 2026-12-01 — ANA observations and first independent comparison (D014)
- ANA HidroWebService client (`tools/audit/ana_hidroweb.py`); credentials in `.ana.env`
  (git-ignored). The credentials were shown once in the session transcript by a failed
  redaction; user advised to change the password.
- No observed discharge in HidroWeb for Jan 2023 in these rivers; Parque Ribeira 59240000
  daily discharge complete for 2018 (approved gauge/period).
- ERA5 via the CDS time-series product (verified identical to the standard product, Jan 2023);
  2017–2018 in `data/raw/era5/timeseries_8var`. `discharge_pilot.read_var` merges both products.
- `tools/pilot/gauge_comparison.py` → `runs/gauge_59240000_2018`; report Section 7.3, Fig. 20,
  Tables 7–8 (appendix B). Results: volume +36 %, ~1 day late, too little baseflow, KGE 0.21.
- CDS standard queue: only Feb 2023 still queued (Jul/Aug 2023 and 2018 cancelled); the
  sequential script (scratchpad `era5_seq.sh`) is still waiting. Remaining 2023 months could be
  fetched through the time-series product (not yet done; user to decide).
- Next: ANA rain gauges for a forcing check; X4 bounds for small catchments; D004 calibration.

## 2026-12-01 — approvals "todos aprovados": 2023 ERA5, rain check, X4 from tc
- ERA5 2023-02-01..2024-02-01 via the time-series product (one request, seconds). The standard
  queue still holds Feb 2023 (job 67b265be); a blanket cancel of CDS jobs was blocked by the
  auto-mode classifier, so it was left queued; the scratchpad sequential script may still be
  waiting and is harmless (existing targets are skipped by design only for GRIB names).
- Rain check (D014 addendum): ERA5 is 19 % below the gauges at Parque Ribeira 2018.
- X4 bounds from Kirpich tc (D002 addendum); full pilot `discharge_pilot_v1` run
  (Sep 2023–Jan 2024 analysis, 300 members): bay total median 78 (71–94) m3/s vs Delft 150.8.
- Report: 32 pages; Section 7 updated (tc rule, full period), 7.3 rain check (Fig. 21) and X4
  table (Table 8). `make_figures.py`/`make_tables.py` regenerate everything.
- Next: calibration (D004) with X2 free at Parque Ribeira; impervious component; INEA data
  (needs approval); independent review before declaring any phase complete.

## 2026-12-01 — calibration with X2 free (D004 addendum)
- Split-sample calibration at Parque Ribeira: validation KGE 0.58 (uncalibrated 0.21), NSE 0.10,
  bias +10 %. X2 negative but small (−40 to −68 mm/yr). X4 at lower bound (unidentifiable
  from daily data). 2015 vs 2016 volume contrast not reproducible from ERA5.
- Report: Section 7.4 (Fig. 22, Table 9); 34 pages.
- Next: rating-curve history and rain gauges for 2015–2016; gauge-adjusted rainfall proposal;
  then regionalisation (D004). Independent review still pending.

## 2026-12-01 — bias test, INEA data (D016), land cover (D015), 2023 check at INEA gauges
- Bias-correction test (D003): validation KGE monthly 0.51, QM 0.53, gauges 0.45 vs ERA5 0.58;
  X2 at its −2 bound in all three; no correction adopted.
- INEA public Drive (D016): 53 files, 863 MB; daily discharge for 15 gauges in
  `data/processed/inea_daily_q`. ANA/INEA conflict in 2016 at Parque Ribeira.
- Land cover (D015): user approved GHSL GHS-BUILT-S + ESA WorldCover instead of MapBiomas.
  Fetched with `tools/audit/http_fetch.py` (89 MB, CC BY 4.0). Built fractions per outlet with
  `tools/pilot/impervious_fraction.py` → `runs/impervious_v1` (GHSL roofs only 0.075 overall,
  WorldCover 0.153; up to 0.36/0.82 in the west). Model formulation still to approve.
- D004 addendum: calibration without 2016 worse (X1, X2 at bounds); 2023 at CEDAE and Japuíba
  underestimated by 21–61 % with every parameter set. `gauge_comparison.py` reads INEA CSV and
  takes `--params-from` (transfer test).
- Mistake caught: one no-2016 calibration was run with wrong coordinates (0.23 km2 traced); the
  run was deleted and redone. Tools have no area-ratio guard yet (to add).
- Next: ERA5 vs INEA 15-min rain in 2023; impervious formulation proposal; report update;
  independent review still pending. CDS Feb 2023 standard job still queued.

## 2026-12-01 — D015 formulation approved; ERA5 vs INEA rain 2023 (D003 addendum)
- User: "1. ok" (impervious formulation f = c × built fraction, direct runoff bypassing the
  production store, c spanning GHSL–WorldCover); implementation pending.
- Rain check 2023: ERA5 within +7/+11 % of INEA gauges at CEDAE/Japuíba catchments; rain
  deficit hypothesis rejected. Observed runoff ratios inconsistent across gauges/years.
- Next: water-balance audit per gauge-year (Q_obs vs gauge P and ET0) for all ANA/INEA gauges;
  impervious component implementation + tests; report update; independent review pending.

## 2026-12-01 — impervious implemented (D015); telemetry layouts; water-balance audit (D016)
- `models/impervious.py` + tests; pilot `discharge_pilot_v2_imp`: bay 93 (86–107) m3/s vs 78.
- INEA telemetry extractor handles 3 layouts; raw rain before 2021 has gross errors (unused).
- Audit `runs/water_balance_audit`: rain spatial variability not resolved by ERA5 dominates
  the annual runoff inconsistencies; Parque Ribeira loses water every year; the 2016 anomaly is
  mostly ERA5 missing a wet year.
- Next: report update (requested by user after these analyses). Water temperature discussed
  as a side question; user said "ainda não" (no D017 yet).

## 2026-12-01 — report updated (41 pages)
- New Section 7.5–7.9: calibration variants (bias test, 2016 excluded), INEA gauges 2023
  (Fig. 23), ERA5 vs INEA rain 2023, annual water-balance audit (Fig. 24, longtable),
  impervious areas. Executive summary, decision log (D002–D004, D012, D014–D016), data table,
  limitations, pending decisions and reproduction block updated.
- Generators: `make_tables.py::extension_tables` (ext_macros.tex and 6 tables),
  `make_figures.py::fig_inea_2023`, `fig_wb_audit`.
- Correction made while writing: the CEDAE dry-season flow is ~5x Japuíba (area ratio 4.2),
  plausible given the rainier Guapiaçu; no evidence of dam influence (D004 addendum wording
  "backwater" is only a suspicion).
- Independent review still pending; nothing pushed.

## 2026-12-02 — ERA5 2019–2022; calibration with INEA gauge rain (D003 addendum)
- User: "Calibre com os pluviômetros e baixe 2019 a 2022". ERA5 now 2013-01..2024-02.
- `calibrate_gauge.py --rain-mode inea` (+ `--catchment-tif`, `--exclude-gauges`,
  `--screen-ratio`); runs `runs/calib_{cedae,japuiba}_{era5,inea}[_rev]` (8 runs).
- Result: ERA5-forced calibrations transfer both ways (validation KGE 0.60–0.80); gauge-forced
  ones do not (−0.84–0.38) because the gauge network changes (Cachoeiras de Macacu missing
  2021–22) and valley gauges miss mountain rain; gauges improve timing (r ~0.9 at CEDAE).
- Nothing adopted. Decisions for the user: rain representation (ERA5 volume + gauge timing?
  per-catchment scaling?), the screen rule, whether to extend ANA gauges 2019–2022 for
  Parque Ribeira. Report not yet updated with these runs; independent review pending; no push.

## 2026-12-02 — decision ERA5 only; ANA 2019–2022; report updated (43 pages)
- User: "1. Só era5. As outras opções aprovadas" → ERA5 is the only model rain (gauges are
  diagnostic); INEA gauge-year screen approved for diagnostic use; ANA gauges 2019–2022
  fetched; report updated; independent review approved.
- ANA rain 2242009/14/16/24/25 for 2019–2022 fetched (2242016 empty in 2021, 36 days in 2020).
  ANA discharge 59240000: 59 days in 2019, none 2020–2022 → Parque Ribeira audit cannot be
  extended. Rain checks `runs/rain_check_59240000_{2019,2022}` and `_{2020,2021}_no2242016`.
- Report: Section 7.10 `sec:gaugecal` (Tables 15–16), executive summary, data table, D003 row,
  limitations, pending decisions, reproduction block. `make_tables.py` writes
  `tab_calib_inea.tex`, `tab_rain_pr.tex`, macros `ci*`.
- Note: ANA monthly records occasionally carry values on non-existent days (e.g. 368 "days");
  readers match real dates so they are ignored.

## 2026-12-02 — independent review (docs/audit/REVIEW_2026-12-02.md) and fixes
- Review: no blocking findings; 7 important, 12 minor. Verified by the lead: I-1 (INEA
  corrected = 0 with missing raw, e.g. Guapimirim 2019: 8,515 records) and I-3 (Japuíba
  catchment entirely inside Barragem da CEDAE, 24 %).
- Fixed: I-1 in `inea_telemetry_rain.py` (36,490 records now missing), v3 re-extracted, the four
  gauge-rain calibrations rerun (results unchanged); I-5 partly (tests/unit/test_inea_telemetry.py,
  6 tests; 100 pass); report wording I-2 (parameters at bounds), I-3 (nested), I-4 (no "validate"),
  I-6 (screen per catchment), I-7 (2.3–3.1×, caveats), M-1 (D015/D002 status), M-2, M-3 (INEA
  Parque Ribeira ends July 2018, not 2017 as written in the earlier entry).
- Open for the user: X2 bounds and use of bound-hitting calibrations; nested gauges in D004;
  screen variant (monthly / paired hours); connected-fraction factor c < 1 (D015).
- Other minor items (M-4..M-12) are listed in the review and not yet addressed.

## 2026-12-02 — ML as an optional component: assessment (D017, proposed)
- User added two presentations (ECMWF AIFL; SMHI hybrid E-HYPE + LSTM) and asked whether ML can
  be optional and, if so, to search more references. Both catalogued with notes.
- Assessment: yes as an optional, non-default plugin; core stays GR4H. Options A–D in D017
  (A = hybrid residual post-processor pre-trained on a Brazilian large-sample set, recommended
  first). 15 supplementary references (bibliographic data verified, full texts not yet read).
- Awaiting user decision on option(s), on the large-sample dataset download plan (CABra /
  CAMELS-BR / Caravan) and on the PyTorch/NeuralHydrology dependencies. Nothing downloaded.

## 2026-12-02 — D017 deferred
- User agreed ML is not worthwhile now ("sim, pode ser"): D017 status deferred, with reasons
  and reopen criteria in the record. Nothing implemented or downloaded.
- User asked whether the current version can go to production. Answer: not yet — Gate 6
  (GFS forecast provider, Delft3D export, forecast/hindcast runs, state carryover, fallback,
  logs) is not implemented; open decisions X2 bounds, nested gauges, screen variant, c < 1;
  review items M-4..M-12; Gate 7 (clean-environment reproducibility, release review) pending.

## 2026-12-02 — Gate 6 items 1–4 implemented (D018); Delft3D converter in deflt3d-operational (D074)
- User: "implemente de 1 a 4 na sequencia…"; answers to four questions approved NOMADS, the
  GFS 0–6 h bridge, the regional ensemble and the converter branch (D018 record, quotes).
- Implemented: GFS NOMADS provider (verified on real cycles), ERA5 provider + CDS update,
  catchment forcing, GR4H/impervious restart states, regional parameter ensemble (200 members),
  standard product `rrt-discharge-csv/1`, operational chain with lock, logs, status.json and
  exit codes (`docs/OPERATIONS.md`). Synthetic second case runs end to end with no core change
  (`tests/unit/test_ops_synthetic_case.py`). Tests 118 passed; ruff and mypy clean.
- ERA5 time series fetched 2024-02-02 … 2026-11-27 (CDS, ~33 MB; ERA5T ends 2026-11-26T23).
- Independent review: 1 blocking (GFS radiation at dusk), 4 important, 11 minor; blocking and
  important fixed, open minor items in D018. First real cycle after the fix: ok
  (`runs/ops/output/cycles/2026120212`).
- deflt3d-operational, branch `feat/rivers-rrt-series` (2 commits, not pushed): `series`
  river method + `--river-series` (D074). Not wired into its `ops_cycle.sh` yet; Guanabara spec
  still uses the D058 constants — next decision with the user.
- Not done: scheduling is documented only (no cron installed); GFS vs ERA5 bias not assessed;
  report not updated with Gate 6. Nothing pushed.

## 2026-12-03 — User manual, README, merge to main
- User: "quero que você comite tudo e faça o merge para o main … faça um manual e deixe o
  README atualizado … como implementar para guanabara e qualquer outras bacias".
- Added `docs/MANUAL.md` (installation, Guanabara run, product, new-basin procedure, Delft3D
  coupling, troubleshooting, limits); README rewritten for the current state; pyproject
  description updated. No code or scientific change.
- `phase0-audit` merged into local `main`. Nothing pushed (needs explicit approval).
- deflt3d-operational branch `feat/rivers-rrt-series` unchanged and unmerged.
- User approved versioning the Guanabara catchment raster ("versionar o raster"):
  `configs/guanabara/catchments_v3_b10.tif` (224 kB, SHA-256 15ca2953…, identical to the
  former `data/processed/ops_catchments_v3_b10/` copy, so stored states stay valid); config,
  `tools/ops/build_regional_parameters.py`, manual and README updated.

## 2026-12-03 — River temperature: literature audit and plan (D019 proposed)
- User: "eu queria implementar aquela ideia de estimar a temperatura do rio. Audite na internet
  papers e me apresente um plano". Web audit of 13 references (abstracts/repository pages;
  full texts not read). Proposal D019 recorded; nothing implemented or downloaded.
- User approved D019 option A and the plan ("pode seguir com o plano da opção A").
  Implemented (D019 addendum): heat-budget temperature, product /2, states, tools, tests 131.
  Spin-up from 2020 redone (old run kept in `runs/ops_d018/`); real cycle 2026120312 ok.
  Independent review: the structure flattens the seasonal cycle (blocking, scientific; options
  for the user); software findings fixed. 38 INEA quality stations inside the catchments
  (metadata). Not merged to main; nothing pushed; d3dops converter for /2 not started.

## 2026-12-03 — Colleague deliverables; D020 Imunana, D021 Caceribu, D022 IFS
- User asked for: daily discharge.csv, a hindcast export since Sep 2026, and (if possible)
  Imunana withdrawal, Caceribu calibration with INEA, IFS forecast. Answers: no scheduling;
  6.4 m3/s constant; own parameters for the Caceribu; IFS 0.25° with disaggregation.
- Default config back to discharge only (schema /1); temperature test config
  `configs/guanabara.temperature-test.yaml` (runs/ops_d019). Packages in the user's Downloads:
  `rrt_guanabara_discharge_20261203.zip` (v1, before D020/D021) and `_v2.zip`.
- D020 implemented (constant 6.4 m3/s on rio_guapi_macacu; gauge 59248900 upstream of intake).
- D021: ERA5 2007–2012 fetched (CDS); Reta Nova (59241200, 374 km2) calibrated both ways: KGE
  cal/val 0.33/0.43 and 0.55/0.24, parameters at bounds; regional table was +272/+448 % biased
  there. Own table `configs/guanabara/parameters_caceribu_v1.csv`; outlet tables in config.
- D022: IFS provider (byte ranges, crop, hourly split), IFS→GFS fallback; live-tested; off in
  the Guanabara config pending the access-plan approval.
- Spin-up redone (runs/ops; previous runs kept as runs/ops_d018, runs/ops_d019). Cycle
  2026120312 ok (GFS). Independent review of D020–D022: findings fixed or answered (D022).
  Tests 142; ruff, mypy clean. Not merged to main; nothing pushed.

## 2026-12-03/04 — Production (D023)
- User: IFS plan approved; production with temperature on, delivery to R2 (7 days) next to the
  WRF folder, hindcast + daily forecast, Airflow; lowland bias left as is.
- Code: `publish/s3.py` (stdlib SigV4), `publish/deliver.py`, CLI `publish`, `publish-retention`,
  `ops-clean`; DAG `airflow/dags/rrt_guanabara.py` linked into the deflt3d-operational DAG
  folder (untracked link there); config: temperature + IFS + publish section; temperature-test
  config removed. deflt3d-operational D075 (reader accepts /2), commit f41c10a on its branch.
- Spin-up redone (previous run kept in runs/ops_d021). Cycle 2026120312 published to
  `private/rivers/guanabara/` and verified; first Airflow run success. Tests 147.
- 2026-12-04: user "produção sempre na main" / "Use a main que já temos": phase0-audit
  fast-forwarded into main (49b66ae) and this working copy switched to main; the DAG link and
  the editable install already point here. Future development on branches in a separate
  worktree, merged into main to deploy.

## 2026-12-04 — D024 temperature structure (branch feat/temperature-a2b, worktree ../rainfall-runoff-tools-dev)
- User approved A2+B, the ANA download and a sensitivity test before production. HidroSerieQA:
  139 water-temperature samples at 14 INEA stations (2005–2010). Sensitivity V0–V3: seasonal
  contrast 1.8 → 5.0 °C (obs 6.0), r 0.60 → 0.78. Chosen V2; table temperature_params_v2.csv.
- Worktree note: `data` is a symlink to the main checkout's data (test_cli path check fails there
  only because of the symlink).
- 2026-12-04: user chose V3 ("Siga com a v3"). Table temperature_params_v3.csv; merged to main
  (production). Production run archived in runs/ops_d023; spin-up redone (ERA5 to 2026-11-28);
  cycle 2026120400 re-run (degraded: part of the bridge still GFS) and republished with
  `rrt publish --replace`; R2 SHA-256 verified. Product metadata now lists D024.
- 2026-12-04: report updated (user: "Atualize o relatório com tudo que foi feito e não está la"):
  new sections Operational chain (D018, D020–D023) and River water temperature (D019, D024),
  decision log D017–D024, summary, limitations, next steps, reproduction; figures fig25–fig27
  from `tools/report/make_figures_ops.py`. PDF 52 pages, built with tectonic.
