# Phase 0 — Repository and environment audit

Audit date: 2026-11-30 (UTC). Read-only inspection; no packages installed, no data downloaded.

## Repository
- Git root: repository root; branch `main`; one commit `2cc8326 first commit` (README only).
- Remote: `origin` (GitHub, SSH). Nothing pushed by this session.
- Uncommitted at audit start: modified `README.md` (bootstrap text); untracked `.claude/`, `.gitignore`, `CLAUDE.md`, `START_PROMPT.md`, `configs/`, `docs/`, `references/`.
- No source code, tests, `pyproject.toml` or lock file exist. Nothing to reuse; the package must be created from scratch after gate approval.
- `docs/rainfall-runoff-toolkit-claude.zip` (bootstrap archive, 35 files) duplicates the unpacked starter. Proposal: remove from git tracking or keep out of commits (pending user decision; not deleted).
- `references/library/` holds 6 PDFs (~9.8 MB); `.gitignore` already excludes them from git (copyright).
- `configs/guanabara.example.yaml` is a skeleton with all scientific choices `null` (consistent with "no approvals").
- Git author configured as "Leonardo Carvalho" (repository-level `user.name`); attribution to be confirmed with the user before the first commit, per CLAUDE.md.

## Host
| Item | Value |
|---|---|
| OS | Ubuntu 20.04.4 LTS on WSL2 (kernel 6.6.87.2) |
| CPU | 64 logical cores |
| RAM | 62 GiB |
| Free disk (/) | ~119 GiB of 1007 GiB (88 % used) — storage budget is a real constraint |
| Python | base miniconda 3.9.18 (do not modify base env) |
| Env managers | conda, `uv` (~/.local/bin) ; no mamba/micromamba |
| CLI tools present | git, cdo 2.0.3, ncdump, mpiexec (MPICH 4.3.1) |
| CLI tools absent | GDAL CLI, WhiteboxTools, SAGA, GRASS, TauDEM, eccodes/grib tools, wgrib2, NCO, docker, R, QGIS, pdftotext |
| Python pkgs present (base) | numpy, scipy, pandas, xarray, geopandas, pyproj, shapely, netCDF4, PyYAML, PyMuPDF, pypdf |
| Forcing pkgs present (base, pre-existing, not installed by this session) | cdsapi 0.7.3 (2024-10), ecmwf-opendata 0.3.31 and eccodes 2.47 Python bindings (2026-07) |
| Broken in base | geopandas fails to import (incompatible with installed shapely 1.8.5): `AttributeError: module 'shapely' has no attribute 'strtree'` (found 2026-11-30). pyshp, pyogrio and pyproj import. |
| Python pkgs absent (base) | rasterio, cfgrib, pysheds, whitebox, richdem, pydantic, pytest, tifffile, imagecodecs, fiona, GDAL Python bindings |
| Credentials | a CDS API credential file exists in the user home (not opened). No ECMWF MARS credential file found. |

## Implications / proposals (pending approval)
- Python 3.9 is near end of life and lacks the geospatial stack; propose a dedicated project environment (Python ≥3.11) defined in `pyproject.toml` + lock file. Candidate routes: conda-forge environment file (simplest for GDAL/eccodes binaries) or `uv` with wheels (rasterio/pyogrio wheels bundle GDAL). Decision D006 (proposed).
- Terrain engine not installed; candidates (WhiteboxTools, pysheds, richdem, TauDEM, GRASS) to be compared in Phase 2 proposal.
- With ~119 GiB free, raw-data budget per case should be explicitly approved (proposal in HANDOFF).

## Project environment created (D006, 2026-11-30)
- `rainfall-runoff` conda env, conda-forge only (`--override-channels --strict-channel-priority`; global channel config, which includes Tsinghua mirrors and `defaults`, left unchanged). Classic solver (no libmamba in conda 23.7.4). Size on disk 1.3 GB.
- Versions: Python 3.12.16, numpy 2.5.5, scipy 1.18.1, pandas 3.1.2, xarray 2026.9.0, netCDF4 1.7.5, rasterio 1.5.2 (GDAL 3.13.3), geopandas 1.2.0, pyogrio 0.13.0, shapely 2.2.0, pyproj 3.8.0, cfgrib 0.9.15.1 (eccodes 2.50.0), pydantic 2.14.4, PyYAML 6.0.3, pytest 9.2.0, ruff 0.17.6, mypy 2.4.1.
- Spec: `environment.yml`; exact lock: `conda-linux-64.lock` (explicit URLs + md5).
- Pitfall verified: the user shell exports `PROJ_DATA` pointing to base's old proj.db. Calling the env's python without activation fails EPSG lookups ("DATABASE.LAYOUT.VERSION.MINOR = 2 whereas a number >= 7 is expected"). With `conda run -n rainfall-runoff` / activation, EPSG:31983 resolves correctly. Tests and CLI must run through activation.
- Not included yet: terrain engine (D001/Phase 2), provider clients cdsapi/ecmwf-opendata/herbie (D003).
