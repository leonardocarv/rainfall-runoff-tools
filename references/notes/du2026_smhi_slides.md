# du2026_smhi_slides: AI-enhanced operational flood warning, a hybrid approach (slides)

- **Source:** Y. Du and I. Pechlivanidis (SMHI), WMO AI Webinar, 2 Dec 2026. Slides, not peer reviewed.
- **File:** `references/library/2. SMHI _ Towards AI-Enhanced ….pdf`, sha256 `528cc1b0…713e`, 1,365,011 bytes.
- **Peer-reviewed basis cited:** Du & Pechlivanidis (2025), Commun. Earth Environ., doi:10.1038/s43247-025-02324-y; Pechlivanidis & Du (2026) preprint, doi:10.21203/rs.3.rs-10934690/v1; Pechlivanidis et al. (2020) WRR doi:10.1029/2019WR026987 (regionalisation).

## Method (author statements)
- **Trust argument** (pp. 3–6): forecasters weigh skill and process understanding; process-based
  models give inspectable states and a track record; data-driven models give skill and fast updates;
  "the future of flood warning needs both" (Cains et al. 2024; Rudin 2019 cited).
- **Hybrid = post-processing** (pp. 10–11): an LSTM predicts the *residual* of the process-based
  model (E-HYPE), with E-HYPE outputs as dynamic inputs and climate, topography and hydrological
  similarity as static inputs; ~2,000 European stations, 1961–2015; tested on unseen periods and
  ungauged sites.
- **Ungauged** (p. 12): transfer from ~2,000 stations to 35,408 subbasins by hydrological-similarity
  clusters (categorical input).
- **Results** (p. 13): improves total volume, high flows (NSE) and low flows (logNSE) for unseen and
  ungauged cases (figure only). Diagnostic evaluation is needed; aggregate metrics are not enough (p. 15).
- **Operational chain** (p. 16): meteorological ensemble → bias adjustment → process-based
  hydrological ensemble → AI post-processing (learns errors from hindcasts and observations);
  LSTM, 25 members, lead times to 30 weeks. Preliminary S2S results (p. 17).

## Applicability to this project [adaptation, reviewer interpretation]
- Closest match to our structure: keep GR4H (+ impervious) as the core and add an optional ML
  residual post-processor. Keeps mass balance and inspectable states in the core.
- Their training base is ~2,000 gauges; we have ~3–5 usable gauges in the bay, partly doubtful
  and partly nested, so a local-only post-processor would be weak and a large-sample base
  (CABra / CAMELS-BR / Caravan) would be needed.
- Confidence: H for statements; result figures not quantitatively readable.
