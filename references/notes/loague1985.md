# loague1985: A Comparison of Rainfall-Runoff Modeling Techniques on Small Upland Catchments

- **Citation:** Loague K.M., Freeze R.A. (1985). *Water Resources Research* 21(2): 229-248.
- **DOI:** 10.1029/WR021i002p00229 (from the publisher download footer printed on each page).
- **File:** `references/library/Water Resources Research - February 1985 - Loague - ….pdf`, sha256 `8638c74e…187a`, 1883975 bytes.
- **Readability:** scanned page images with an OCR layer. The body text is legible. **OCR garbles the equations and tables**, so equations (2), (5a) and (5b) and Table 4 were checked against rendered page images. PDF idx 5, 8 and 9 (pp. 234, 237, 238) are figure and map pages with no usable text, and their content (catchment maps, flow-plane segmentation) was not reviewed in detail.
- **Page mapping:** journal page = 229 + PDF idx.

## Method(s)
Three **event-based** models are compared, and the authors present them as generic types rather than brand names (p. 230):
1. **Regression model** (p. 232, eq. 3a-c), relating event summary variables:
   - Q_D = a1·P_D + a2; Q_PK = a3·P_MX + a4; t_PK = a5·t_MX + a6
   - P_D is total rainfall depth [L]; P_MX is the maximum 2-min rainfall intensity [L/T]; t_MX is the time to the end of P_MX [T]; Q_D is stormflow depth (volume / catchment area) [L]; Q_PK is peak stormflow rate [L³/T]; t_PK is time to peak [T] (p. 230). Confidence: high.
2. **Instantaneous unit hydrograph with Φ-index losses** (p. 232):
   - Q′(t) = ∫ U(t−τ) P′(τ) dτ (4a); P′(t) = P(t) − Φ (4b); Φ = a7·P_D + a8·P_MX (4c), regressed from calibration events; Q′(t) = Q(t) − Q_b(t) (4d); Q_b(t) = Q0 + a9·t with Q_b < Q (4e), after Hewlett and Hibbert.
   - Baseflow separation slope 0.05 ft³ s⁻¹ mi⁻² h⁻¹ (p. 232). Values per catchment are given for WE-38 (p. 236) and HB-6 (p. 239); no separation was used for R-5 (p. 235-236).
   - UH ordinates come from unity-constrained least squares (program UNIT) **without a nonnegativity constraint**. The n event UHs are averaged ordinate by ordinate (p. 232), and UH duration is 15 min (p. 239). Confidence: high.
3. **Quasi-physically based model** of Engman and Rogowski (p. 232-233): Philip-type infiltration, kinematic overland flow on planes with depression storage H, and kinematic channel routing.
   - v = ½ S t^(−1/2) + K0/2 (5a), where S is sorptivity and K0 is saturated hydraulic conductivity. S = [2 ∫_{Θi}^{Θ0} (Θ − Θi) D(Θ) dΘ]^(1/2) (5b), where Θ is volumetric water content, Θi is antecedent water content, Θ0 is porosity and D(Θ) is diffusivity [L²/T]. Checked against the page image; confidence: high.
   - Physical parameters per areal segment are {K0, Θ0, Θ15, Ψe, dT, dS, S0, n0, H}, and per channel reach {Sc, nc, Wc} (p. 233). Manning resistance is used for overland and channel flow.
   - Numerical time step 120 s and space increment 20 ft (6.1 m) (p. 239). The explicit scheme is unstable for abrupt changes in excess rainfall (p. 233). Confidence: high.

## Basins / climate / scale / timestep
| Catchment | Area | Climate (Thornthwaite) | Land use / soils | Dominant runoff process | Events (cal/ver) | Record |
|---|---|---|---|---|---|---|
| R-5, Chickasha OK (USDA-ARS) | 0.04 mi² (0.1 km²) | subhumid | range; silt loams; slope ~3% | Horton overland flow, intermittent channel | 72 (36/36) | 1966-1974 |
| WE-38, Klingerstown PA (USDA-ARS) | 2.77 mi² (7.2 km²) | humid | pasture/cultivated; silt loams | Horton + Dunne (partial areas) | 144 (72/72) | 1968-1975, Apr-Nov |
| HB-6, Hubbard Brook NH (USDA-FS) | 0.05 mi² (0.13 km²) | humid | forest; sandy loams; slope ~30% | subsurface stormflow | 53 (27/26) | 1975-1980, Apr-Nov |
Source: Table 3 and text, pp. 235-239. Confidence: high. Rainfall is breakpoint data from **one gauge per catchment** and assumed spatially uniform (pp. 235-239). Event selection required rainfall under 24 h, no snowmelt and stormflow ≥0.0001 in. (p. 235).

## Parameters and ranges
- Table 1 (p. 235) lists soil properties per catchment. K0 is 0.7-1.1 in/h (R-5), 0.1-3.5 in/h (WE-38) and 22.0 in/h (HB-6, as summarised in Table 3, p. 239). Ψe is 2.36 in for all. Confidence: medium, because OCR'd table columns were not cell-by-cell verified except via the Table 3 summary.
- Depression storage is 0.21 in (R-5), 0.16 in (WE-38) and 0 (HB-6). Manning n overland is 0.35. Channel n is 0.2 (R-5), 0.03 (WE-38) and 0.04 (HB-6) (pp. 236, 239). Confidence: high.

## Calibration / validation design and metrics
- **Strict temporal split**: the first n events calibrate and the later events verify. Only verification results are reported (pp. 230-232). Confidence: high.
- **Forecasting efficiency E_f** is the Nash-Sutcliffe form applied to event summary variables in chronological order (eq. 2, p. 231). **Prediction efficiency E_p** applies the same formula after ranking observed and predicted values independently, so E_p ≥ E_f (p. 231). Means and variances of the distributions are compared with Z and F tests at the 5% level (pp. 231, 242).
- Three error sources (after Lettenmaier 1984): model, input and parameter error (p. 231).
- Quasi-physical model run uncalibrated, then calibrated against K0, its most sensitive parameter (p. 244).

## Key author findings (with pages)
- Verification **E_f values are mostly 0-0.5, with many negative** (Table 4, p. 240, checked against the image). Examples: R-5 regression 0.24/0.24/0.30 (Q_D/Q_PK/t_PK); HB-6 quasi-physical t_PK −10.11. Confidence: high.
- Regression is marginally best in forecasting mode, while UH and quasi-physical models have "little predictive power" for individual events (pp. 241, 245). Confidence: high.
- Regression and UH give acceptable prediction-mode statistics. The quasi-physical model is acceptable only on R-5 (Tables 5, 7, 8, pp. 240-242). Confidence: high.
- Calibrating K0 improved verification only slightly. Each event has its own best K0 pair (Tables 9a/9b, 10, pp. 244-246). Confidence: high.
- UH weaknesses: small catchments are nonlinear, averaging UHs suppresses peaks, and the main weakness is **arbitrary preprocessing (effective rainfall and baseflow separation)**. Φ excludes antecedent moisture because soil moisture data were uneven (pp. 232, 243, 246). Confidence: high.
- The authors attribute quasi-physical model failure to the missing subsurface flow and Dunne mechanisms, unmeasurable spatial variability of rainfall and soil properties, and time invariance that ignores wet and dry seasons (pp. 243-244, 246). Confidence: high.
- Many favourable published results come from failing to separate calibration from verification (conclusion 3, p. 245). Results should not be extrapolated to larger scales (conclusion 9, p. 246). Confidence: high.

## Cross-paper note
- Moore and Grayson (1991, p. 1186) state that Loague and Freeze's R-5 study **overestimated saturated hydraulic conductivity**, consistent with underestimated runoff volumes. This is a direct inter-paper critique, recorded as a conflict in `_method_matrix.md`.

## Applicability to small tropical/urbanised coastal catchments draining to an estuary (REVIEWER ADAPTATION)
- Directly relevant as a **methodological caution**. Event models calibrated on one gauge with a strict split performed poorly event by event on ~0.1-7 km² catchments. Small tributaries draining to an estuary will be in a similar size range.
- Supports the SPECIFICATION requirements for strict temporal holdouts, and for reporting forecasting-type (sequential) skill separately from distributional or prediction-type skill. It also supports treating Φ-index or baseflow-separation preprocessing as a major uncertainty in any SCS-CN+UH option.
- No tropical, urban, impervious or tidal processes are represented. Sub-hourly breakpoint data at 2-min intensity are far finer than ERA5, IFS or GFS forcing.
- This paper does not show that event models are unsuitable. Its UH used unconstrained least squares and a Φ-index without antecedent moisture.

## Limitations
- Event-based only, so no ET or interstorm moisture accounting.
- One rain gauge per catchment. Small verification samples (26-72 events).
- OCR'd tables carry transcription risk. Only Table 4 and Table 9a values were visually verified.

## Page index summary
| Content | Journal p. | PDF idx |
|---|---|---|
| Abstract, rationale for event-based design | 229 | 0 |
| Summary variables, eq. (1a/1b) | 230 | 1 |
| E_f, E_p definitions; error sources | 231 | 2 |
| Regression and UH equations (3)-(4) | 232 | 3 |
| Quasi-physical model, eq. (5a/5b) | 233 | 4 |
| Table 1; R-5 description | 235 | 6 |
| Table 2; WE-38 description | 236 | 7 |
| HB-6; Table 3; time steps | 239 | 10 |
| Tables 4-5 (E_f, E_p) | 240 | 11 |
| Table 6, Fig. 5 | 241 | 12 |
| Tables 7-8 | 242 | 13 |
| UH discussion | 243 | 14 |
| Quasi-physical failure reasons; Table 9a | 243-244 | 14-15 |
| Table 9b; conclusions 1-6 | 245 | 16 |
| Table 10; conclusions 6-11; notation | 246 | 17 |
