# Delft3D-4 Guanabara model: inherited choices and river contract

Read-only inspection, 2026-11-30, of the user's repository `deflt3d-operational` (docs/DECISIONS.md, docs/DELFT3D_CONVENTIONS.md, docs/GUANABARA_OPS_HANDOFF.md, python/d3dops/rivers.py) and of the operational data package `guanabara_ops_package_20261130`. That repository was not changed.

## Choices inherited ("iguais ao do modelo delft, por enquanto")
| Here | Delft decision | Value |
|---|---|---|
| D003 hindcast forcing | D053 | ERA5 single levels, hourly, 0.25°, cdsapi; WRF later |
| D003 forecast forcing | D062-4, D073 | GFS 0.25° |
| D003 bias correction | D053-2a | none (as delivered) |
| D007 CRS | D018 | EPSG:32723 (WGS 84 / UTM 23S) |
| D005 Delft3D export | rivers.py, D058 | 14 type-T boundaries in `guanabara_rivers.spec`; inflow magnitude ≥ 0 m³/s; sign applied by d3dops from boundary side; times UTC (Tzone 0) |
| D002, D004, D008, PET, ROMS | — | no counterpart; still pending |

## River boundaries of the Delft model (outlet candidates)
Source files (sha256):
- `case/guanabara_ops/Baia_Guanabara_c2_rivers.bnd`: 2b325133ba6ede252ab52d94c32cc5a0dbc012aa28b7aa9c042d0546600ecf15
- `case/guanabara_ops/Baia_Guanabara_c2.grd` (spherical, 296 × 336 corners): cd45cdcc5b81fe0ef74fdd8437f91cddcc472797562cd217abffc19a0e593891
- `configs/guanabara_rivers.spec`: 35f2ee7423b04f09b821ee1552c25aaf7c4ea89e05815a4234adfba0570c1544

Positions are the water-level point of each one-cell T boundary, computed as the mean of the 4 surrounding grid corners with `tools/audit/delft3d_bnd_to_lonlat.py`. They are stored in `configs/guanabara/outlets_delft3d.csv` with `qc_status = unverified_model_cell`. They are model cells of a coarsened grid, not surveyed river mouths, and must be snapped and checked against terrain and hydrography in Phase 2.

The constant inflows in the spec total 150.82 m³/s. They come from the project tables because no ANA series exists for the period (D058). They serve as a benchmark (M0), not as observations.

## Gaps and cautions
- **Missing tributaries.** The Delft model has no boundary for several tributaries that drain to the bay, e.g. Canal do Mangue (Maracanã, Joana, Trapicheiros), the São Gonçalo/Niterói streams other than the Guaxindiba (e.g. Imboaçu, Mutondo, Bomba), the Ilha do Governador and Paquetá drainage, and the diffuse urban outfalls. Their omission is not quantified yet. The toolkit can produce these flows, but adding boundaries is a Delft-side decision.
- **Shared mouths.** Rio_Iguacu and Rio_Sarapui sit on adjacent cells (~200 m apart), as do Rio_Rocandor and Canal_de_Mage. Basin delineation must keep them separate (nested/incremental areas) to avoid double counting.
- **Consumer change needed.** d3dops `rivers.py` accepts `gauges`, `specific` or `constant` per river. Feeding toolkit discharge needs a new method (e.g. `series <file>`) in deflt3d-operational. That is a change in another repository and needs separate approval.
- **Discharge observations.** The Delft project found that ANA public telemetry and `HidroSerieHistorica` returned no discharge for the bay rivers in 2020–2023 (D058). Historical HidroWeb series need credentials, which are not available now.
