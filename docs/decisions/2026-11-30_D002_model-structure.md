# D002 — Model structure and timestep
- Date proposed: 2026-11-30
- Status: **proposed** (no user approval recorded)
- Evidence: docs/audit/PHASE0_PROPOSAL.md §2; references/notes/_method_matrix.md

## Context
The library supports continuous conceptual hourly structures (herrnegger2015, liu2002) and daily comparisons (chiew1993). GR4J/GR4H, standard HBV and SCS-CN are not in the library.

## Alternatives
M0 benchmarks; M1 SCS-CN + UH event model; M2 continuous conceptual hourly per incremental sub-basin (HBV-type, GR-type); M3 distributed TOPKAPI-like.

## Lead recommendation (not adopted)
M2 as core, comparing ≥2 structures on gauged basins, with an impervious-area component; M0 mandatory benchmarks; selection after D008 literature.

## Tradeoffs / rollback
Recorded in docs/audit/PHASE0_PROPOSAL.md. Approval, if given, must be quoted verbatim with date below; superseding requires a new record.

## Approval
pending — approval cannot be inferred from silence.

## Addendum 2026-11-30 (append-only)
User, in the Claude Code session: "1. Pode seguir com essa resolução, e. Pode avançar, 3.Iguais ao do modelo delft, por enquanto, 4. Não consigo passar as credencias da Ana agora. A configuração do delft você consegue nos diversos modelos que rodei".

Item 3 asked for the same choices as the Delft model. The Delft model has **no counterpart** for this decision: it uses observed or constant river flows and runs no rainfall–runoff model. The decision therefore stays **proposed**. The Delft constant inflows (14 rivers, total 150.82 m³/s, from the project tables, D058) are a ready-made benchmark (M0) for comparison.

## Addendum 2026-12-01: GR4H approved
Recommendation put to the user:
- GR4H as core (continuous, hourly, 4 parameters, suited to ungauged transfer);
- an HBV-type model as structural comparison;
- an impervious-area component;
- an uncalibrated illustrative run with literature parameter ranges and an uncertainty band.

User: "aprovado GR4H, use Penman-Monteith calculada com variáveis do ERA5, aprovo ERA5 e ponderação dos dados".

Recorded as **approved: GR4H as the core model structure (hourly)**.
- Not explicitly approved, so still pending: the HBV-type comparison and the impervious-area component. (Update 2026-12-01: the impervious component was approved in the D002 addendum and its formulation in D015.)
- Equations: GR4J (Perrin et al. 2003) with the hourly adaptation of the GR4H reference implementation (airGR). These are supplementary sources, not in the user's library; they are used under this approval and are listed for D008 verification.
- Parameters: not calibrated (no observed discharge). Any result is labelled illustrative.

## Addendum 2026-12-01 — X4 bounds from the time of concentration
Approval: user 2026-12-01 "todos aprovados" (proposals: shorten the X4 range for small
catchments; ANA rain-gauge check; remaining 2023 ERA5 via the time-series product).
Implemented rule (reversible; `--x4-tc-factors 0.5 2`): X4 ~ U(0.5 tc, 2 tc), floor 0.6 h,
with tc from Kirpich (1940) on the longest D8 flow path and its mean slope over the conditioned
DEM (`rainfall_runoff.terrain.flowpath`). Kirpich is outside its calibration domain here and is
an order-of-magnitude rule; citation to verify under D008. Resulting bounds: 0.6–2.6 h (Iriri)
to 5.4–21.7 h (Caceribu); Parque Ribeira tc 3.6 h. At Parque Ribeira 2018 the 1-day delay of
the 26–70 h range disappears (best lag 0, r 0.61); NSE/KGE barely change (volume dominates).
The full pilot `discharge_pilot_v1` (2023-09 to 2024-01, 300 members) uses this rule.
