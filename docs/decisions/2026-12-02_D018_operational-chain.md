# D018 — Operational chain: GFS access, ERA5 latency bridge, standard export, regional parameters

Date: 2026-12-02. Status: **approved** (user answers in the Claude Code session, 2026-12-02,
to four questions; quotes below). Implements Roadmap Gate 6 items 1–4 as asked: "implemente de
1 a 4 na sequencia. Quero que esse pacote exporte num formato padrão, csv ou algo assim e o
conversor para os modelos tem que viver no repositório proprio (eg o delft3d-operational)".

## 1. GFS forecast forcing — source and access (answer: "NOMADS (Recommended)")
- Source: NOAA/NCEP GFS 0.25° (`pgrb2.0p25`), through the NOMADS grib filter
  (`https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl`), subset to the ERA5 box
  (N −22.0, W −44.0, S −23.25, E −42.5) and to the variables APCP, DSWRF, DLWRF (surface),
  TMP, DPT (2 m), UGRD, VGRD (10 m), PRES (surface). Hourly leads f000–f120.
- Licence: US Government work, public domain (NOAA data policy). No credentials.
- Size: a few kB per lead; ~121 requests and a few MB per cycle. NOMADS keeps about 10 days;
  older data (not planned now) would come from the AWS Open Data bucket under a new plan.
- Access rules: anonymous HTTPS, requests paced (≥ 0.5 s apart), bounded retries, atomic
  writes, provenance manifest; a lead that is not yet published is reported, never filled.
- Processing: accumulated/averaged fields are differenced inside a cycle only, using each GRIB
  message's own window (`stepRange`); never across cycles. DSWRF/DLWRF averages × window
  length give energy totals before differencing. Instantaneous fields are averaged over the
  two ends of each hour, as for ERA5. Missing is NaN, never zero.

## 2. ERA5 latency bridge (answer: "Cadeia GFS 0–6 h (Recommended)")
- ERA5 (and ERA5T) arrives ~5 days late. The gap between the end of ERA5 and the forecast
  cycle is covered with leads f001–f006 of each past GFS cycle, labelled `gfs_bridge`.
- Fallback for a missing bridge cycle: leads f007–f012 of the previous cycle (flagged).
  A gap that cannot be covered stops the run with an error status (no zero rain, no reuse).
- State discipline: only ERA5-driven states are stored as hindcast states. Bridge and
  forecast states are never reused as hindcast initial conditions; when ERA5 arrives, the
  bridge period is recomputed from the last ERA5 state.
- Forecast and analysis are never merged into one series without the `forcing_kind` label.

## 3. Standard export; converters live in the model repositories (answer: "Sim, branch nova")
- This package writes a **standard discharge product**: long-format CSV (one row per outlet
  and interval) plus a JSON sidecar with metadata and an outlets table; CF NetCDF optional.
- Converters to Delft3D-4 (and later ROMS) live in the model repositories. The Delft3D-4
  converter is a new river method `series <csv>` in deflt3d-operational `d3dops/rivers.py`,
  on a new branch there, not pushed. This supersedes the in-package adapter idea in D005.

## 4. Parameters for the 14 outlets (answer: "Ensemble regional (Recommended)")
- Pool the behavioural sets of the four ERA5 calibrations (CEDAE and Japuíba, both
  split-sample directions; D003 "ERA5 only"), a fixed-seed subsample of each.
- X1, X2, X3 transferred as calibrated (X2 is the calibrated exchange; with ERA5 it is a
  water gain compensating the rain deficit; this is an assumption for ungauged outlets).
- X4 scaled by the ratio of Kirpich times of concentration: X4 = X4_donor × tc_target /
  tc_donor, kept within the calibration bounds [0.6, 48] h.
- Impervious fraction per member drawn between GHSL and WorldCover bounds (D015).
- Output: p10/p50/p90 over members. Every outlet is labelled **unvalidated** (no outlet of
  the 14 has independent observed discharge); the two gauges are inside two outlets only.

## Alternatives not chosen
AWS Open Data for operations (global fields, ~0.5–0.8 GB per cycle); starting the forecast
from an older cycle (loses ~5 days of lead); X2 ≤ 0 for ungauged outlets; similarity donors.

## Rollback
Remove the GFS provider, operational modules, export module and parameter table; the pilot
tools are unchanged. The deflt3d-operational branch can be deleted unmerged.

## Implementation and review (2026-12-02)
- Code: `providers/gfs.py`, `providers/era5.py`, `forcing/meteo.py`, `parameters.py`,
  `export/discharge.py`, `operational.py`, GR4H/impervious restart states, CLI `rrt ops-cycle`,
  `ops-hindcast`, `ops-export-hindcast`; `docs/OPERATIONS.md`; tests 118 passed.
- Parameter table `configs/guanabara/parameters_regional_v1.csv` (200 members; donor tc: CEDAE
  6.10 h, Japuíba 2.99 h); catchment table `configs/guanabara/catchments_v3_b10.csv`.
- Independent review (read-only agent): blocking B1 — GFS SW/LW bucket averages give negative
  hourly energies at dusk (−360 to −650 J m-2) beyond the 10 J tolerance; every real cycle
  failed (confirmed: first real cycle `failed`, "ssrd: negative … increments"). Fixed:
  tolerance = largest GRIB packing quantum of the cycle + 2000 J m-2 for radiation (<= 0.6 W m-2
  over the hour; real 18Z cycles showed −504 J m-2 with a 432 J m-2 quantum); values within it
  become 0, flagged and counted. Important: I1 partial ERA5 day never re-requested (fixed),
  I2 no lock / non-atomic state metadata (fixed: `state_dir/.lock`, exit 4; metadata written
  first), I3 all 121 leads requested for unpublished cycles (fixed: stop at the first missing
  lead; pacing 1 s, within the approved ≥ 0.5 s), I4 cycle age limit inconsistent (fixed: cycles
  no older than `max_cycle_age_hours`). Minor fixed: M1, M2 (all 8 ERA5 variables), M4
  (`old_cycle` row flag), M5, M6 (docs), M7, M10 (d3dops). Open: M3 (ERA5T revisions not
  recomputed), M8 (spin-up shorter than the product window), M9 (no GFS file retention;
  ~0.1 MB per cycle), M11 (Delft hindcasts use bridge discharge; noted in d3dops D074).
- First real cycle (2026-12-02, GFS 2026120212, ERA5 to 2026-11-26T23, spin-up from 2020):
  status ok; product 14 outlets × 493 h (240 era5, 133 gfs_bridge from 24 bridge segments,
  120 gfs_forecast). Hindcast 2021–2026 mean bay inflow 124 m3/s (Delft constants 151 m3/s);
  Guapi-Macacu 52 m3/s (CEDAE gauge observed 41–45 m3/s on 1,075 of its 1,266 km2).
  Not a validation: no outlet has independent observed discharge.
- 2026-12-03: catchment label raster versioned at `configs/guanabara/catchments_v3_b10.tif`
  (user: "versionar o raster"); same bytes as before, operational states unaffected.
