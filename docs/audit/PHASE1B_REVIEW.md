# Phase 1b skeleton: independent review and resolution

Date: 2026-11-30. The independent-reviewer agent ran a read-only review with probe scripts. The lead fixed the findings and re-ran `ruff`, `mypy --strict` and `pytest` (70 passed).

## Fixed
| Severity | Finding | Fix | Test |
|---|---|---|---|
| major | Masked arrays (netCDF `_FillValue`) became rainfall | masked → NaN, flag MISSING | `test_masked_values_are_missing` |
| major | NaT times passed validation; int64 diff overflow | reject NaT; compare `end[1:] <= end[:-1]` | `test_bad_times_rejected` |
| major | `WaterBalance.check` could hide water creation (NaN tolerance, negative Q/P/S, tolerance scaled by storage, no cumulative check) | finite tolerances ≥ 0; all terms ≥ 0; tolerance scales with throughput; `aggregate_balances` with storage-continuity check | `test_water_balance.py` |
| minor | ±inf totals gave inf/NaN with flag OK | non-finite → MISSING | `test_non_finite_totals_are_missing` |
| minor | `negative_tolerance=inf` allowed silent clipping | must be finite ≥ 0 | `test_bad_tolerance_rejected` |
| minor | Sub-second precision silently truncated; tz-aware times converted via deprecated path | both rejected | `test_bad_times_rejected`, `test_timezone_aware_times_rejected_naive_accepted` |
| minor | 0-d totals raised IndexError | ValueError | `test_scalar_totals_rejected` |
| minor | Interval convention `(start,end]` vs DATA_CONTRACTS `[start,end)` | module now documents `[start,end)` | — |
| minor | Missing unit spellings | added `mm h**-1`, `kg/m2`, `kg/m2/s` | — |
| minor | Unknown CRS crashed the CLI (CRSError) | re-raised as ValueError | config tests |
| minor | Epoch-number times, `inf` budgets/limits accepted | rejected | config tests |
| minor | `~` not expanded | expanded and normalised | `test_home_paths_are_expanded` |
| minor | `rrt storage` traceback without a budget | clean error, exit 1 | CLI test |
| minor | Atomic write: no directory fsync, mode 0600, fd leak | fixed | umask test |
| minor | Manifest not fsynced; one bad line broke reading | fsync per append; truncated last line skipped with warning, corrupt middle line raises | manifest test |
| minor | AssetRecord gaps | `version` field; non-empty ids/licence; size ≥ 0; credential screening of `source`; UTC stamp format; relative `local_path` | parametrised test |
| minor | Storage: runs not counted; overlap double-counting; no warning | runs counted in the total; overlapping areas rejected; `warn_fraction` (default 0.9) gives WARNING | storage tests |
| minor | Package not importable from a lock-rebuilt env; inconsistent Python targets | pytest `pythonpath=["src"]`; install command documented; Python ≥3.12 everywhere | — |
| nit | Genericity test only matched names | also agency names, SIRGAS/EPSG 3198x, regional lat/lon literals; scans all files | `test_core_package_is_case_independent` |

## Not changed (with reason)
- **`max_native_pixel_size_m` above 30 m is accepted by the schema.** The 30 m limit (D011) is a Guanabara case decision held in that case's config. The generic core must not encode it.
- **Missing total mid-window makes two intervals NaN.** This is conservative and documented. A merged-interval recovery may come later.
- **Storage uses apparent size (`st_size`), not allocated blocks.** This is acceptable for a budget check; sparse files are not expected.
- **`base_dir` can be passed to `CaseConfig.model_validate`.** This is internal API; `load_config` always sets it.
- **`warn_fraction` default 0.9.** This implements D009's "warning before exceeding". The 0.9 value is an operational default, not a scientific threshold, and can be changed per case.
- **Reviewer mention of GFS 12 h buckets beyond f240.** Not verified and not tested. To be checked on a real GFS index when D003 is decided.
