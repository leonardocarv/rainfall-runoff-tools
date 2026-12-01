# D011 — Terrain native-resolution threshold relaxed from ≤15 m to ≤30 m
- Date: 2026-11-30
- Status: **approved** (threshold only)
- Supersedes: the "native ≤15 m" requirement in docs/SPECIFICATION.md, docs/ROADMAP.md, configs/guanabara.example.yaml and the threshold part of D001. D001 (source and conditioning choice) remains **proposed**.

## Context
The Phase 0 audit (docs/audit/PHASE0_TERRAIN.md) found no free whole-basin DEM with native spacing ≤15 m. Compliant whole-basin options were restricted (TanDEM-X 12 m DSM) or commercial (WorldDEM Neo 5 m DTM).

## Decision
The maximum native horizontal pixel spacing for the Guanabara case becomes 30 m. It is held in config (`terrain.max_native_pixel_size_m`), not in core code. The rules on native resolution still hold: no resampling to meet the gate, and a resampled grid is never reported as native.

## Consequences (lead notes)
- Newly eligible open candidates (still subject to source approval under D001): IBGE MDE RJ25 20 m (surface model, ±5 m, 2005–06); ANADEM v1 30 m (DTM, vegetation bias removed from Copernicus GLO-30); Copernicus GLO-30 (DSM); FABDEM (DTM; licence to verify); ALOS AW3D30 (DSM).
- Open point: 1 arc-second products (Copernicus GLO-30, ANADEM, FABDEM, AW3D30) have ~30.9 m N–S spacing at 23°S (~28.4 m E–W). Strictly, they exceed 30 m by ~1 m. The user must say whether "até 30 m" includes the 1″ class.
- Hydrological risk at 20–30 m: flat Baixada Fluminense, canalised rivers, embankments and mangrove flats are poorly resolved. Small urban catchments (~20–30 km²) are still tens of thousands of cells, so area is not the limit; drainage paths in flat terrain are. Hydro-enforcement with official hydrography (BC25/BHO) becomes more important. Partial LiDAR (Rio, Niterói) remains an optional local improvement.

## Approval
- 2026-11-30 — user, in the Claude Code session: "Vamos relaxar o D001, use até 30m".
- Scope: resolution threshold only. No source, conditioning method or download is approved by this record.
