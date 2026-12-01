# D007 — Pilot projected CRS
- Date proposed: 2026-11-30
- Status: **approved (provisional, "por enquanto")** 2026-11-30
- Evidence: docs/audit/PHASE0_TERRAIN.md

## Context
The whole pilot area lies in UTM zone 23S (lon −48° to −42°); RJ25 is distributed in SIRGAS 2000 / UTM 23S and 24S.

## Alternatives
SIRGAS 2000 / UTM 23S (EPSG:31983); an equal-area CRS for area statistics (e.g. SIRGAS 2000 Brazil Polyconic or Albers).

## Lead recommendation (not adopted)
EPSG:31983 for the Guanabara config (config value, not core).

## Tradeoffs / rollback
Recorded in docs/audit/PHASE0_PROPOSAL.md. Approval, if given, must be quoted verbatim with date below; superseding requires a new record.

## Approval
pending — approval cannot be inferred from silence.

## Addendum 2026-11-30 (append-only)
User, in the Claude Code session: "1. Pode seguir com essa resolução, e. Pode avançar, 3.Iguais ao do modelo delft, por enquanto, 4. Não consigo passar as credencias da Ana agora. A configuração do delft você consegue nos diversos modelos que rodei".

**Adopted, same as the user's Delft3D Guanabara model (deflt3d-operational D018):** EPSG:32723 (WGS 84 / UTM 23S). This also matches the CRS stored in the IBGE RJ25 files. SIRGAS 2000 / UTM 23S (EPSG:31983) differs by less than 1 m. Set in the case config only.
