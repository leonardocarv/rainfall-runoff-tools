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
