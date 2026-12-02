# taccari2026_aifl_slides: AIFL, global flood forecasting with ML at ECMWF (slides)

- **Source:** M.L. Taccari (ECMWF), 7th WMO AI Webinar, 2026. Slides, not peer reviewed. Page = PDF page.
- **File:** `references/library/1. ECMWF _ AIFL _ ….pdf`, sha256 `31b9bdb7…8927f`, 2,919,307 bytes. Text layer readable; figures not machine-readable.
- **Peer-reviewed basis cited (p. 17):** Taccari et al. (2026), Journal of Hydrology (supplementary, not in the library).

## Method (author statements)
- **Lumped per catchment** (p. 3): gridded forcings (ERA5-Land, IFS; daily precipitation, snowfall,
  2 m temperature, pressure, radiation, sin/cos calendar) area-averaged over each upstream basin, plus
  200+ static attributes (HydroATLAS v1; IFS climate fields in v2).
- **One shared global LSTM** across thousands of basins (p. 4); ~170-day spin-up from reanalysis,
  then 10-day (v1) / 15-day (v2) forecast with IFS forcing.
- **Two-stage transfer learning** (p. 5): pre-train on ERA5-Land 1980–2019, fine-tune on IFS control
  forecasts 2016–2019; +0.23 mean KGE′ vs a single stage on mixed forcings. Rationale: reanalysis
  and forecast precipitation differ systematically.
- **Skill** (p. 6): 2,003 basins, unseen 2021–2024: median KGE′ 0.66, NSE 0.53; real-time skill
  degrades with lead time. v2 (pp. 7–8): pseudo-stations every 100 km (> 500 km²), 73,000 sites.
- **Data assimilation, work in progress** (pp. 11–13): variational DA through backpropagation on
  latent embeddings, no retraining; median KGE′ ~0.43 → ~0.77 at day 1 (303–364 stations, 2022).
- **Probabilistic** (p. 14): generative LSTM with CRPS loss; still under-dispersed.
- **Sub-daily regional adaptation** (pp. 15, 20–21): 6-hourly Pan-European model (1,046–1,387
  catchments), median KGE′ 0.776 vs EFAS 0.683; 0.867 with telemetry DA.
- **Status** (p. 17): experimental in-house prototype, not an operational service.

## Applicability to this project [adaptation, reviewer interpretation]
- Same forcing logic as ours (area-weighted ERA5/IFS per catchment) and the same
  reanalysis-to-forecast mismatch we face with ERA5 → GFS; the transfer-learning step is relevant.
- Requires large-sample training (thousands of basins); smallest basins > 500 km² in v2 and daily
  step in the global model, while our outlets are 4–1,266 km² and we need hourly output.
- Not a mass-conserving model; no inspectable stores.
- Confidence: H for statements (text layer); figures not checked.
