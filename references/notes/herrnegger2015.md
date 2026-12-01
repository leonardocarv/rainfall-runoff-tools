# herrnegger2015: From runoff to rainfall: inverse rainfall-runoff modelling in a high temporal resolution

- **Citation:** Herrnegger M., Nachtnebel H.P., Schulz K. (2015). *Hydrology and Earth System Sciences* 19: 4619-4639.
- **DOI:** 10.5194/hess-19-4619-2015 (printed on p. 4619).
- **Licence (as printed):** CC Attribution 3.0.
- **File:** `references/library/hess-19-4619-2015.pdf`, sha256 `b5dfc432…53eb`, 2894758 bytes.
- **Readability:** born-digital and fully extractable. Appendix A equations were checked against a rendered image.
- **Page mapping:** journal page = 4619 + PDF idx.

## Method(s)
- **Forward model:** a simplified, **lumped HBV-type conceptual model** based on COSERO, in state-space form: Q_t = f(R_t, ETp_t, S_{t−1} | θ) (1); S_t = f(S_{t−1}, I_t | θ) (2); O_t = g(S_{t−1}, I_t | θ) (3) (pp. 4621-4622). It has an interception store, a soil store, and three reservoirs (interflow, baseflow, routing) (p. 4621). Confidence: high.
- **Inverse model:** for each time step, finds rainfall R_t such that |Q_sim(R_t) − Q_obs| ≤ ε (eqs 4-6), using Brent's root finder with bounds 0 and 50 mm h⁻¹ (pp. 4622-4623). It cannot generate negative rainfall, so falling limbs are "non-driven" (p. 4633). Confidence: high.
- **Appendix A forward equations** (p. 4636; checked against image; fluxes in mm per step):
  - Interception: BWI_t = max(min(INTMAX, BWI_{t−1} + 0.5R_t − ETI_t), 0) (A1). R_Soil_t = 0.5R_t + max(BWI_{t−1} + 0.5R_t − ETI_t − INTMAX, 0) (A2). **50% of rain is always throughfall.**
  - Soil: BW0_t = BW0_{t−1} + R_Soil_t − min(BW0_{t−1}/(FKFAK·M), 1)·(ETp_t − ETI_t)·ETVEGCOR − R_Soil_t·(BW0_{t−1}/M)^BETA − f(PEX2)·BW0_{t−1} (A3).
  - Interflow: BW2_t = BW2_{t−1} + f(PEX2)·BW0_{t−1} − α2·max(BW2_{t−1} − H2, 0) − β2·BW2_{t−1} (A4).
  - Baseflow: BW3_t = BW3_{t−1} + β2·BW2_{t−1} − α3·BW3_{t−1} (A5).
  - Routing: BW4_t = BW4_{t−1} + R_Soil_t·(BW0_{t−1}/M)^BETA + α2·max(BW2_{t−1} − H2, 0) + α3·BW3_{t−1} − α4·BW4_{t−1} (A6).
  - α_i = Δt/TAB_i (A7); β_i = Δt/TVS_i (A8), with Δt in hours.
  - The authors state (A1)-(A8) are *simplified* representations. The actual code solves linear reservoirs analytically and uses internal time-step discretisation at thresholds. The PEX2 percolation function f(·) is not given explicitly (p. 4636). Confidence: high.

## Parameters and ranges (Table 2, p. 4622; 12 parameters, 10 calibrated)
| Parameter | Units | Range | Role |
|---|---|---|---|
| INTMAX | mm | 0.5-2.5 | interception capacity (a priori, monthly, by land use) |
| M | mm | 80-250 | soil storage capacity |
| FKFAK | – | 0.5-1 | critical soil moisture for AET |
| ETVEGCOR | – | 0.4-1.1 | vegetation AET correction (a priori, monthly, by land use) |
| BETA | – | 0.1-10 | fast-runoff exponent |
| KBF | h | 4000-12000 | percolation recession |
| PEX2 | – | 5-25 | nonlinear percolation |
| TAB2 | h | 50-500 | interflow recession |
| TVS2 | h | 50-500 | interflow percolation recession |
| H2 | mm | 0-25 | interflow outlet height |
| TAB3 | h | 1000-5000 | baseflow recession |
| TAB4 | h | 0.05-10 | routing recession |
Note: KBF appears in Table 2 but not explicitly in (A1)-(A8). Its link to f(PEX2) is not stated in the appendix. Confidence: high (as printed); the relationship is unresolved.

## Basins / climate / scale / timestep (Table 4, pp. 4625-4626)
- Schliefau, 17.9 km², 390-818 m, precipitation 1390 mm/yr; grassland 55%, conifer 40%.
- Krems, 38.4 km², 413-1511 m, 1345 mm/yr; 4% settlements.
- Both are pre-Alpine Austria with a snowmelt peak in spring.
- **Timestep 60 min**, 2006-2009, **June-September only** (no snow) (pp. 4625-4626).
- Forcing: one nearby station per catchment (P_obs) and INCA 1 km analysis fields (P_INCA, gauge + radar + elevation correction), averaged over basin cells with area weights. PET from Hargreaves-Samani (p. 4626). Confidence: high.

## Calibration / validation design and metrics
- Shuffled Complex Evolution (SCE-UA), objective NSE (p. 4625).
- Experiments (Table 5, p. 4627):
  - Exp1-3 vary the calibration period (1, 2 or 3 summers), with the remaining years for validation.
  - Exp4 raises Q_obs by 10%.
  - Exp5 calibrates with INCA rainfall.
  - Exp6 tests cold-start states (reference, ×0.5, ×1.5).
- Virtual experiments: 20000 Monte Carlo parameter sets, plus Gaussian noise of 0-10% added to Q (eq. 7, pp. 4624-4626). Metrics are NSE and mean bias for Q; correlation, mean bias and MSE for rainfall at 1 h, 6 h and 24 h.

## Key author findings
- Forward NSE (Jun-Sep) is 0.81-0.88 in calibration and 0.74-0.86 in validation for station-driven runs, and 0.72-0.82 with INCA forcing (Table 7, p. 4628). A single-summer calibration (Exp1) degrades more in validation, showing overfitting (pp. 4627-4629). Large floods tend to be underestimated (p. 4629). Confidence: high.
- **INCA-driven calibration gives lower NSE than nearby-station forcing**, attributed to INCA stations being 10-35 km away (p. 4628). Confidence: high.
- Inverse rainfall correlation with station rainfall is 0.48-0.55 at 1 h and 0.87-0.92 at 24 h for 2006-2009. At 1 h this is higher than the INCA-station correlation (Table 8, p. 4631; text p. 4632). Confidence: high.
- With noise, 1 h correlation falls to 0.82 at 10% noise, while 24 h stays at about 1.0 (Table 6, p. 4627). Confidence: high.
- **Cold-start states** change the first-month inverse rainfall from 9 mm (wet start) to 111 mm (dry start) against 30 mm (reference). States converge after about **9 months**, attributed to long groundwater memory (p. 4634). Confidence: high.
- About 60% (Schliefau) and 45% (Krems) of summer rainfall is lost to AET (p. 4631, 4634).
- Limits of application:
  - Lumped and liquid rain only.
  - Not for leaky catchments or catchments with unobserved flow paths (p. 4623).
  - Fails where the structure is unsuitable, for example groundwater-dominated flatlands (p. 4624).
  - Needs a gauged, calibrated forward model, so not for ungauged basins (p. 4635).
  - Confidence: high.

## Applicability (REVIEWER ADAPTATION)
- **The only library paper with a calibrated hourly continuous conceptual model.** It gives a concrete HBV-like store structure, parameter ranges in hours (Δt-scaled linear reservoirs) and an explicit spin-up result. This is relevant to D002 (an hourly HBV-style option) and D004 (warm-up length, calibration-period length).
- Parameter ranges come from Austrian pre-Alpine summer conditions. They are **not** transferable bounds for tropical or urbanised catchments without new evidence. M, BETA and recessions would need re-assessment.
- For D003: the result that gridded analysis can underperform nearby gauges as forcing, and inverse rainfall as a **diagnostic** of areal-rainfall bias, could support forcing QA. Inverse rainfall cannot replace forcing for forecasts or ungauged basins, and tidal influence at estuary gauges would violate its assumption that all runoff passes the gauge.
- The 50% throughfall assumption and the min/max operators are modelling choices specific to this study.

## Limitations
- Two catchments, summer only, four years, lumped. No impervious or urban component, and no snow in the analysed period.
- The appendix is explicitly simplified, so the code is the actual reference (not in the library).

## Page index summary
| Content | Journal p. | PDF idx |
|---|---|---|
| Abstract, motivation | 4619 | 0 |
| Gauge error Table 1; Q uncertainty 5-20% | 4620 | 1 |
| Forward model eqs (1)-(2) | 4621 | 2 |
| Tables 2-3; inverse eqs (3)-(6) | 4622 | 3 |
| Root finding; preconditions | 4623-4624 | 4-5 |
| Virtual experiments eq (7); calibration setup | 4624-4625 | 5-6 |
| Catchments Table 4; data | 4626 | 7 |
| Tables 5-6 | 4627 | 8 |
| Table 7; forward results | 4628-4629 | 9-10 |
| Inverse results; Table 8 | 4630-4632 | 11-13 |
| Flood event; Table 9; cold states | 4633-4634 | 14-15 |
| Summary | 4634-4635 | 15-16 |
| Appendix A | 4636 | 17 |
