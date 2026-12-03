# D021 — Caceribu calibrated with INEA discharge; per-outlet parameter tables

Date: 2026-12-03. Status: **approved** (user answer "Parâmetros próprios (Recommended)").
Request: "calibrar o Caceribu com o INEA".

## Gauge
INEA hydrometric files (D016) on the Caceribu: "Reta Nova" = 59241200 (Rio Caceribu, -22.7125
-42.8067, INEA inventory area 374.41 km², deactivated; daily discharge 2008-03-26 … 2018-12-02,
2,447 days) and "Tanguá" = 59240600 (upper Caceribu, ~46 km² in v3_b10). Reta Nova's D8 area in
v3_b10 is 373.6 km² (0.2 % from INEA), so Reta Nova is the calibration gauge; Tanguá is an
independent check only (small, upstream). The ANA catalogue area of 291 km² disagrees with INEA
and with the terrain; INEA is used.

## Method (as D004/D014 calibrations)
ERA5 rain (D003), GR4H + impervious fraction, split-sample: KGE of daily flow, differential
evolution, behavioural sets within 0.05 KGE of the best; both directions (A: calibrate 2008–2011,
validate 2012–2018; B: reverse). ERA5 2007–2012 fetched for this (CDS, same box).
The Caceribu outlet then uses its own 200-member table (100 sets per direction, X4 scaled by the
Kirpich tc ratio outlet/gauge, same rule as D018); the other 13 outlets keep the regional table.
Config: `operational.outlet_parameter_tables: {rio_caceribu: …}`.

## Results (2026-12-03)
- Gauge catchment rebuilt as in the calibration: 373.6 km² (INEA 374.41 km²), Kirpich tc 5.86 h.
- A (cal 2008-03-26…2011-12-31, 1,150 d; val 2012…2018-12-02, 1,297 d): KGE 0.33 / 0.43,
  NSE −0.46 / 0.10, bias −6 % / +11 %. Best X1 2,999 mm, X2 −2.0 mm/h, X3 15 mm, X4 48 h (three
  at their bounds).
- B (reverse): KGE 0.55 / 0.24, NSE 0.12 / −0.89, bias +1 % / −11 %. Best X1 2,478, X2 −1.09,
  X3 5.1, X4 31 h.
- Ensemble means at Reta Nova (scratch evaluation, daily, UTC−3 days, ERA5): the regional table
  used until now gives KGE −2.93 (2008–2011) and −4.02 (2012–2018), bias +272 % and +448 %;
  the A sets give KGE 0.21 / 0.29, bias +14 % / +47 %. The regional ensemble (Macacu donors,
  X2 ≈ +1 mm/h water gain) is therefore not transferable to the Caceribu, and probably not to
  the other lowland outlets (no gauge there to check).
- Interpretation: GR4H with ERA5 rain cannot reproduce the low runoff of the Caceribu
  (~200–380 mm/yr in 2008–2013, lower after 2014) without a large loss term; skill is weak
  (KGE 0.2–0.4) and three parameters sit at bounds. Possible causes (not resolved): ERA5 rain
  too high over the lowland, unrecorded abstractions (Imunana canal supplies the Porto das
  Caixas, Manilha and Marambaia plants), rating-curve changes, the 2014–2015 drought.
- Table: `configs/guanabara/parameters_caceribu_v1.csv` (100 behavioural sets from A and 100
  from B, seed 20261203; provenance JSON). Status: calibrated at one gauge, weak skill; the
  outlet stays `unvalidated` (Reta Nova drains 374 of the outlet's 840 km²).
