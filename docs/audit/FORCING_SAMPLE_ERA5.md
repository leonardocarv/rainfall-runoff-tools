# ERA5 total-precipitation sample: accumulation check

Authorised by the user on 2026-11-30 ("Yes to both"), under D003 (ERA5 hindcast, provisional) and the D009 budget.

## Asset
| asset_id | Request | Retrieved (UTC) | Bytes | sha256 | Licence |
|---|---|---|---|---|---|
| era5_tp_202401_m22.0_m44.0_m23.25_m42.5 | `reanalysis-era5-single-levels`, `total_precipitation`, Jan 2024, all days and hours, area N −22.0 / W −44.0 / S −23.25 / E −42.5, GRIB, unarchived | 2026-12-01T02:17:49Z | 142,848 | 24569abe8c2851739fcba80957f83b5a1ba6e1ebdef1bb0a1fdb1ff4cc2927d2 | CC-BY-4.0 (Copernicus) |

The raw file and its manifest are in `data/raw/era5/` (git-ignored). Fetched with `tools/audit/era5_tp_sample.py`; cdsapi 0.7.7 read the credentials itself. Inspected with `tools/audit/inspect_grib_accumulation.py`.

## What the GRIB actually contains (read from the messages)
- 744 messages, `shortName = tp`, `units = m`, `stepType = accum`, `stepUnits = h`.
- Grid: 7 × 6 points (42 cells), 0.25°, first point (−22.0, −44.0). No missing values.
- **Encoding**: base times 06 and 18 UTC (372 each), with `startStep → endStep` = 0→1, 1→2, …, 11→12. Each message is the accumulation over **one hour ending at the validity time**. It is not a running total. The window end equals the GRIB validity time for every message.
- Consequence: the record labelled 2024-01-01 00:00 is the rain of **2023-12-31 23:00–24:00**. A request for "January, hours 00–23" therefore covers 2023-12-31 23:00 → 2024-01-31 23:00. To cover a calendar month `[1st 00:00, next 1st 00:00)`, the next month's 00 UTC record must be requested too. Pipelines must use the window bounds, not the label.

## De-accumulation result (`rainfall_runoff.forcing.accumulation.deaccumulate`)
- 744 intervals, all 1 h, contiguous, all flags 0 (no missing, negative or overlap).
- Raw minimum 0.0 mm; no negative values; 9,862 of 31,248 values exactly zero.
- Monthly total per cell: min 133.2, mean 260.5, max 424.8 mm. Maximum hourly value 15.55 mm (interval ending 2024-01-29 03:00).
- Highest daily domain means (UTC days): 23 Jan 26.8 mm, 21 Jan 25.7 mm, 13 Jan 20.9 mm. Highest daily cell total: 67.3 mm (29 Jan).

## Notes for D003 / Phase 3
- Spatial scale: 42 cells of ~700 km² cover the whole box. Convective peaks are smoothed, so daily maxima at single gauges are expected to be much higher than any ERA5 cell. This is a hypothesis to test against gauges (e.g. Alerta Rio), not a measured bias.
- The encoding verified here matches the PER_RECORD convention. A regression test reproduces it (`test_era5_grib_encoding_06_18_bases_one_hour_steps`).
- Netcdf downloads from the new CDS use `valid_time` labels. The same "hour ending at valid_time" rule must be applied there, and checked on a NetCDF sample before use.
