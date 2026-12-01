# sitterson2018: An Overview of Rainfall-Runoff Model Types

- **Citation (as printed):** Sitterson J., Knightes C., Parmar R., Wolfe K., Muche M., Avant B. (2018). *An Overview of Rainfall-Runoff Model Types.* 9th International Congress on Environmental Modelling and Software (iEMSs), Fort Collins, CO, June 2018. BYU ScholarsArchive, iemssconference/2018/Stream-C/41.
- **DOI:** none printed in the document.
- **File:** `references/library/An Overview of Rainfall-Runoff Model Types.pdf`, sha256 `9f0ebbbf…cd718`, 493930 bytes.
- **Readability:** born-digital text layer, fully extractable. The paper has no printed page numbers, so citations use the PDF page index (idx, 0-based). idx 0-1 are repository cover pages, and the paper runs from idx 2 to idx 9.
- **Type:** short review and classification paper with no original data, calibration or validation.

## Method(s)
- Classifies models by **structure** (empirical, conceptual, physical) in Table 1 (idx 3) and by **spatial process** (lumped, semi-distributed, distributed) in Table 2 (idx 7). Confidence: high.
- Named examples. Empirical: Curve Number, ANN. Conceptual: HSPF, TOPMODEL, HBV, Stanford. Physical: MIKE-SHE, KINEROS, VIC, PRMS (Table 1, idx 3). Semi-distributed: TOPMODEL, SWAT. Distributed: MIKE-SHE, VELMA (Table 2, idx 7). Confidence: high. These are classifications only; the paper gives no equations or tests for these models.
- The SCS Curve Number is shown only as a figure image (Fig. 1, idx 4) with symbols Ia (initial abstraction), S (retention parameter), P (precipitation) and Q (runoff). **The equation itself is not in the text layer, and this review does not transcribe it.** The authors call CN "semi-empirical" and say its assumption that the ratio of actual to potential runoff equals the ratio of actual to potential retention has no physical justification (idx 4). Confidence: high (text).
- HMS (USEPA Hydrologic Micro Services) is said to compute runoff with the curve-number method and to serve NLDAS/GLDAS runoff (idx 3). Confidence: high.

## Basin / climate / scale / timestep
- None. This is a generic review. Timestep is not discussed.

## Equations, parameters, ranges
- None in the text. The CN relation appears only as an image (see above).

## Calibration / validation / metrics
- None performed. Section 4 (idx 8) lists uncertainty sources (input data, parameters, calibration, structure) and equifinality, and notes that published model comparisons are hard to interpret because models differ in many respects. Confidence: high.

## Key author statements (secondary, citing others)
- Model performance is "mainly limited by the choice of model structure, not by parameters", attributed to Melsen et al. (2016) (idx 3). This is a secondary claim; Melsen et al. is not in the library. Confidence for what the authors wrote: high. Not independently verifiable here.
- Lumped models tend to over- or underestimate runoff (attributed to UCAR 2010, idx 7). Semi-distributed models are faster and need less data than distributed ones (Pechlivanidis et al. 2011, idx 7). Distributed models need a DEM, land use, gridded precipitation and soils, plus calibrated parameters for every cell (idx 7-8). Confidence: high (as stated).
- Model choice should follow objective, data availability, study size, needed output and simplicity (idx 8). Confidence: high.

## Applicability to small tropical/urbanised coastal catchments draining to an estuary (REVIEWER ADAPTATION, not author findings)
- Useful only as vocabulary for the D002 comparison (event vs continuous, lumped vs semi-distributed). It provides no performance evidence, no tropical, urban or coastal cases, and no timestep guidance.
- The Table 1 claim that empirical models are "best used in ungauged watersheds" is an assertion without evidence in this paper. It should not support regionalisation choices.

## Limitations
- Conference paper with no DOI and no original analysis. Most substantive claims are second-hand.
- No equations in machine-readable form.

## Page index summary
| Content | PDF idx |
|---|---|
| Abstract, introduction | 2 |
| Table 1 (structure classes) | 3 |
| Empirical / CN discussion, Fig. 1 | 3-4 |
| Conceptual models, HSPF Fig. 2 | 4-5 |
| Physical models, PIHM Fig. 3 | 5-6 |
| Spatial classes, Table 2 | 6-7 |
| Uncertainty (Sect. 4), Discussion (Sect. 5) | 8 |
