# D006 — Reproducible software environment
- Date proposed: 2026-11-30
- Status: **approved** 2026-11-30 (confirmed by the user the same day)
- Evidence: docs/audit/PHASE0_ENVIRONMENT.md

## Context
Base env is Python 3.9 without rasterio/cfgrib/terrain engine; conda and uv are available; no sudo assumed.

## Alternatives
(a) conda-forge environment.yml + conda-lock. (b) uv + pyproject + uv.lock with binary wheels. (c) Container (docker not installed).

## Adopted (approved 2026-11-30)
(a) conda-forge with Python 3.12 and a lock file (simplest for GDAL/eccodes/terrain binaries); pyproject for the package itself.

## Tradeoffs / rollback
Recorded in docs/audit/PHASE0_PROPOSAL.md. Approval, if given, must be quoted verbatim with date below; superseding requires a new record.

## Approval
- 2026-11-30 — user, in the Claude Code session: "Pode avançar com esses dados. Pode deixar em uma branch separada, depois fazemos o merge. Siga o meu padrão de commit messages".
- Scope adopted: dedicated conda-forge environment, Python 3.12, with a lock file; `pyproject.toml` for the package. No change to the base environment. The user replied to the lead's question "Avanço para D006/D010 (ambiente do projeto e primeiro commit)?". If the user meant only D010, this record will be superseded.

## Addendum 2026-11-30 (append-only)
User, in the Claude Code session: "1. Pode seguir com essa resolução, e. Pode avançar, 3.Iguais ao do modelo delft, por enquanto, 4. Não consigo passar as credencias da Ana agora. A configuração do delft você consegue nos diversos modelos que rodei".
Item 2 ("Pode avançar") confirms D006.
