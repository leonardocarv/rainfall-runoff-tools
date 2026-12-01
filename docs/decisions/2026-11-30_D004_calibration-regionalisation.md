# D004 — Calibration and ungauged-basin strategy
- Date proposed: 2026-11-30
- Status: **proposed** (no user approval recorded)
- Evidence: docs/audit/PHASE0_PROPOSAL.md §3

## Context
~25 ANA stations with discharge periods; upland gauges are the best candidates; urban and lowland stations are possibly tidal. No regionalisation evidence in the library.

## Alternatives
U1 similarity donors; U2 parameter regression; U3 joint regional calibration; U4 a-priori parameters; U5 area-ratio benchmark.

## Lead recommendation (not adopted)
U1+U3 with a multi-donor ensemble; leave-one-basin-out evaluation; unvalidated outputs labelled as scenarios.

## Tradeoffs / rollback
Recorded in docs/audit/PHASE0_PROPOSAL.md. Approval, if given, must be quoted verbatim with date below; superseding requires a new record.

## Approval
pending — approval cannot be inferred from silence.

## Addendum 2026-11-30 (append-only)
User, in the Claude Code session: "1. Pode seguir com essa resolução, e. Pode avançar, 3.Iguais ao do modelo delft, por enquanto, 4. Não consigo passar as credencias da Ana agora. A configuração do delft você consegue nos diversos modelos que rodei".

Item 3 asked for the same choices as the Delft model. The Delft model has **no counterpart** for this decision: it uses observed or constant river flows and runs no rainfall–runoff model. The decision therefore stays **proposed**. The Delft constant inflows (14 rivers, total 150.82 m³/s, from the project tables, D058) are a ready-made benchmark (M0) for comparison.

Item 4: ANA HidroWebService credentials are not available now. Evidence from the Delft project (D058): the public ANA telemetry and `HidroSerieHistorica` returned **no discharge** for the Guanabara rivers in 2020–2023 (INEA gauges report level or rain only). Calibration and validation data are therefore unconfirmed. Without observed discharge, outputs will be labelled unvalidated scenarios.
