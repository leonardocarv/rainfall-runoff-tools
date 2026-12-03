# Rainfall–Runoff Toolkit (`rrt`)

`rrt` produces hourly freshwater discharge at the river mouths of an estuary, for use as
the river boundaries of coastal models. It is portable, and the first configured case is
Guanabara Bay (Rio de Janeiro, 14 rivers).

- **Model.** GR4H (hourly GR4) plus a directly connected impervious component, run as a
  200-member parameter ensemble.
- **Hindcast forcing.** ERA5 hourly (Copernicus CDS).
- **Forecast forcing.** NOAA GFS 0.25°, 0–120 h (NOMADS). Short-range GFS covers the ERA5
  delay and is labelled `gfs_bridge`.
- **River temperature (D019).** An optional lumped heat budget per outlet, driven by the
  same forcing; it adds water temperature to the product (`rrt-discharge-csv/2`).
- **Output.** A standard long-format CSV product, `rrt-discharge-csv/1`, with ensemble mean
  and p10/p50/p90 discharge. Every row is labelled `era5`, `gfs_bridge` or `gfs_forecast`
  and carries quality flags.
- **Coastal models.** Each model's repository converts the product. For Delft3D-4 that is
  deflt3d-operational, decision D074.

> **Status.** The operational chain runs (D018). **No Guanabara outlet is validated
> against independent observed discharge**, the river temperature is not validated either,
> and GFS is not bias-corrected. See
> `docs/MANUAL.md` §9 before using the output.

## Quick start

```bash
conda create -n rainfall-runoff --file conda-linux-64.lock
conda run -n rainfall-runoff pip install --no-deps --no-build-isolation -e .
conda run -n rainfall-runoff python -m pytest -q

conda activate rainfall-runoff
rrt validate-config configs/guanabara.example.yaml
rrt ops-hindcast configs/guanabara.example.yaml     # first spin-up from 2020 (~7 min)
rrt ops-cycle configs/guanabara.example.yaml        # one cycle: exit 0 ok, 3 degraded, 2 failed, 4 locked
```

Each cycle writes its product to `runs/ops/output/cycles/<YYYYMMDDHH>/`, as
`discharge.csv`, `outlets.csv` and `metadata.json`.

ERA5 needs a Copernicus CDS account, with your own key in `~/.cdsapirc`. GFS needs no
account. The Guanabara catchment raster is versioned in `configs/guanabara/`.

## Documentation

| Document | Content |
|---|---|
| [`docs/MANUAL.md`](docs/MANUAL.md) | **Start here.** Installation, running Guanabara, product format, setting up a new basin, coupling, troubleshooting |
| [`docs/OPERATIONS.md`](docs/OPERATIONS.md) | Operational cycle step by step, scheduling example, operational limits |
| [`docs/DATA_CONTRACTS.md`](docs/DATA_CONTRACTS.md) | Product and state file contracts |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) and `docs/decisions/` | Every scientific and data-source decision, with the approval record |
| [`docs/HANDOFF.md`](docs/HANDOFF.md) | Chronological work log |
| `docs/report/` | Technical report (LaTeX) for the Guanabara pilot and calibration |
| [`docs/SPECIFICATION.md`](docs/SPECIFICATION.md), [`docs/ROADMAP.md`](docs/ROADMAP.md) | Original specification and gates |

## Commands

| Command | Purpose |
|---|---|
| `rrt validate-config CONFIG` | Check a case YAML |
| `rrt storage CONFIG` | Report disk use against the configured budget |
| `rrt ops-cycle CONFIG [--now T] [--no-era5-fetch]` | Run a full cycle: ERA5 update, hindcast, GFS bridge and forecast, product |
| `rrt ops-hindcast CONFIG` | Advance the ERA5 state only |
| `rrt ops-export-hindcast CONFIG START END OUT` | Write an ERA5-only product for a period |

## Development

- Tests: `python -m pytest -q`. A synthetic estuary is run end to end in
  `tests/unit/test_ops_synthetic_case.py`.
- Lint and type checks: `ruff check src tests` and `mypy src`.
- Work with Claude Code follows `CLAUDE.md`, and the project skills live in `.claude/`.
- Commits follow `type(scope): message`.

Always use the activated environment, or `conda run -n rainfall-runoff`. If you call its
python directly, a `PROJ_DATA` variable from another environment can break CRS lookups.

## Data and licence

- **No data are bundled.** `data/` and `runs/` are git-ignored.
- **Source licences:**
  - ERA5: Copernicus licence (CC-BY-4.0);
  - GFS: US Government work, public domain;
  - ANADEM, IBGE BC25, GHSL, ESA WorldCover and ANA/INEA observations: see their
    decision records.
- **This package's licence is not yet defined.** Ask the maintainer before you
  redistribute it.
