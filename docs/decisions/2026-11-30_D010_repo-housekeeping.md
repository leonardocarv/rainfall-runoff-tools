# D010 — Repository housekeeping and first commit
- Date proposed: 2026-11-30
- Status: **approved** 2026-11-30
- Evidence: git status

## Context
docs/rainfall-runoff-toolkit-claude.zip duplicates the starter. Git author is configured as Leonardo Carvalho; CLAUDE.md requires checking attribution with the user. Nothing committed or pushed yet.

## Alternatives
Zip: (a) untrack/remove, (b) keep. Commit: (a) one conventional commit 'docs(audit): phase 0 audit' on a branch, (b) wait.

## Adopted (approved 2026-11-30)
Exclude the zip from git; commit the Phase 0 audit on a branch phase0-audit after your OK on author attribution; no push.

## Tradeoffs / rollback
Recorded in docs/audit/PHASE0_PROPOSAL.md. Approval, if given, must be quoted verbatim with date below; superseding requires a new record.

## Approval
- 2026-11-30 — user, in the Claude Code session: "Pode avançar com esses dados. Pode deixar em uma branch separada, depois fazemos o merge. Siga o meu padrão de commit messages".
- Scope adopted: work on a separate branch (`phase0-audit`), merge later by the user; no push. Commit messages follow the user's existing pattern (`type(scope): summary (Dxxx)`, English, prose body when needed, `Co-Authored-By` and `Claude-Session` trailers), observed in the user's other repositories (deflt3d-operational, wrf-tools). Git author stays as configured (Leonardo Carvalho). The bootstrap zip `docs/rainfall-runoff-toolkit-claude.zip` is kept on disk but ignored by git.
