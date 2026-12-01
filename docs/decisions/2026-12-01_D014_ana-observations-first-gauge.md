# D014 — Observed discharge from ANA HidroWebService; first independent gauge

Date: 2026-12-01. Status: **approved** (source, first gauge and period).

## Context
The user supplied personal HidroWebService credentials (local `.ana.env`, git-ignored)
and asked to compare model results with ANA data. The API was inspected from its
published OpenAPI document (`https://www.ana.gov.br/hidrowebservice/api-docs`) and the
user manual (`manual-hidrowebservice_publica.pdf`, gov.br/ana).

## Findings (2026-12-01)
- Inventory RJ: 1,967 stations; dozens of fluviometric stations fall in the v3_b10
  catchments.
- January 2023 (period of the preliminary run): no observed discharge available.
  Telemetry: only 59245002 Quizanga returned data, stage only. Conventional series
  (discharge, stage, rating curve, gaugings) Feb 2022–Jan 2023: empty for the 9 main
  gauges. INEA-operated gauges (e.g. 59248900 Barragem CEDAE, 59237000 Japuíba) return
  no conventional discharge in any year tested.
- 59240000 Parque Ribeira (Rio Macacu, ANA/SGB-CPRM, ANA area 289 km², closed 2019-02):
  consistent (level 2) daily discharge, rating-curve derived; 2018 complete (365 d),
  4 gaugings in 2018.
- Drainage-area check (ANA area vs D8 accumulation of v3_b10, max within ±3 cells):
  within ~2 % at 9 gauges (e.g. 1070/1075, 353/351, 289/287, 256/255, 235/236 km²).

## Decision
Use ANA HidroWebService as the observation source. First independent comparison:
59240000 Parque Ribeira, calendar year 2018, daily, uncalibrated GR4H ensemble.
ERA5 for 2017 (warm-up) and 2018 requested as two yearly CDS requests (~14 MB each).

## Method choices recorded (proposals within the approved scope; reversible)
- Pour point: max D8 accumulation within 3 cells of the inventory coordinates; ANA area
  not used to choose the cell. Delineated 286.6 km² (−0.8 %).
- ANA daily values refer to local days: fixed UTC−3; the 1 h DST shift (Jan–Feb 17 and
  Nov 4–Dec 2018) is not applied.
- Missing observed days excluded, never zero. Metrics: NSE, NSE(log), KGE, bias, band
  coverage. No parameter fitting to these data.
- To free CDS queue slots, the queued July and August 2023 requests were cancelled
  (re-requested later by the sequential script); February 2023 kept.

## Alternatives
INEA's own data portal (recent discharge for INEA gauges, new source, needs approval);
Quizanga stage for event timing only (no rating curve).

## Approval
User 2026-12-01: "vamos fazer 2018 então" (after the proposal of Parque Ribeira and an
ERA5 download for an overlapping period). Licence/terms of ANA data use: to record.

## Security note
On 2026-12-01 a redaction command failed (file uses `key: value`) and the credentials
were displayed in the session transcript (not in any repository file). The user was
advised to change the password.
