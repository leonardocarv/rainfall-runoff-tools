# D001 — Native ≤15 m terrain source and conditioning
- Date proposed: 2026-11-30
- Status: **proposed** (no user approval recorded)
- Evidence: docs/audit/PHASE0_TERRAIN.md

## Context
No free whole-basin DEM with native spacing ≤15 m was verified. IBGE RJ25 MDE is a 20 m surface model and fails the gate. Resampling coarser data is forbidden.

## Alternatives
(a) Stop terrain gate until compliant data obtained. (b) TanDEM-X 12 m DSM via DLR science proposal (DSM; canopy correction needed). (c) WorldDEM Neo 5 m DTM, commercial quote. (d) Hybrid: municipal LiDAR DTMs (Rio IPP, Niterói) + (b) or (c) upstream. (e) Formal requests to IBGE, INEA, CEPERJ, IPP and municipalities. Conditioning method (fill/breach/burn) deferred to Phase 2.

## Lead recommendation (not adopted)
Pursue (e) immediately and in parallel request (b) and a quote for (c); then decide between (b), (c) and (d). Conditioning to be proposed in Phase 2.

## Tradeoffs / rollback
Recorded in docs/audit/PHASE0_PROPOSAL.md. Approval, if given, must be quoted verbatim with date below; superseding requires a new record.

## Approval
pending — approval cannot be inferred from silence.

## Revision 2026-11-30 (append-only)
The threshold part is superseded by D011 (approved: ≤30 m native). The source choice and conditioning are still **proposed**. Revised options:
(a) IBGE RJ25 20 m (open; surface model; ±5 m). (b) ANADEM v1 30 m DTM (open; 1″ class, see the D011 open point). (c) Copernicus GLO-30 DSM / FABDEM DTM / AW3D30 (1″ class; licences to verify). (d) Hybrid: base DEM from (a) or (b) plus municipal LiDAR DTMs where available. (e) The ≤15 m options (TanDEM-X, WorldDEM Neo) remain possible but are no longer needed to pass the gate.

## Addendum 2026-11-30 (append-only)
User, in the Claude Code session: "1. Pode seguir com essa resolução, e. Pode avançar, 3.Iguais ao do modelo delft, por enquanto, 4. Não consigo passar as credencias da Ana agora. A configuração do delft você consegue nos diversos modelos que rodei".

Resolution question settled: 1″ products accepted (see D011 addendum). Source choice is **still pending confirmation**. The trailing "e." in item 1 was not read as choosing a source. Lead recommendation: ANADEM v1 (DTM, whole basin, no RJ25 classified-sheet gap) as base. RJ25 kept for comparison only, because it is a surface model with 1 m quantisation and has a gap on the Tijuca slopes.
