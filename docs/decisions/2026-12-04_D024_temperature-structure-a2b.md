# D024 — River temperature structure: shallow-subsurface source (A2) and longer exposure (B)

Date: 2026-12-04. Status: **approved, variant V3** (user 2026-12-04: "Siga com a v3", after
asking which variant had the best correlation and lowest error; earlier "Aprovado", 2026-12-04, after the recommendation
"A2 e B juntas, A2 primeiro", the ANA water-quality download and a sensitivity test on a
separate branch before production). Revises D019 after its independent review (flat annual
cycle: Canal do Cunha water 24.4/21.8 °C in Jan/Jul vs ERA5 air 26.5/20.5 °C).

## Changes (to be tested before production)
- A2: the routing-store outflow enters at a shallow-subsurface temperature, a running mean of
  catchment air temperature with an e-folding time sampled per member (15–90 days), instead of
  the 1-year mean. (Rationale: soil-water temperature follows air with damping and lag; the
  1-year mean represents a deep aquifer.)
- B: reach exposure time widened: residence time = f_tau × tc with f_tau sampled over a wider
  range (several × tc), because Kirpich tc is a storm-peak time and baseflow water travels the
  whole network for longer. The equilibration time scale rho c h / |dH/dT| is ~1–2 days for
  0.5 m depth.
- Ranges are first narrowed with independent water-temperature data, then fixed.

## Data
ANA HidroWebService `HidroSerieQA` (source approved in D014; series type approved here) for the
38 INEA water-quality stations inside the 14 catchments (ANA inventory, D019 audit). Grab
samples: they constrain level and annual cycle, not the diel cycle. Used as calibration of the
ranges; the outlets stay unvalidated unless an independent subset is held out.

## Process
Separate git worktree/branch (production stays on main), sensitivity hindcast, comparison with
the observations, independent review, then merge to main (production at the next DAG run).

## Results (2026-12-04)
- ANA `HidroSerieQA` for the 38 INEA stations, 2005 and 2007–2014 (2.5 MB, `data/raw/ana/qa`):
  water temperature exists only up to 2010 (last ANA update 2012) at 14 stations, 139 samples
  (whole °C, sampling hour not given). 114 samples at 13 stations in 2008–2010 after a 2007
  warm-up were used (`tools/ops/temperature_sensitivity.py`, ERA5, 200 members, in memory).
- All stations (model daily mean of the station's outlet vs sample):

  | Variant | source e-folding | f_tau | bias °C | RMSE °C | r | summer−winter (obs 5.97) |
  |---|---|---|---|---|---|---|
  | V0 (D019) | 365 d | 0.25–1 | +1.26 | 2.87 | 0.60 | 1.78 |
  | V1 (A2) | 15–90 d | 0.25–1 | +1.13 | 2.39 | 0.75 | 3.85 |
  | V2 (A2+B) | 15–90 d | 0.5–5 | +1.62 | 2.55 | 0.78 | 5.05 |
  | V3 | 15–45 d | 0.5–5 | +1.51 | 2.44 | 0.80 | 5.81 |

- The warm bias sits at upland stations (Cachoeiras de Macacu +3.7, Reta Nova em Tanguá 12.6 km²
  +4.6, Japuíba +2.2 °C), which are cooler than the mouths the model represents; lowland stations
  Iguaçu 59279300/59280800/59279500, Meriti 59305004 and Guaxindiba 59229000 are within ±0.8 °C, but Caceribu Itambí 59241150 is +2.07, Ponte de Tanguá 59241100 +3.26 and the Estrela stations +1.7 to +2.2 °C (V2). Stations draining ≥ 50 % of their outlet (Iguaçu 59279300, Caceribu
  Itambí 59241150; 16 samples): V0 bias +0.01, RMSE 2.21, r 0.52, S−W 2.06 (obs 5.33); V2 +0.43,
  1.92, 0.76, 5.81; V1 −0.14, 1.92, 0.68, 4.21; V3 +0.32, 1.99, 0.78, 6.57. With 16 samples these differences are within noise.
- Member analysis: shorter source time scales fit better (V1 quartile RMSE 2.18 → 2.75 from 15 to
  90 d); high shading fits the upland stations (location mismatch), so shading is not changed.
- Proposed choice (pending user approval): **V2**, because it keeps the approved A2+B ranges without narrowing them on 114 non-independent samples (least tuned). It is not best on every metric: on all stations V1 has the lowest bias/RMSE and V3 beats V2 on all metrics; the 15-d lower bound is in the best quartile, so the optimum may be at or below the edge.
  Table `configs/guanabara/temperature_params_v2.csv` (seed 20261204, identical to the tested V2
  table). Canal do Cunha monthly mean 2008–2010: V0 21.8–24.6 °C → V2 21.0–26.8 °C (V3 20.7–27.0 °C).
- Status: structure selected against grab samples (not independent; no hold-out); parameters
  uncalibrated (ranges not narrowed); outlets unvalidated. The diel cycle is not tested (no sampling hour).
- Caveats of the test script: local day at fixed UTC−3 (summer time UTC−2 in 2008–2010 ignored);
  members scored by their plain mean, while the product publishes the discharge-weighted mean;
  subset and per-station figures computed from the *_samples.csv outside the script.
- Deployment (after approval): the new table changes the state fingerprint, so production needs
  a new spin-up with fresh state/output folders (previous ones kept), before the 08:30 UTC run.
- Decision (2026-12-04): user chose **V3** (source e-folding 15–45 d, f_tau 0.5–5; best r 0.80,
  RMSE 2.44 °C vs lowest 2.39 °C for V1, seasonal contrast 5.81 vs observed 5.97 °C). Table
  `configs/guanabara/temperature_params_v3.csv` (seed 20261204), identical to the tested V3 table;
  the V2 table is not used. V3 is the variant fitted most closely to these non-independent samples.
- Deployment 2026-12-04: the 08:30 UTC run had already published cycle 2026120400 with the D019
  structure; `rrt publish --replace` (new) removes `_READY.json` first, re-uploads, writes it last.
