# Rainfall–Runoff Toolkit | Claude Code implementation starter
This is an implementation specification, not an implemented hydrological model. Copy the contents (including `.claude`) into the existing repository after checking for conflicts. Put your articles in `references/library/` or set their location in the case config. Start Claude Code from the repository root and paste `START_PROMPT.md`. The initial task is an audit and decision proposal, not unattended implementation. All scientific choices below are candidates pending literature review and approval.

## Quick start
```bash
unzip rainfall-runoff-toolkit-claude.zip -d /tmp/rr-bootstrap
cd /path/to/rainfall-runoff-toolkit
# inspect before copying; do not overwrite existing files
cp -rn /tmp/rr-bootstrap/rainfall-runoff-toolkit/. .
claude
```
Use `/project-audit`, `/reference-review`, `/terrain-workflow`, `/forcing-workflow`, `/hydrology-workflow`, `/validation-workflow`, `/release-review` and `/handoff-update` as appropriate. The slash commands are project skills. No credentials or data are bundled.

## Development (Phase 1b skeleton)
```bash
conda create -n rainfall-runoff --file conda-linux-64.lock      # exact environment (linux-64)
conda run -n rainfall-runoff pip install --no-deps --no-build-isolation -e .
conda run -n rainfall-runoff python -m pytest -q
conda run -n rainfall-runoff rrt validate-config configs/guanabara.example.yaml
conda run -n rainfall-runoff rrt storage configs/guanabara.example.yaml
```
Always use the activated environment (or `conda run`). If the env's python is called directly, a `PROJ_DATA` exported by another environment can break CRS lookups. No hydrological model is implemented yet; see `docs/HANDOFF.md` and `docs/DECISIONS.md`.
