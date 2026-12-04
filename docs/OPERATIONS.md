# Operations (D018)

The operational chain runs one command per cycle:

```bash
conda run -n rainfall-runoff rrt ops-cycle configs/guanabara.example.yaml
```

What it does, in order (details in `src/rainfall_runoff/operational.py`):

1. **ERA5 update.** It fetches the days missing on disk, up to today − `era5_latency_days`, from the CDS time-series product.
   - It uses the user's own `cdsapi` configuration and never reads it.
   - A failed fetch is logged and the cycle continues; the GFS bridge then covers more days.
2. **Hindcast.** It runs GR4H plus the impervious component from the latest stored ERA5 state to the last complete ERA5 hour, in monthly chunks.
   - Ensemble statistics go to `runs/ops/output/hindcast/era5_stats_YYYYMM.npz`.
   - A restart state is written after each chunk, and the last 14 are kept.
   - The first run spins up from `spinup_start_utc`; on this machine that takes about 7 minutes from 2020.
3. **GFS cycle.** It picks the newest 00/06/12/18 UTC cycle whose leads 0–120 are all on NOMADS.
   - The cycle before the newest counts as normal publication delay; anything older is `degraded`.
4. **Bridge.** It covers the hours from the end of ERA5 to the cycle time with leads 1–6 of each past cycle.
   - If a past cycle is missing, it uses leads 7–12 of the cycle before and flags them `fallback_bridge`.
   - A gap it cannot cover fails the cycle.
   - Bridge and forecast states are never stored.
5. **Product.** It writes `runs/ops/output/cycles/<YYYYMMDDHH>/{discharge.csv,outlets.csv,metadata.json}`.
   - The product holds the last `hindcast_days_in_product` days of ERA5, then the bridge, then the forecast.
   - The format is `rrt-discharge-csv/1`, described in `docs/DATA_CONTRACTS.md`; with `temperature_parameter_table` configured it is `rrt-discharge-csv/2`, which adds the river water temperature (D019).

Each run also leaves:
- a log at `runs/ops/logs/ops_<run>.log`;
- a summary at `runs/ops/output/status.json`;
- an exit code: 0 for ok, 3 for degraded and 2 for failed.

Other commands:

| Command | Effect |
|---|---|
| `rrt ops-hindcast CONFIG` | Advances the ERA5 state only. |
| `rrt ops-export-hindcast CONFIG START END OUT` | Writes the standard product from the stored ERA5 statistics. |
| `rrt ops-cycle CONFIG --now 2026-12-02T12:00Z --no-era5-fetch` | Replays a cycle at a chosen time. |

## Production (D023): Airflow and R2

The DAG `rrt_guanabara` (`airflow/dags/rrt_guanabara.py`, linked into the Airflow DAG folder)
runs daily at 08:30 UTC: `rrt ops-cycle` → `rrt publish` → `rrt publish-retention` and
`rrt ops-clean --keep-days 14`. Exit 3 (degraded) is published with its flags; exit 2 fails the
run; exit 4 (lock) is retried.

Delivery: bucket of the env file in `operational.publish.env_file`, prefix
`private/rivers/guanabara/<YYYYMMDDHH>/` with `discharge.csv`, `outlets.csv`, `metadata.json`,
`README.txt`, `hindcast/` (ERA5 since `hindcast_start_utc`) and `_READY.json` written last
(sizes and SHA-256). Consumers use a folder only when `_READY.json` exists. Folders older than
7 days are deleted. By hand:

```bash
rrt publish configs/guanabara.example.yaml            # last successful cycle
rrt publish-retention configs/guanabara.example.yaml
rrt ops-clean configs/guanabara.example.yaml --keep-days 14
```

Production runs from this working copy, which stays on `main` (user 2026-12-04: "produção
sempre na main"). Development happens on branches in a separate git worktree (for example
`git worktree add ../rainfall-runoff-tools-dev -b <branch>`); a change reaches production only
when it is merged into `main` here, and then at the next DAG run. The conda environment's
editable install points to this copy.

## Scheduling without Airflow (example, not installed)

GFS leads up to f120 are usually complete about 4–5 h after the cycle time. A crontab line for the user:

```cron
# m  h        dom mon dow  command
30   4,10,16,22 *   *   *  cd /path/to/rainfall-runoff-tools && conda run -n rainfall-runoff rrt ops-cycle configs/guanabara.example.yaml >> runs/ops/cron.log 2>&1 || echo "rrt ops-cycle exit $?" | mail -s rrt-ops "$USER"
```

Alerting relies on the exit code and on `status.json`. The scheduler (cron, systemd or Airflow) decides how to notify. No global settings are changed by the toolkit.

## Delft3D-4

The converter lives in deflt3d-operational, as decision D074 on branch `feat/rivers-rrt-series`. A river is mapped to a product outlet with a spec row:

```
river Rio_Guapi-Macacu boundary Rio_Guapi-Macacu series rio_guapi_macacu
```

The build then needs `--river-series runs/ops/output/cycles/<cycle>`. This is not yet wired into its `ops_cycle.sh`.

## IFS forecast (D022)

With `forecast_provider: ifs` the forecast and the bridge use ECMWF IFS 0.25° open data; GFS
is used only where an IFS cycle is missing (rows flagged `gfs_fallback`, run `degraded`).
IFS steps are 3-hourly and split into hours (see `providers/ifs.py`). One forecast transfers
about 160 MB from data.ecmwf.int (slow from some networks: several minutes); only cropped
steps are kept in `ifs_dir`. The ECMWF server keeps about 3 days, so a chain that does not
run for more than ~3 days will bridge the older part with GFS until it catches up.

## Limits that matter in operations

- **River temperature is unvalidated (D019).** It comes from a lumped heat budget with assumed parameter ranges; no river temperature observation has been compared yet.

- **Lowland outlets are probably overestimated.** At INEA Reta Nova the regional ensemble gave +270 % to +450 % bias (D021); only the Caceribu has its own table.
- **No outlet is validated.** The 14 outlets have no independent observed discharge. The parameters are a regional ensemble from two upland gauges, transferred by Kirpich tc (D018 item 4).
- **IFS/GFS are not bias-corrected**, and IFS hourly values are disaggregated from 3-h steps.
- **The GFS forcing is not bias-corrected.** The model was calibrated with ERA5, and the forecast inherits any GFS-versus-ERA5 difference.
- **GFS hourly rain comes in steps of 1/16 mm.** APCP is packed at 0.0625 mm. Totals are conserved, but small hourly amounts are quantised. Radiation is packed at 0.02–1 W m⁻², so small negative increments at dusk are rounding: they are set to 0 and counted (`*_rounded_to_zero`).
- **One cycle at a time.** A lock on `state_dir/.lock` makes a second concurrent run exit with code 4 and do nothing.
- **ERA5T may be revised.** Recent ERA5 days are preliminary, and past states are not recomputed after a revision.
- **NOMADS keeps about 10 days.** Outages longer than `bridge_max_days` (9) stop the chain until ERA5 catches up.
