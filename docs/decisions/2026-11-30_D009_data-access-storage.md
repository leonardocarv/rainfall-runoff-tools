# D009 — Data access, accounts and storage budget
- Date proposed: 2026-11-30
- Status: **approved** 2026-11-30 (revised itemised budget)
- Evidence: docs/audit/PHASE0_FORCING_OBSERVATIONS.md

## Context
~119 GiB free disk. Accounts needed: CDS (exists, verify new-CDS token and licences), ANA HidroWebService, NASA Earthdata, INMET; agreements with INEA, Alerta Rio, CEMADEN.

## Alternatives
Revision 2026-11-30: the first draft proposed a flat 50 GiB raw budget. That figure was a rounded margin, not a calculation, and would take ~42 % of the ~119 GiB free on a disk already 88 % used. It is replaced by the itemised budget below.

Estimated persistent raw volume (lead arithmetic from audit sizes, not provider-verified):
| Item | Estimate |
|---|---|
| ERA5, 10 yr hourly, 8 vars | ~0.16 GB |
| ERA5-Land, 10 yr hourly | ~0.76 GB |
| IMERG, 10 yr half-hourly | ~0.19 GB |
| WorldDEM Neo 5 m, ~9,000 km² basin + buffer | ~1.4 GB |
| TanDEM-X 12 m (alternative) | ~0.25 GB |
| Rio municipality LiDAR as 1 m DTM | ~4.8 GB |
| Observations (ANA, INMET, Alerta Rio) | tens of MB |
| **Total** | **~7–8 GB** |

Volumes outside that total:
- LiDAR point clouds: tens of GB; only needed if the DTM must be generated in-house.
- IFS/GFS forecasts: global files fetched by byte range (~0.3 GB per IFS HRES cycle, ~1 GB per GFS cycle), reduced to kB after basin subsetting. Transient. A one-year forecast archive would pass hundreds of GB through the cache and must be processed cycle by cycle.
- Derived terrain rasters (processed, not raw): ~1.4 GB per float32 layer at 5 m (~6–10 GB total); ~1–2 GB total at 12 m.

## Adopted budget (approved 2026-11-30)
- Raw data: ≤15 GB.
- Processed data: ≤15 GB.
- Transient cache: ≤10 GB, purged after each subsetting step.
- Hard ceiling: 40 GB total, with a warning before it is exceeded (to be enforced by the storage-budget check in the toolkit).
- LiDAR point clouds and any forecast-cycle archive require separate, item-specific approval.
- Samples first; no bulk download before per-asset approval (source, licence, size, access).
- Accounts still required: CDS (verify new-CDS token, accept ERA5/ERA5-Land licences), ANA HidroWebService, NASA Earthdata, INMET; agreements with INEA, Alerta Rio, CEMADEN.

## Tradeoffs / rollback
Recorded in docs/audit/PHASE0_PROPOSAL.md. Approval, if given, must be quoted verbatim with date below; superseding requires a new record.

## Approval
- 2026-11-30 — user, in the Claude Code session, replying to the revised proposal (raw ≤15 GB, processed ≤15 GB, cache ≤10 GB, 40 GB ceiling, item-specific approval for LiDAR point clouds and forecast archives): "Aprovado".
- Scope: storage budget and samples-first policy only. It does not approve any specific dataset, source, licence or download; each asset still needs per-asset approval. Account creation remains a user action.
