# D015 — Land cover source for the impervious component

Date: 2026-12-01. Status: **source approved**; how the fraction enters the model is
**proposed, not approved**.

## History
- D002 addendum: an impervious (urban) component was approved, with MapBiomas recommended
  as source (user 2026-12-01: "Vou seguir a recomendação").
- MapBiomas could not be fetched anonymously: GCS bucket returned 401/403, the site download
  was suspended, and the collection is served through Google Earth Engine (account needed).
- Proposal: replace MapBiomas by JRC GHSL GHS-BUILT-S (recommended), cross-checked with ESA
  WorldCover. User 2026-12-01: "Yes".

## Sources (anonymous HTTPS, fetched with `tools/audit/http_fetch.py`, manifests with sha256)
| Product | Files | Size | Licence |
|---|---|---|---|
| GHSL GHS-BUILT-S R2023A, epoch E2020, 100 m, ESRI:54009 | tiles R12_C14, R12_C15 + copyright.txt | 20.7 MB | CC BY 4.0 ((c) European Union 1995–2026) |
| ESA WorldCover 2021 v200, 10 m, EPSG:4326 | tile S24W045 Map | 68.6 MB | CC BY 4.0 |

Semantics (GHSL Data Package 2023, sect. 2.1.1.1): cell value = built-up surface in m2 per
10,000 m2 cell, 65535 = no data; built-up surface is the gross building footprint, "any roofed
structure erected above ground"; roads and other paved ground are **not** included. The 2020
epoch is predicted from the 2018 Sentinel-2 epoch. WorldCover class 50 "Built-up" includes
buildings, roads and other man-made structures, mapped as a binary class at 10 m.

## Result (`tools/pilot/impervious_fraction.py`, run `runs/impervious_v1`, labels of v3/10 m)
All catchments (3,863 km2): GHSL 0.075, WorldCover 0.153. Urban west side: Canal do Cunha
0.35/0.76, Irajá 0.36/0.82, São João de Meriti 0.30/0.65, Sarapuí 0.25/0.53; Guaxindiba
0.19/0.36; Iguaçu 0.10/0.20; Guapi-Macacu 0.008/0.013.
The two products differ by about a factor of 2: GHSL is a lower bound (roofs only), WorldCover
a binary built-up cover including roads and urban open land. Neither is an impervious-surface
map; neither says which part is hydraulically connected to the drainage network.

## Formulation — approved 2026-12-01 (user: "1. ok")
Directly connected impervious fraction f = c × built fraction, producing direct runoff that
bypasses the GR4H production store; c spans the GHSL–WorldCover range as an uncertain
parameter. Implementation and tests pending.

## Original open questions (now answered)
1. Which fraction to use: GHSL, WorldCover, or a range spanning both as an uncertain parameter.
2. Model formulation: e.g. a directly connected impervious fraction f_imp = c × built fraction
   routed without the production store, c calibrated or bounded from literature.

## Implementation (2026-12-01)
`src/rainfall_runoff/models/impervious.py::run_gr4h_impervious` wraps GR4H: pervious part
(1 - f) unchanged; impervious part loses min(P, E) per hour and routes max(P - E, 0) through
UH1 with the same X4; no exchange, no depression storage. Area-weighted stores keep
`mass_balance_residual` valid. Tests: `tests/unit/test_impervious.py` (f = 0 equals GR4H,
mass balance, volume and timing, invalid f).
Pilot option `discharge_pilot.py --impervious runs/impervious_v1/summary.json` (f drawn per
member, uniform between GHSL and WorldCover of each catchment, separate RNG stream).
Run `discharge_pilot_v2_imp` (Sep 2023–Jan 2024, 300 members): bay total median 93 (86–107)
m3/s against 78 (71–94) without; Canal do Cunha 0.59 → 1.83, São João de Meriti 1.65 → 4.50,
Sarapuí 1.33 → 3.29, Iguaçu 7.0 → 10.3 m3/s; Guapi-Macacu unchanged. No urban discharge
gauge is available yet to check this (INEA Acari starts in 2024, level only).
