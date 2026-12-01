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

## Addendum 2026-12-01 — first calibration (approved: "aprovado, calibre com X2 livre")
- Gauge 59240000 Parque Ribeira; split sample: warm-up 2013, calibration 2014–2016 (1,007 obs
  days), validation 2017–2018 (681 days; not seen by the optimiser). Additional data under the
  approved sources (D014): ANA daily discharge 2013–2017, ERA5 time-series 2013–2016.
- Objective KGE (daily, local day); X1 10–3000 mm, X2 −2..1 mm/h, X3 5–1000 mm, X4 0.6–48 h;
  scipy differential evolution (popsize 12, maxiter 60, seed 20261201), 2,208 evaluations,
  converged. Behavioural set: KGE within 0.05 of the best (300 sets kept).
- Best: X1 593 mm, X2 −0.487 mm/h, X3 441 mm, X4 0.60 h (at lower bound; not identifiable
  from daily data). Exchange −42 to −68 mm/yr.
- Scores (best set): calibration KGE 0.60, NSE 0.20, bias +1 %; validation KGE 0.58,
  NSE 0.10, bias +10 %; band coverage 8–13 % (too narrow).
- Year-to-year: ERA5 P ~2,190 mm in both 2015 and 2016, observed runoff ~630 vs ~1,470 mm.
  Forcing or observation change (rating curve) suspected; to check before regionalisation.
- Tooling: `tools/pilot/calibrate_gauge.py`; ERA5 SSRD −1.9 J m-2 (2016-10-10 00 UTC) rounded
  to zero via an explicit tolerance (10 J m-2) in `discharge_pilot.hourly_forcing`.
- Status: calibration at one gauge only; regionalisation strategy still pending.
