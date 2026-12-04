# User manual — Rainfall–Runoff Toolkit (`rrt`)

This manual is for someone who receives the package and has to run it: for Guanabara Bay,
which is configured already, or for a new estuary. It describes what the code does today
(December 2026). The reasons behind each choice are in `docs/DECISIONS.md` and
`docs/decisions/`, and the product format is defined in `docs/DATA_CONTRACTS.md`.

Contents
1. What the package does
2. Installation
3. Main ideas
4. Running Guanabara Bay
5. The discharge product
6. Setting up a new basin
7. Coupling to coastal models
8. Troubleshooting
9. Known limits
10. Repository map

---

## 1. What the package does

`rrt` turns gridded meteorology into hourly freshwater discharge at the river mouths of an
estuary, for use as river boundaries of a coastal model (Delft3D-4 today, ROMS later).

- **Model.** GR4H, the hourly GR4 model, plus a directly connected impervious-area
  component. It runs as a 200-member parameter ensemble for each outlet.
- **Hindcast forcing.** ERA5 hourly reanalysis (Copernicus CDS), on the 0.25° grid.
- **Forecast forcing.** ECMWF IFS 0.25° open data (D022; 3-hourly steps split into hours),
  with NOAA GFS 0.25° from NOMADS as fallback; or GFS only (`forecast_provider: gfs`).
- **ERA5 delay.** ERA5 arrives about 5–6 days late. That gap is filled with the first
  six hours of each past forecast cycle, labelled `ifs_bridge` or `gfs_bridge`.
- **Abstractions (D020).** Constant withdrawals can be subtracted from an outlet; in
  Guanabara 6.4 m³/s for the Imunana intake on the Guapi-Macacu.
- **Outlet-specific parameters (D021).** An outlet with its own calibration (Caceribu, at
  INEA Reta Nova) uses its own ensemble; the others use the regional one.
- **Evapotranspiration.** FAO-56 hourly Penman–Monteith, computed from the same
  meteorological fields.
- **River water temperature (optional, D019).** A lumped heat budget per outlet: inflow at
  a mix of groundwater and rain temperatures, relaxed towards the equilibrium temperature of
  the same ERA5/GFS fields, over a residence time tied to the catchment's travel time.
- **Output.** A standard CSV product: `rrt-discharge-csv/1`, or `/2` when temperature is
  enabled. Each coastal-model repository converts it to its own input format; the package
  itself has no model-specific writers.

What it does **not** do:
- It does not validate discharge where nothing has been observed. Every outlet is flagged
  `unvalidated` unless the config lists it as validated against independent observed data.
- It does not bias-correct GFS.
- It does not handle tides, backwater, reservoirs or water transfers.
- Its water temperature is not validated: no river temperature observation has been
  compared yet.

## 2. Installation

You need Linux x86-64 and conda (Miniforge or Miniconda).

```bash
git clone <repository-url> rainfall-runoff-tools
cd rainfall-runoff-tools
conda create -n rainfall-runoff --file conda-linux-64.lock     # exact, pinned environment
conda run -n rainfall-runoff pip install --no-deps --no-build-isolation -e .
conda run -n rainfall-runoff python -m pytest -q               # expect: all tests pass
conda run -n rainfall-runoff rrt --help
```

On another platform, create the environment from `environment.yml` instead; its header
explains the exact command.

Always run inside the environment, either activated or through
`conda run -n rainfall-runoff`. If you call the environment's `python` directly, it can pick
up a `PROJ_DATA` variable from another environment, and CRS lookups then fail.

**ERA5 access (needed for hindcast updates).**
1. Create a Copernicus CDS account.
2. Accept the ERA5 licence on the CDS website.
3. Put your own key in `~/.cdsapirc`, as the `cdsapi` documentation describes.

The package passes requests to `cdsapi` and never reads, prints or logs that file. Never
commit it.

**GFS access.** It is anonymous HTTPS to `nomads.ncep.noaa.gov`, so you need no account.

## 3. Main ideas

| Term | Meaning |
|---|---|
| **Case** | One YAML file in `configs/`. Every path in it is relative to the YAML file. Nothing in the code is specific to one basin. |
| **Outlet** | A river mouth, i.e. a river boundary of the coastal model. Its `outlet_id` is the key used in every file. |
| **Catchment raster** | A GeoTIFF of integer labels (0 = outside) in a projected CRS. Each outlet has exactly one label, and it covers that outlet's incremental drainage area. |
| **Catchment table** | A CSV with one row per outlet: `outlet_id, label, area_km2, tc_kirpich_h, imp_lo, imp_hi`. |
| **Parameter table** | A CSV of ensemble members: `member, donor, X1_mm, X2_mm_per_h, X3_mm, X4_donor_h, tc_donor_h, u_imp`. One table serves all outlets. |
| **Forcing kind** | Where an hour's discharge came from: `era5` (analysis), `gfs_bridge` (short-range GFS standing in for late ERA5), or `gfs_forecast`. Every row of the product carries this label, and the kinds are never mixed silently. |
| **State** | The GR4H stores and unit-hydrograph queues at an hour, written to `state_dir/era5_<YYYYMMDDTHH>.npz`. Only states driven by ERA5 are stored, so a forecast never becomes an initial condition. |

### How the parameters reach each outlet

Each member's X1, X2 and X3 are used as they are. X4 is scaled per outlet from the donor
gauge:

```
X4_outlet = clip(X4_donor * tc_outlet / tc_donor, 0.6, 48) h
f_imp     = imp_lo + u_imp * (imp_hi - imp_lo)
```

- `tc` is the Kirpich time of concentration.
- `imp_lo` and `imp_hi` bracket the directly connected impervious fraction. In Guanabara
  they come from GHSL built-up surface and ESA WorldCover.

### What one cycle does

`rrt ops-cycle` runs these steps in order:
1. Fetch the ERA5 days that are missing.
2. Run the hindcast from the last stored state to the last complete ERA5 hour.
3. Pick the newest complete GFS cycle.
4. Cover the hours between the end of ERA5 and the cycle time with the GFS bridge.
5. Run the 120-hour forecast.
6. Write the product.

`docs/OPERATIONS.md` describes each step in detail.

## 4. Running Guanabara Bay

### 4.1 Files

| Item | Where | In git? |
|---|---|---|
| Case config | `configs/guanabara.example.yaml` | yes |
| Outlet inventory (14 Delft3D river boundaries) | `configs/guanabara/outlets_delft3d.csv` | yes |
| Catchment table | `configs/guanabara/catchments_v3_b10.csv` | yes |
| Parameter table (200 members) and provenance | `configs/guanabara/parameters_regional_v1.{csv,json}` | yes |
| Temperature parameter table (200 members) and provenance | `configs/guanabara/temperature_params_v1.{csv,json}` | yes |
| Catchment raster (EPSG:32723, 30 m, 224 kB) | `configs/guanabara/catchments_v3_b10.tif` | yes |
| ERA5 files (box N −22, W −44, S −23.25, E −42.5) | `data/raw/era5/timeseries_8var/` (about 160 MB for 2013–2026) | **no** |

`data/` and `runs/` are git-ignored, so ERA5 must be fetched (below) or copied. The
catchment raster is versioned. Rebuilding it takes the whole terrain chain (section 6.2,
route B) plus the ANADEM and BC25 inputs.

You can also leave ERA5 to the package: on the first cycle it fetches everything from
`spinup_start_utc` (2020-01-01) in a single CDS request. That request can wait in the CDS
queue for a long time. It is faster to fetch one year per request before the first cycle:

```bash
for y in 2020 2021 2022 2023 2024 2025; do
  python tools/audit/era5_timeseries_fetch.py data/raw/era5/timeseries_8var \
    $y-01-01 $y-12-31 -22.0 -44.0 -23.25 -42.5 \
    total_precipitation 2m_temperature 2m_dewpoint_temperature \
    10m_u_component_of_wind 10m_v_component_of_wind \
    surface_solar_radiation_downwards surface_thermal_radiation_downwards surface_pressure
done
```

Run that loop inside the environment. Each file is written atomically and logged in
`manifest.jsonl`, and a file that already exists is skipped.

### 4.2 Check the config

```bash
rrt validate-config configs/guanabara.example.yaml
rrt storage configs/guanabara.example.yaml          # disk use against the D009 budget
```

### 4.3 First run (spin-up)

```bash
rrt ops-hindcast configs/guanabara.example.yaml      # 2020 -> last ERA5 hour; about 7 min
rrt ops-cycle configs/guanabara.example.yaml         # about 10 s once the states exist
echo $?                                              # 0 ok, 3 degraded, 2 failed, 4 locked
```

Outputs:
- the product in `runs/ops/output/cycles/<YYYYMMDDHH>/`, named after the GFS cycle;
- the summary in `runs/ops/output/status.json`;
- the log in `runs/ops/logs/ops_<run>.log`.

### 4.4 Routine runs

In production (D023) Airflow runs the daily cycle and publishes it to R2; see
`docs/OPERATIONS.md`, section "Production". Without Airflow:

Run `rrt ops-cycle CONFIG` four times a day, about 4.5 h after each GFS cycle
(00/06/12/18 UTC). An example crontab line is in `docs/OPERATIONS.md`; it is not installed.
The scheduler should alert when the exit code is not 0.

Other useful commands:

```bash
# replay a cycle as if it were another time, without contacting the CDS
rrt ops-cycle configs/guanabara.example.yaml --now 2026-12-02T16:00Z --no-era5-fetch
# long ERA5-only series in the same product format (e.g. for a Delft3D hindcast)
rrt ops-export-hindcast configs/guanabara.example.yaml 2025-01-01T00:00Z 2025-12-31T23:00Z out/era5_2025
```

### 4.5 Plausibility checks for Guanabara

None of these is a validation.

- **Hindcast mean, 2021–2026.** The total inflow to the bay is about 124 m³/s. The constant
  discharges in the Delft3D case add up to 151 m³/s.
- **Guapi-Macacu.** About 52 m³/s. The CEDAE gauge measured 41–45 m³/s, but it covers only
  1,075 of the outlet's 1,266 km².

## 5. The discharge product

Each cycle writes three files into one folder. The full contract is in
`docs/DATA_CONTRACTS.md`.

**`discharge.csv`** has one row per outlet and per hourly interval `[start, end)`.

```
outlet_id,interval_start_utc,interval_end_utc,forcing_kind,forecast_reference_time_utc,
lead_time_h,q_mean_m3s,q_p10_m3s,q_p50_m3s,q_p90_m3s,n_members,quality_flag
```

- Values are **interval means**. Every time is UTC, with a `Z` suffix.
- `q_mean_m3s` is additive: you can sum it over outlets or average it over time.
- `q_p10_m3s`, `q_p50_m3s` and `q_p90_m3s` are per-row percentiles. **Do not sum them.**
- `forcing_kind` is `era5`, `ifs_bridge`, `ifs_forecast`, `gfs_bridge` or `gfs_forecast`.
- `quality_flag` holds flags separated by `;`:
  - `unvalidated` — no independent observed discharge for the outlet;
  - `fallback_bridge` — the hour was covered by leads 7–12 of the previous cycle (IFS or GFS);
  - `old_cycle` — the forecast comes from an older cycle than usual;
  - `gfs_fallback` — GFS was used because the IFS cycle was missing;
  - `net_of_withdrawal` — the outlet's discharge is after a configured abstraction;
  - `withdrawal_limited` — at least one member had less water than the abstraction that
    hour (it was floored at zero).

**Schema /2 (temperature enabled)** adds four columns after `q_p90_m3s`:
- `t_mean_c` — water temperature at the outlet in °C, interval mean. It is the
  **discharge-weighted** ensemble mean, so `q_mean_m3s × t_mean_c` gives the mean heat
  carried by the river. To combine outlets, weight their temperatures by discharge.
- `t_p10_c`, `t_p50_c`, `t_p90_c` — per-outlet percentiles over the members.

**`outlets.csv`** is the outlet inventory plus `label`, `area_km2` and the model area.

**`metadata.json`** records:
- the schema, the run and the GFS cycle;
- the end of ERA5 and the bridge segments;
- SHA-256 checksums of the configuration tables;
- the counts of rounding adjustments.

A missing value is never written as 0. If any forcing hour that is needed is missing, the
cycle fails instead of filling it.

## 6. Setting up a new basin

The operational code is generic. A synthetic estuary in another UTM zone runs end to end in
`tests/unit/test_ops_synthetic_case.py`, with no change to the core code. A new basin needs
five things:

1. a case YAML;
2. an outlet inventory;
3. a catchment raster and table;
4. a parameter table;
5. ERA5 files for a box that covers the catchments.

The steps below go in order. Each one is a scientific choice: write it down in your own
decision log (the template is in `docs/decisions/`) before you use the results.

### 6.1 Outlets and estuary

Write `configs/<case>/outlets.csv`. The only required column is `outlet_id`, with lowercase
names such as `rio_x`. Every other column is copied into the product's `outlets.csv`. The
Guanabara file keeps:
- `delft3d_boundary` — the boundary name in the Delft3D model;
- `lon` and `lat`;
- `source` and `qc_status`.

If the coastal model already exists, take its river boundaries as the outlets, so the
names match. `tools/audit/delft3d_bnd_to_lonlat.py` turns a Delft3D `.bnd` file and its
`.grd` into lon/lat points. `tools/audit/ldb_to_estuary.py` builds the estuary polygon from
a land boundary (`.ldb`). You only need that polygon for the terrain step below.

### 6.2 Catchments: raster and table

The package needs these properties:
- **CRS.** The raster is in a **projected** CRS in metres, such as the local UTM zone.
- **Labels.** It has one integer label per outlet, and 0 outside the catchments.
- **Incremental areas.** Every cell drains to exactly one outlet, and no area is counted
  twice. The model treats each outlet independently and does no routing between outlets.
- **Matching areas.** For every label, `area_km2` in the table agrees with the raster area
  within 1 %. The code checks this and stops if they disagree.

There are two ways to build the raster.

**Route A: your own delineation.** Use any GIS (TauDEM, WhiteboxTools GUI, ArcGIS, QGIS)
or catchments that are already published. Then:
1. Rasterise them to labels 1…K on a projected grid of 30 m or finer.
2. Compute `tc_kirpich_h` for each catchment. Kirpich (1940) gives
   tc [min] = 0.0195 L^0.77 S^−0.385, with L the longest flow path in metres and S its
   mean slope. With a D8 pointer and a DEM in WhiteboxTools coding, the package helpers do
   this:
   ```python
   from rainfall_runoff.terrain.flowpath import longest_flow_path, kirpich_tc_hours
   fp = longest_flow_path(pointer_masked, dem, outlet_rowcol, cell_m)
   tc = kirpich_tc_hours(fp.length_m, max(fp.slope, 1e-4))
   ```
   `tools/ops/build_regional_parameters.py` (function `tc_of_mask`) shows how to pick the
   outlet cell inside a mask.
3. Choose `imp_lo` and `imp_hi`, the impervious-fraction bounds with 0 ≤ lo ≤ hi < 1. For
   rural catchments `0,0` is acceptable. `tools/pilot/impervious_fraction.py LABEL_TIF OUT`
   computes the GHSL (lower) and WorldCover (upper) fractions per label. It expects the
   GHSL and WorldCover tiles for your area under `data/raw/` (see its docstring); the tile
   names are currently set for Guanabara at the top of the file.

**Route B: the project's terrain chain.** This is how Guanabara was built (D012). The
tools are in `tools/pilot/` and `tools/audit/`. They are scripts with Guanabara defaults,
not package commands.
1. `tools/audit/fetch_tiff_tiles_by_range.py` downloads DEM tiles. Guanabara used ANADEM v1
   at 30 m.
2. `tools/pilot/terrain_pilot.py CONFIG TILE_DIR OUT_NAME [--snap-mode water --outlet-rivers … --burn-lines … --burn-names … --burn-depth 10]`
   - It mosaics the DEM, reprojects it to the case CRS, masks the estuary, breaches and
     fills depressions, and computes the D8 pointer and accumulation (WhiteboxTools).
   - It snaps the outlets and reports a truncation check on the grid edge. Grid-edge cells
     that drain to the estuary must be zero.
3. `tools/pilot/discharge_pilot.py TERRAIN_RUN OUT_NAME` writes the per-outlet label raster
   `catchments_by_outlet.tif` and a `summary.json` with area, Kirpich tc and impervious
   bounds. It is otherwise an uncalibrated illustration.
4. `tools/ops/build_regional_parameters.py` copies the raster into `configs/guanabara/`
   and writes the catchment table. Its paths, donors and
   outlet file are constants at the top of the file. Copy the script for your case and edit
   them.

Review the result on a map before going on. Check that:
- each catchment drains to the right mouth;
- no area that drains to the estuary is missing;
- canals and diversions are handled as you intend. D8 cannot split a flow.

### 6.3 Parameters

GR4H's four parameters are:
- X1 — production store, mm;
- X2 — exchange, mm/h;
- X3 — routing store, mm;
- X4 — unit-hydrograph time base, h.

Pick one of three options, in this order of preference.

**(a) Calibrate at gauges inside or near your basin.** This is the recommended option.
`tools/pilot/calibrate_gauge.py` does a split-sample calibration:
- KGE on daily flow, by differential evolution;
- a validation period that the optimiser never sees;
- it saves `runs/<out>/evaluated_params.npy`, with columns X1, X2, X3, X4 and KGE;
- the default rain is ERA5, which matches the operational forcing.

Its observation reader expects ANA HidroWeb daily JSON (`--obs`). For other gauge formats,
write a small reader with the same output: daily discharge indexed by local date, with
missing days left missing. Calibrate with **the same forcing that will run in operations**,
i.e. ERA5.

Then pool the behavioural sets into a regional ensemble:

```python
import numpy as np
from pathlib import Path
from rainfall_runoff.parameters import Donor, regional_ensemble, write_table

donors = [
    Donor("gauge_a", np.load("runs/calib_gauge_a/evaluated_params.npy"), tc_hours=5.2),
    Donor("gauge_b", np.load("runs/calib_gauge_b/evaluated_params.npy"), tc_hours=3.1),
]
table = regional_ensemble(donors, n_per_donor=50, seed=20261202)  # KGE within 0.05 of best
write_table(table, Path("configs/<case>/parameters_regional_v1.csv"))
```

`tc_hours` is the Kirpich tc of the **gauge's** catchment, not the outlet's. Record the
donors, seed, periods and validation KGE in a JSON next to the table, as
`parameters_regional_v1.json` does.

**(b) No gauges: transfer from a similar basin.** You can use donors calibrated elsewhere,
including the Guanabara table. Do this only after thinking about the climate,
physiography and forcing bias. The Guanabara X2 is a water **gain** that compensates for
ERA5 under-estimating rain on the Serra do Mar. It may be wrong for your region. Treat the
result as an unvalidated transfer, and say so in your decision log.

**(c) Parameters from the literature or a prior range.** Build a `ParameterTable` by hand.
Its columns are given in section 3. Set `tc_donor_h` to the tc that your X4 values refer to.

**Temperature parameters (optional).** To get water temperature, write a table with one row
per member of the parameter table:

```bash
python tools/ops/build_temperature_parameters.py configs/<case>/parameters_regional_v1.csv \
    configs/<case>/temperature_params_v1.csv --seed 20261203
```

Then set `temperature_parameter_table` in the YAML. The three parameters are:
- riparian shading of solar radiation, 0–0.6;
- reach residence time as a fraction of the Kirpich tc, 0.5–5 (D024 B);
- depth coefficient `c` in `h = c Q^0.4`, 0.15–0.45 m;
- e-folding time of the shallow-subsurface source temperature, 15–45 days (D024 A2, variant V3).

The ranges are project assumptions. Narrow them if you have local knowledge, for example
open urban canals with no shade, or river temperature data.

**Outlet-specific table (optional, D021).** When a gauge is close to an outlet's mouth,
calibrate it (option a) and give that outlet its own table, keeping the regional table
for the rest:

```bash
python tools/ops/build_outlet_parameters.py terrain_pilot_v3_b10 LAT LON \
    configs/<case>/parameters_<outlet>_v1.csv calib_run_a calib_run_b --snap-cells 10
```

and in the YAML `outlet_parameter_tables: {<outlet_id>: <case>/parameters_<outlet>_v1.csv}`.

**Abstractions (optional, D020).** Constant withdrawals go in the YAML:

```yaml
  withdrawals:
    - {outlet_id: rio_x, name: intake_y, rate_m3s: 2.5, source: "where the number comes from"}
```

Check that the calibration gauge is upstream of the intake, otherwise the calibrated model
already contains the abstraction.

Whichever option you choose, list an outlet in `validated_outlets` **only** if it has
independent observed discharge and you have checked the model against it.

### 6.4 Forcing box and ERA5 files

The box `bbox_nwse: [N, W, S, E]` must hold every ERA5/GFS cell that overlaps a catchment.
Take the catchments' extent and round it outward to the 0.25° grid, with one cell of margin.

- The CDS time-series product limits the area of a request (see
  `tools/audit/era5_timeseries_fetch.py`). Guanabara uses 1.5° × 1.25°.
- Use exactly the same box for ERA5 and GFS. The package computes area weights once per
  grid.
- A catchment is set to missing for an hour if **any** cell it uses is missing. Cells are
  never renormalised.

Download ERA5 one year per request, as in section 4.1, with your own box. The eight
variables are always the same.

### 6.5 Case YAML

Copy `configs/guanabara.example.yaml` to `configs/<case>.yaml` and change:
- `case_id` — lowercase;
- `region.outlet_inventory` and `region.projected_crs`;
- the whole `operational:` block (below).

The other sections (`terrain`, `forcing`, `model`, `references`, `paths`, `storage`,
`export`) are checked by `validate-config`. Point `paths` at your own `data/` and `runs/`.

```yaml
operational:
  catchments_raster: <case>/catchments.tif   # small label rasters can be versioned
  catchments_table: <case>/catchments.csv
  parameter_table: <case>/parameters_regional_v1.csv
  temperature_parameter_table: <case>/temperature_params_v1.csv   # optional (D019)
  era5_dirs: [../data/raw/era5_<case>/timeseries_8var]   # all files here are read
  era5_update_dir: ../data/raw/era5_<case>/timeseries_8var
  gfs_dir: ../data/raw/gfs_<case>/nomads_0p25
  state_dir: ../runs/ops_<case>/state                    # one state_dir per case
  output_dir: ../runs/ops_<case>/output
  log_dir: ../runs/ops_<case>/logs
  bbox_nwse: [N, W, S, E]
  spinup_start_utc: 2020-01-01T00:00:00Z   # at least 1-2 years before the first product
  forecast_hours: 120                      # 1..120
  max_cycle_age_hours: 24
  bridge_max_days: 9                       # NOMADS keeps ~10 days
  forecast_provider: ifs                   # or gfs (D022)
  ifs_dir: ../data/raw/ifs_<case>/oper_0p25
  era5_latency_days: 6
  hindcast_days_in_product: 10
  validated_outlets: []
```

**Use separate directories for each case.** Two cases must never share `state_dir`,
`gfs_dir` or `output_dir`.

### 6.6 First run and acceptance checks

```bash
rrt validate-config configs/<case>.yaml
rrt ops-hindcast configs/<case>.yaml
rrt ops-cycle configs/<case>.yaml --no-era5-fetch
```

Before anyone uses the output, check:
1. **Exit code and status.** The exit code is 0 and `status.json` reports `ok`.
2. **Product shape.** `discharge.csv` has K outlets × (hindcast + bridge + forecast) hours.
   The hours are contiguous, and the `forcing_kind` blocks come in the order era5 →
   gfs_bridge → gfs_forecast.
3. **Water balance.** Take the long-term mean of each outlet from
   `rrt ops-export-hindcast` over several years. Compare it with rain − ET0 times the area,
   and with any known mean flows, gauges or coastal-model constants.
4. **Gauges.** Compare the hindcast with a gauge. Label the comparison `calibration` or
   `validation` according to whether the gauge was used.
5. **Forecast step.** Look at the first forecast hours against the end of the bridge. A
   large jump points to GFS/ERA5 bias.
6. **Weights.** Every outlet should have non-zero weights, and `metadata.json` should show
   no unexpected counts of rounding adjustments.

### 6.7 What to record

For each case, record these decisions:
- the outlet list and where it came from;
- the terrain source and resolution;
- how catchments were delineated and conditioned;
- the impervious bounds;
- the donors and calibration periods;
- the forcing box;
- the spin-up start.

Also record any departure from the Guanabara choices. Log changes to the code itself in
`docs/DECISIONS.md` and `docs/HANDOFF.md`.

## 7. Coupling to coastal models

Each coastal-model repository has its own converter.

**Delft3D-4.** The converter is in the deflt3d-operational repository, decision D074 on
branch `feat/rivers-rrt-series`. To use it:
1. Add one line per river to the river spec:
   ```
   river <Delft_boundary_name> boundary <section_name> series <outlet_id> [mean|p50]
   ```
2. Build with `--river-series <product folder>`.

The converter currently reads schema /1 only. Reading `/2` and the river temperature is a
pending step in that repository (D019 step 5).

The converter places each interval mean at its midpoint and interpolates linearly between
midpoints. It refuses to run if the product does not cover the simulation period. It is not
yet wired into that repository's `ops_cycle.sh`.

**ROMS or any other model.** Read the CSV yourself; `rainfall_runoff.export.discharge.read_product`
gives a reference reader. Use `q_mean_m3s` wherever volume must be conserved.

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Exit 4, nothing happens | Another cycle holds `state_dir/.lock`. Wait for it, and never delete the lock while a run is active. |
| Exit 2, "no complete GFS cycle within 24 h" | NOMADS is late or unreachable. Retry later. If no cycle is younger than `max_cycle_age_hours`, the run fails rather than using stale data. |
| Exit 2, "bridge cycle … and its fallback are missing" | Two consecutive past GFS cycles are missing on NOMADS and on disk. The run waits for ERA5 to cover that period. |
| "state made with other parameters or catchments" | The parameter table, catchment table or raster changed after the states were written (their SHA-256 is checked). Point `state_dir` to a new folder and spin up again. |
| Exit 3 (degraded) | A fallback bridge or an older cycle was used. The product is valid, and the affected rows are flagged. |
| "catchment raster and table areas disagree" | The raster and table come from different delineations. Rebuild the table from the raster. |
| "outlets not in the inventory" | `outlet_id` differs between the catchment table and the inventory (check spelling and case). |
| "… hour(s) missing from …" | Forcing has a hole for cells a catchment uses. Re-fetch ERA5 for that period. Missing hours are never filled with zero. |
| "negative precipitation beyond rounding" | The de-accumulation is wrong for this file type. Report it with the file name; do not work around it. |
| ERA5 fetch fails ("NoData") | The day is not on the CDS yet. Raise `era5_latency_days`, or let the bridge cover it. The cycle continues either way. |
| CRS errors (PROJ) | The environment's python was called directly. Use `conda run -n rainfall-runoff` or activate the environment. |

Logs are in `log_dir`. Every run also overwrites `status.json`.

## 9. Known limits

Read these before using the output for decisions.

- **No outlet is validated in Guanabara.** The parameters are a regional ensemble from two
  upland gauges (Macacu). At INEA Reta Nova on the Caceribu that regional ensemble
  overestimated discharge by +270 % to +450 % (D021); the Caceribu now has its own table,
  but the other lowland outlets (Iguaçu, Sarapuí, Meriti, Irajá, Cunha, Guaxindiba …) have
  no gauge and are probably overestimated too.
- **GFS is not bias-corrected**, while the model was calibrated with ERA5.
- **GFS rain is quantised.** APCP is packed in steps of 1/16 mm per hour. Totals are kept.
- **ERA5T revisions are not propagated.** Stored states are not recomputed.
- **Delft3D hindcasts can use bridge discharge.** The bridge covers the last ~6 days before
  each cycle.
- **NOMADS keeps about 10 days.** Outages longer than `bridge_max_days` stop the chain until
  ERA5 catches up.
- **River temperature is unvalidated.** Its parameter ranges are assumptions. It ignores
  tides and backwater at the mouths, effluents, reservoirs and heating of runoff by
  pavements.
- **Single-basin conceptual model per outlet.** There is no channel routing, tide or
  reservoir operation.

## 10. Repository map

```
src/rainfall_runoff/
  cli.py                 rrt commands
  config.py              case YAML schema (pydantic)
  operational.py         hindcast/bridge/forecast cycle, states, lock
  parameters.py          regional ensemble and parameter table
  providers/era5.py      ERA5 reading and CDS fetch
  providers/gfs.py       NOMADS fetch and GRIB reading (eccodes)
  providers/ifs.py       ECMWF open-data IFS fetch (byte ranges), crop, hourly split
  forcing/               de-accumulation, PET, area weights, catchment means
  models/                GR4H (with restart state) and impervious component
  temperature/heat.py    river water temperature (lumped heat budget, D019)
  terrain/flowpath.py    longest flow path, Kirpich tc
  export/discharge.py    rrt-discharge-csv/1 writer and reader
configs/                 case files (guanabara.example.yaml, guanabara/)
tools/audit, tools/pilot, tools/ops   scripts used to build the Guanabara case
tests/                   unit tests, including a synthetic end-to-end case
docs/                    specification, decisions, contracts, operations, handoff, report
```
