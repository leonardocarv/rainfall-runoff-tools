# moore1991: Terrain-Based Catchment Partitioning and Runoff Prediction Using Vector Elevation Data

- **Citation:** Moore I.D., Grayson R.B. (1991). *Water Resources Research* 27(6): 1177-1191.
- **DOI:** 10.1029/91WR00090 (from the publisher download footer printed on each page).
- **File:** `references/library/Water Resources Research - June 1991 - Moore - ….pdf`, sha256 `69ebb911…3af5`, 1611520 bytes.
- **Readability:** scanned page images with an OCR layer. The text is legible. Equations (1)-(3) and (6)-(9) and Table 1 were checked against rendered page images. **Equations (10)-(12) (drainage-period conductivity) were not fully verified because OCR is unusable there; they are omitted below.** Figures are not machine-readable.
- **Page mapping:** journal page = 1177 + PDF idx.

## Method(s)
- **TAPES-C** (contour-based terrain analysis) partitions a catchment into irregular elements bounded by contour lines (equipotentials) and streamlines (orthogonals), using the "stream tube" concept of Onstad and Brakensiek. This reduces 3-D flow to coupled 1-D problems (pp. 1178-1179). Each element has one downslope element and any number of upslope ones (p. 1180).
- Element attributes include area, upslope contributing area, connectivity, centroid, slope, upslope and downslope widths, flow distance and aspect (p. 1180). Channels are placed where upslope contributing area exceeds a critical value. **4.2 ha** was used for R-5 (pp. 1180, 1187). Confidence: high.
- Authors' critique of grids: grid DEMs restrict flow to one of eight directions and produce zig-zag flow paths (p. 1178). Contour digitising is time-consuming, and flat areas are poorly defined (pp. 1177, 1180). Confidence: high.
- Two **distributed event models** built on TAPES-C, both kinematic (p. 1180):
  1. **Subsurface flow / saturation-overland-flow model** (p. 1183). Continuity per element: ∂A/∂t + ∂Q/∂s = i·A_e/Δs_e (1). A is the "apparent" flow area, i is rainfall intensity, A_e is element plan area and Δs_e is flow length.
     - A = ω·γ·H for 0 ≤ A < ωγD, i.e. 0 ≤ H < D (2a); A = ω·γ·D + A_c for A > ωγD (2b). For broad sheet flow, A_c = ω(H − D); otherwise A_c is the rill or channel area. ω is element width, γ is effective porosity, D is active soil depth and H is flow depth above the impermeable layer.
     - Q = ω·H·K·sin β (Darcy, 3a); Q = ω·D·K·sin β + α·A_c^m (3b). Broad sheet flow: α = n⁻¹ ω^(−2/3) tan^(1/2) β, m = 5/3. Channelised flow: α = n⁻¹ ζ^(2/3) tan^(1/2) β, m = 4/3, with hydraulic radius R = ζ·A_c^(1/2). β is slope in degrees and n is Manning's coefficient.
     - Solved with Brakensiek's (1967) four-point finite-difference scheme: A4 + 2Q4·Δt/Δs_e = A1 − A2 + A3 + 2Q2·Δt/Δs_e + 2iA_e·Δt/Δs_e (4), solved for A4 by Newton-Raphson (pp. 1183-1184). The authors state it is unconditionally stable but numerically dispersive, under-predicting and delaying peaks (p. 1183). Upper boundary condition: H = Q = 0 at the divide (5) (p. 1184). Confidence: high (checked against the image).
  2. **Hortonian overland-flow model** (pp. 1185-1186). Time to ponding t_p = κ(θs − θi)Hc / [i(i − κ)] (6). Post-ponding average infiltration f = κ + (1/(kΔt))(i_p − κ)(e^(kΔt) − 1)e^(−k(t − t_p)) (7), which is Horton's form. k = 8κ/[(θs − θi)Hc] (8) is the Green-Ampt equivalence after Morel-Seytoux, and in practice k is fitted. Brooks-Corey relation κ_θ = κ[(θ − θr)/(θs − θr)]^μ (9).
     - Symbols: κ is resaturated hydraulic conductivity, θs field-saturated water content, θi initial content, Hc effective capillary drive, θr residual content, μ = 3 + 2/λ (λ is the pore-size index).
     - Five physical parameters (κ, θs, θr, Hc, μ) plus one initial condition θi (p. 1186). Runoff-runon reinfiltration is allowed on sheet-flow elements. Routing uses (2b), (3b) and (4) with D = 0 (p. 1186). Confidence: high for (6)-(9).

## Basins / scale / timestep / data
- **2.0 m² laboratory sandbed** with 10 mm contours, rain at 55 ± 5 mm/h in two bursts, Ksat 1530 ± 230 mm/h and porosity 0.38 (pp. 1179, 1184). Confidence: high.
- **R-5, Chickasha, Oklahoma, 9.6 ha** (the same catchment as loague1985). Contours at 0.6 m interval, 299 elements, native grass, ~65% of area with slopes under 3% (pp. 1181, 1186). One storm (12 April 1967) was simulated with spatially uniform rain and an assumed antecedent θi of 0.31 or 0.35 m³/m³ (pp. 1186-1187). The printed location "35°N 98°E" appears to be a typo for W. This is noted as printed and not corrected.
- Timesteps are minutes. The sandbed hydrographs are plotted over 0-140 min, but a numeric Δt is not stated in the text read. Confidence: medium.

## Parameters (Table 1, p. 1186; checked against image)
| Soil | n | κ (mm/h) | Hc (mm) | θs | θr | μ |
|---|---|---|---|---|---|---|
| Renfrow silt loam | 0.10 | 15.9 | 100 | 0.49 | 0.08 | 9.0 |
| Grant silt loam | 0.10 | 16.0 | 100 | 0.49 | 0.08 | 9.0 |
| Kingfisher silt loam | 0.13 | 13.7 | 100 | 0.49 | 0.08 | 9.0 |
Source: Moore and Foster (1990) and Sharma et al. (1980), not in the library.

## Calibration / validation / metrics
- **No formal calibration and no quantitative metric.** Parameters were estimated from soil data. The evaluation is a visual comparison of single events (sandbed: one two-burst event; R-5: one storm). Confidence: high.

## Key author findings
- Sandbed: rising limbs fit well and recessions less well. Surface runoff is over-predicted and subsurface under-predicted, partly due to the seepage-face boundary mismatch. Saturated areas are underestimated because the capillary fringe is ignored and the model cannot represent groundwater ridging (pp. 1184-1185). Confidence: high.
- R-5: predicted peak is about **9.2% higher** than observed, time to peak matches, onset is later and recession is "modelled very well". The outlet pond was routed by level-pool routing (p. 1187). Increasing κ of Renfrow by 25% delayed runoff at point C by about 17 min and cut its peak by 15% (p. 1188). Confidence: high.
- Using the land surface gradient as the subsurface hydraulic gradient may be inappropriate where effective conductivity is high (p. 1189). Confidence: high.
- Authors' critique of Loague and Freeze (1985) and Clapp et al. (1983): they overestimated Ksat on R-5 and so underestimated runoff (p. 1186). Confidence: high (as stated).

## Applicability (REVIEWER ADAPTATION)
- **D001 terrain:** relevant conceptually. It supports explicit channel-initiation thresholds by contributing area, divergent vs convergent flow representation, and caution about single-direction (D8) zig-zag paths, which favours the SPECIFICATION's plan to compare D-infinity/MFD. Contour or vector DEMs are not the project's likely data type, and nothing here addresses coastal flats, urban drainage, culverts or 15 m grids.
- **D002:** this is a research-grade event model needing field infiltration parameters. It is not an operational continuous model, but it gives equations for kinematic overland and channel routing that a hydrologist could cite if kinematic routing is chosen.
- Not tested on tropical, urban or estuarine settings. Evidence is two single-event demonstrations without metrics, so it cannot support performance claims.

## Limitations
- Demonstration only, with n = 1 event per case and no skill metrics.
- Eqs (10)-(12) were not transcribed (OCR unreliable).
- Location typo in source.

## Page index summary
| Content | Journal p. | PDF idx |
|---|---|---|
| Abstract, DEM structures | 1177 | 0 |
| Grid critique, stream-tube concept | 1178 | 1 |
| TAPES-C algorithm | 1179-1180 | 2-3 |
| Element attributes, channel threshold | 1180 | 3 |
| Element connection methods | 1181-1182 | 4-5 |
| Runoff mechanisms | 1182 | 5 |
| SSF/SOF model eqs (1)-(4) | 1183 | 6 |
| Boundary conditions, sandbed test | 1184 | 7 |
| Sandbed results; Horton model eqs (6)-(7) | 1185 | 8 |
| Table 1; eqs (8)-(9); R-5 setup | 1186 | 9 |
| R-5 results (Fig. 11) | 1187 | 10 |
| Sensitivity; conclusions | 1188-1189 | 11-12 |
