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
