# Decision log
Approved so far: D001 (source), D006, D009, D010, D011, D012, D013 (source and download), D014 (ANA source, gauge 59240000, 2018); provisionally D003, D005, D007 (2026-11-30). Requirements are not approval of proposed implementation details.
| ID | Topic | Status | Evidence / alternatives | Approval |
|---|---|---|---|---|
| D001 | Terrain source and conditioning | approved source: ANADEM v1 (RJ25 comparison only); conditioning pending | docs/decisions/2026-11-30_D001_terrain-source.md | user 2026-11-30: "Yes to both" |
| D002 | Model structure and timestep | proposed | docs/decisions/2026-11-30_D002_model-structure.md | pending |
| D003 | Forcing products, PET and bias correction | approved provisional (ERA5 hindcast, GFS forecast, no bias correction; PET pending) | docs/decisions/2026-11-30_D003_forcing.md | user 2026-11-30: "Iguais ao do modelo delft, por enquanto" |
| D004 | Calibration and ungauged strategy | proposed | docs/decisions/2026-11-30_D004_calibration-regionalisation.md | pending |
| D005 | Export interfaces | approved provisional (Delft3D-4 via d3dops river spec; ROMS pending) | docs/decisions/2026-11-30_D005_export.md | user 2026-11-30: "Iguais ao do modelo delft, por enquanto" |
| D006 | Software environment | approved | docs/decisions/2026-11-30_D006_environment.md ; conda-forge, Python 3.12, lock file | user 2026-11-30: "Pode avançar…" |
| D007 | Pilot projected CRS | approved provisional (EPSG:32723) | docs/decisions/2026-11-30_D007_projected-crs.md | user 2026-11-30: "Iguais ao do modelo delft, por enquanto" |
| D008 | Supplementary literature | proposed | docs/decisions/2026-11-30_D008_supplementary-literature.md | pending |
| D009 | Data access and storage budget | approved | docs/decisions/2026-11-30_D009_data-access-storage.md ; raw ≤15 GB, processed ≤15 GB, cache ≤10 GB, ceiling 40 GB | user 2026-11-30: "Aprovado" |
| D010 | Repository housekeeping / first commit | approved | docs/decisions/2026-11-30_D010_repo-housekeeping.md ; branch phase0-audit, user commit pattern, zip ignored | user 2026-11-30: "Pode deixar em uma branch separada…" |
| D011 | Terrain native-resolution threshold ≤30 m | approved | docs/decisions/2026-11-30_D011_terrain-resolution-threshold.md ; supersedes ≤15 m | user 2026-11-30: "Vamos relaxar o D001, use até 30m" |
| D012 | Terrain engine, grid and conditioning | approved | docs/decisions/2026-11-30_D012_terrain-engine-conditioning.md ; WhiteboxTools, EPSG:32723 30 m derived grid, least-cost breach + bay mask, canals option (i); licence undefined, so no GPL imports | user 2026-12-01: "Canais opção 1, hidrografia pode usar o ibge" |
| D013 | Hydrography reference IBGE BC25_RJ | approved (source and 4-layer download; executed 2026-12-01); licence still to check | docs/decisions/2026-12-01_D013_hydrography-ibge-bc25.md ; byte-range fetch of 4 hid_* layers, 115.9 MB | user 2026-12-01: "hidrografia pode usar o ibge"; download: "Pode seguir" |
| D014 | Observed discharge source and first independent gauge | approved (ANA HidroWebService; 59240000 Parque Ribeira, 2018, daily) | docs/decisions/2026-12-01_D014_ana-observations-first-gauge.md ; ERA5 2017–2018 yearly requests | user 2026-12-01: "vamos fazer 2018 então" |
For each decision create a dated record under `docs/decisions/` with context, alternatives, citations, tradeoffs, affected files, rollback, explicit user approval quote/date and status. Never overwrite history; supersede by new record.
