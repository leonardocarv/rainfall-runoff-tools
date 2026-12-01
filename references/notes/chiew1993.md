# chiew1993: Comparison of six rainfall-runoff modelling approaches

- **Citation:** Chiew F.H.S., Stewardson M.J., McMahon T.A. (1993). *Journal of Hydrology* 147: 1-36.
- **DOI:** not printed in the document. The PDF metadata title holds the Elsevier PII `0022-1694(93)90073-I`. A DOI could be built from it, but that was **not verified** here, so the catalog leaves the DOI blank.
- **File:** `references/library/chiew1993.pdf`, sha256 `7bd85859…12d7`, 1824433 bytes.
- **Readability:** scanned (Acrobat Capture OCR). Body text is legible. Equations (3)-(7), Figs. 1-2 (SFB and MODHYDROLOG structure) and the Table 3/4 pages were checked against rendered images. **Tables 3 and 4 are rotated, and their letter grades (A/B) are absent from the OCR layer.** They were read visually at low resolution (low confidence), and only text-confirmed results are relied on. Figs. 3-9 are not machine-readable.
- **Page mapping:** journal page = 1 + PDF idx.

## Methods (six approaches; pp. 3-8)
1. **Simple polynomial:** RUN = a + b·RAIN + c·RAIN² + … (1), with RUN and RAIN in mm over the same period. Three parameters were generally sufficient (p. 16).
2. **Simple process (tanh, after Boughton 1968):** RUN = RAIN − a − b·tanh(RAIN − a) (2). a is the threshold rainfall below which no runoff occurs; b is a loss rate factor. The authors say it has the form of the SCS curve number (p. 3). Two parameters.
3. **Simple time-series (Tsykin):** RUN_i = a + b·RAIN_i^c·RAIN_{i−1}^d·RAIN_{i−2}^e·RAIN_{i−3}^f … (3) (checked against the image, p. 4). Up to 10 parameters for daily, 7 for monthly and 3 for annual simulation (p. 16).
4. **Complex time-series (IHACRES form):** EX_i = z·RAIN_i·STORE_i (4); STORE_i = RAIN_i + (1 − τ_i⁻¹)·STORE_{i−1} (5); τ_i = τ·exp[f(20 − TEM_i)]·exp(−p·STORE_{i−1}) (6), where TEM is temperature; RUN_i = −a1·RUN_{i−1} − a2·RUN_{i−2} + b0·EX_i + b1·EX_{i−1} (7). These are two parallel linear quickflow and slowflow components. Seven parameters (a1, a2, b0, b1, τ, f, p) (pp. 4-5). Confidence: high (image).
5. **Simple conceptual (SFB, Boughton 1984):** three parameters, S (surface storage capacity), F (daily infiltration capacity) and B (baseflow factor), "purported" to relate to catchment characteristics. Developed for **ungauged** yield estimation (p. 5). Fig. 1 (p. 5), all in mm:
   - Upper soil store and drainage store, each S/2.
   - Surface runoff = EX − F·tanh(EX/F).
   - ET from the drainage store at PET. When it is empty, ET from the upper soil store = min(2·US/S × 8.9, PET).
   - Baseflow = 0.005·B·(SS − 25.4). Deep seepage = 0.005·(1 − B)·SS.
   - No time sequencing (routing) of runoff (p. 6).
6. **Complex conceptual (MODHYDROLOG, Chiew and McMahon 1991):** 19 parameters, of which 17 were optimised here (pp. 6, 16). Fig. 2 (p. 7) shows the stores and functions:
   - Stores: interception (INSC), depression (DSC), soil moisture (SMSC), groundwater and channel.
   - Infiltration INFIL = min{COEFF·exp(−SQ·SMS/SMSC), RAIN − INSC}.
   - Interflow QINTF = SUB·(SMS/SMSC)·INFIL. Recharge GWRE = CRAK·(SMS/SMSC)·(INFIL − QINTF).
   - ET = min{EM·(SMS/SMSC), PET}.
   - Baseflow FLOW = K1·|GW| + K2·[1 − exp(−K3·|GW|)]. Seepage = VCOND·(GW − DLEV).
   - River recharge, nonlinear channel routing (CO, POWER), and monthly modulation (SEAS, LOCATE).
   - Confidence: high (image), transcribed in the paper's notation.

- **Timestep:** IHACRES, SFB and MODHYDROLOG always run **daily** and are aggregated to monthly or annual. Polynomial, tanh and Tsykin run directly at the target period (p. 16). Confidence: high.
- **Inputs:** daily rainfall from 2-4 gauges per catchment with Thiessen weighting; daily PET from Morton's procedure (p. 8). Confidence: high.

## Basins / climate / scale (Table 1, p. 9; text pp. 8-14)
Eight unregulated Australian "benchmark" catchments, 3-686 km², spanning arid to very wet climates:
- **118106 Alligator Creek** (Qld central coast). **Tropical**, 69 km², rainfall 1100 mm with 60% in Dec-Feb, runoff 480 mm, steep 10-1200 m AHD, eucalypt forest. 1975-1989. **This is the most relevant catchment for the project.**
- 215004 Corang (166 km², temperate, 800 mm).
- 238208 Jimmy Ck (23 km², 650 mm).
- 307001 Davey R. (686 km², 2100 mm, runoff coefficient >90%).
- 403218 Dandongadale (182 km², 1300 mm, some snow).
- 509503 Kanyaka (180 km², arid, 300 mm, runoff 2 mm).
- 616065 Canning (544 km², Mediterranean, 800 mm, runoff 20 mm).
- 915001 Mitchell Grass (3 km², 450 mm, flows <1% of days).
Confidence: high (text).

## Calibration / validation design and metrics
- Objective functions: OBJ1 = Σ(SIM_i − REC_i)² (8), which emphasises high flows and yield. OBJ2 = Σ(SIM_i^0.2 − REC_i^0.2)² (9), which adds low-flow weight; the exponent 0.2 was chosen to stabilise error variance in temperate catchments (pp. 14-15). Confidence: high.
- Hooke-Jeeves pattern search with many restarts. Gradient methods were rejected because of discontinuous response surfaces (p. 15).
- Seven runs per catchment: daily, monthly and annual × OBJ1 and OBJ2, calibrated on the **full record**, plus one **split-sample** run (monthly, OBJ1) calibrated on the first half and verified on the second half (Klemeš 1986). The reverse split was not done. The first year is discarded as warm-up (pp. 15-16, 32-33). Confidence: high.
- Adequacy classes from a practitioner survey (Chiew and McMahon 1993d). "Perfectly acceptable" means coefficient of efficiency E > 0.9 and mean within 10%. "Acceptable" means E > 0.6 and mean within 15% (p. 20). Confidence: high.
- Computing and calibration effort is reported in Table 2 (p. 18). MODHYDROLOG needs 20-40 min per optimisation run on 1993 hardware, and the authors state calibration would take over five times longer without prior experience (pp. 18-19).

## Key author findings
- MODHYDROLOG is best in nearly all simulations. It gives "acceptable" **daily** flows only in wet catchments (runoff over 30% of rainfall, flowing over 80% of the time: 215004, 307001, 403218) and also 616065. The other approaches are not acceptable at daily scale, except Tsykin on 307001 (p. 29). Confidence: high.
- Monthly and annual yields: in wetter catchments, the time-series approaches and SFB are also acceptable. The authors suggest simpler methods for monthly and annual yields there (pp. 30, 34). Confidence: high.
- MODHYDROLOG gives by far the best daily low flows (OBJ2). IHACRES daily low flows are "extremely poor", attributed to difficulty optimising slow-flow parameters (p. 32). Confidence: high.
- Simple equations calibrate a positive threshold "a" that produces runoff even on rainless days (p. 30). Confidence: high.
- Split-sample: relative ranking is unchanged and calibration vs verification classes are nearly the same, **except 118106 (the tropical catchment) and 915001**. For 118106 the verification period was harder to simulate. Recalibrating on the second half gave acceptable monthly flows only with MODHYDROLOG (p. 33). Confidence: high (text). Visual reading of Table 4 (p. 24) suggests no approach reached "acceptable" in the 118106 verification period (low confidence: rotated image).
- Daily simulation for 118106 under OBJ1: visual reading of Table 3 (p. 22) suggests no approach was acceptable at daily scale. Monthly was acceptable (B) for Tsykin, IHACRES, SFB and MODHYDROLOG, and annual acceptable for all six. Low-medium confidence (image only); consistent with the text statement that only wet southern catchments had acceptable daily results.
- Longer records are needed for semi-arid and arid catchments and for highly variable climates (p. 33). Inspecting hydrographs first helps choose model and time step (p. 31). Confidence: high.

## Parameters and ranges
- The optimised parameter values are **not published** (p. 20). Values varied by more than 100% between the seven simulations for the daily models (p. 19). No parameter bounds are given.

## Applicability (REVIEWER ADAPTATION)
- The best evidence in the library for **continuous daily** soil-moisture-accounting models over a climate range, including one **tropical coastal** 69 km² catchment. In that catchment no approach achieved acceptable daily flows, and split-sample transfer failed. This is a warning for the pilot: tropical seasonality may need longer records and a structure that handles wet and dry season transitions.
- The SPECIFICATION's hourly target is not supported by this paper, which is daily only. Daily-to-hourly transfer of these structures is not evaluated anywhere in the library.
- OBJ2 (power-transformed flows) is a library-backed option for D004 when low flows matter, for example baseline freshwater forcing between storms.
- SFB's claimed ungauged applicability rests on Boughton (1984), which is not in the library. **Regionalisation is not tested in this paper.**
- No urban, impervious or tidal processes.

## Limitations
- Most calibrations use the full record, so the reported skill is mainly calibration skill. Only one monthly split-sample test.
- No parameter values, no sub-daily analysis, and Tables 3-4 are not machine-readable.

## Page index summary
| Content | Journal p. | PDF idx |
|---|---|---|
| Abstract | 1 | 0 |
| Eqs (1)-(2) | 3 | 2 |
| Eqs (3)-(6) | 4 | 3 |
| Eq (7); SFB Fig. 1 | 5 | 4 |
| SFB text; MODHYDROLOG | 6 | 5 |
| MODHYDROLOG Fig. 2 | 7 | 6 |
| Data, PET, catchments | 8, 12-14 | 7, 11-13 |
| Table 1 | 9 | 8 |
| OBJ1/OBJ2 eqs (8)-(9) | 14 | 13 |
| Optimisation; periods | 15-16 | 14-15 |
| Table 2, effort | 18-19 | 17-18 |
| Adequacy criteria | 20 | 19 |
| Fig. 5 | 21 | 20 |
| Table 3 | 22-23 | 21-22 |
| Table 4 | 24 | 23 |
| Results discussion | 29-33 | 28-32 |
| Conclusions | 33-34 | 32-33 |
