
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
  are within ±0.8 °C. Stations draining ≥ 50 % of their outlet (Iguaçu 59279300, Caceribu
  Itambí 59241150; 16 samples): V0 bias +0.01, RMSE 2.21, r 0.52, S−W 2.06 (obs 5.33); V2 +0.43,
  1.92, 0.76, 5.81; V3 +0.32, 1.99, 0.78, 6.57.
- Member analysis: shorter source time scales fit better (V1 quartile RMSE 2.18 → 2.75 from 15 to
  90 d); high shading fits the upland stations (location mismatch), so shading is not changed.
- Choice: **V2** (the approved A2+B ranges, least tuned, best at the near-mouth stations).
  Table `configs/guanabara/temperature_params_v2.csv` (seed 20261204, identical to the tested V2
  table). Canal do Cunha monthly mean 2008–2010: V0 21.8–24.6 °C → V2-type 20.7–27.0 °C.
- Status: calibrated in structure against grab samples (same data used to choose; no independent
  hold-out); outlets remain unvalidated. The diel cycle is not tested (no sampling hour).
