# Terrain samples: IBGE RJ25 and ANADEM v1 (Guapimirim/Magé)

Authorised by the user on 2026-11-30 ("sim, pode baixar as duas amostras"), within the D009 budget. Purpose: compare candidate sources for D001. **No source is selected by this record.** Raw files are under `data/raw/` (git-ignored); this document is the versioned record.

## Assets
| asset_id | Provider / product | URL | Retrieved (UTC) | Bytes | sha256 | Licence |
|---|---|---|---|---|---|---|
| ibge_rj25_index | IBGE MDE RJ25 sheet index (shapefile zip) | https://geoftp.ibge.gov.br/modelos_digitais_de_superficie/modelo_digital_de_elevacao_mde/rj25/informacoes_tecnicas/indice_MDE_RJ25_v2.shp.zip | 2026-11-30T22:44Z | 24,094 | 013c2887ed5cddd9c80464ca56410b38c72624eb281bb1cb29a9224304e8408c | FTP banner: "Todos os arquivos aqui disponíveis são públicos" |
| ibge_rj25_sigilo | IBGE list of released and classified ("sigilosas") RJ25 sheets (PDF, not yet read) | …/informacoes_tecnicas/folhas_RJ25_%20disponibilizadas_e_sigilosas.pdf | 2026-11-30T22:44Z | 1,997,359 | a92ca084e2a02023553e602c15cc6f9afef3d4fc6dcebf9e79d207723e8dedb8 | same |
| ibge_rj25_27452ne_v2 | IBGE MDE RJ25 sheet 27452-NE v2 | https://geoftp.ibge.gov.br/modelos_digitais_de_superficie/modelo_digital_de_elevacao_mde/rj25/tif/mde_27452ne_v2.zip (Last-Modified 2016-06-02) | 2026-11-30T22:45:53Z | 547,912 | 6bca38531d6b3e30ce011b30ec37b115b4be5217b3361b6c473e31695d07a15e | same |
| anadem_v1_23K_subset_guapimirim | ANADEM v1, tile 23K: 9 internal 512×512 tiles (rows 44–46, cols 34–36) plus the first 64 KiB header, fetched by HTTP range and stored verbatim | https://metadados.snirh.gov.br/files/anadem_v1_tiles/anadem_v1_23K.tif (full file 2,045,901,471 B; Last-Modified 2025-08-20) | 2026-11-30T22:47:43Z | 5,784,760 (tiles) + 65,536 (header) | per-tile hashes in `data/raw/anadem_v1/23K_subset_guapimirim/fetch_manifest.json`; header sha256 recorded there | **Data licence not stated.** The GitHub repo is MIT, but that covers the software. Confirm with authors before any redistribution. |

The full ANADEM tile is a 6°×8° grid zone (2.05 GB), not a small sample. A byte-range subset of the same area was taken instead, with no resampling. A whole-file checksum is therefore not available; the subset is reproducible with `tools/audit/fetch_tiff_tiles_by_range.py <url> <outdir> -43.20 -42.92 -22.70 -22.43`. The script is an audit helper, not toolkit code.

## Observed metadata (from file headers)
| | RJ25 27452-NE | ANADEM v1 23K |
|---|---|---|
| Grid | 703 × 735, 20 × 20 m | 22273 × 30264 (full tile); 512² tiles, deflate |
| CRS in file | EPSG:32723 (WGS 84 / UTM 23S). The IBGE metadata PDF says SIRGAS 2000; the difference is practically negligible but must be recorded. | geographic WGS 84, pixel 0.000269494585° (= 30 m at the equator) |
| Spacing at the site | 20 m × 20 m | ~29.8 m N–S × ~27.7 m E–W, both ≤30 m (D011) |
| Data type | Int16, **1 m vertical quantisation** | Float32 (truncated to 2 decimals per changelog) |
| Nodata | none declared; none found in sheet | −9999; none in subset |
| Vertical datum | not in file (not stated in metadata) | not in file or docs (source GLO-30 uses EGM2008, UNVERIFIED for ANADEM) |
| Elevation range | 1 – 1951 m, mean 415.8 | 0.0 – 2244.8 m, mean 520.7 (larger subset area) |

Note on "native": ANADEM's own grid is ≤30 m, but it is derived from Copernicus GLO-30 (1″, ~30.9 m N–S here). The information content is that of the 1″ source. The user's ruling on the 1″ question (D011 open point) applies.

## Diagnostic comparison (not a product)
RJ25 cell centres (every 5th cell) were sampled against the ANADEM cell containing them; 20,727 pairs. Difference RJ25 − ANADEM:
| ANADEM elevation band | n | mean (m) | std (m) |
|---|---|---|---|
| all | 20,727 | +12.36 (median +12.26) | 44.00 (p05 −3.35, p95 +35.56) |
| <10 m (flats, mangrove, Baixada) | 1,528 | +2.81 | 2.91 |
| 10–100 m | 6,609 | +6.40 | 6.91 |
| 100–500 m | 6,173 | +17.65 | 15.71 |
| ≥500 m | 6,417 | +15.69 | 76.61 |

Interpretation (lead, to be confirmed in Phase 2):
- RJ25 sits consistently above ANADEM, by more on the forested slopes. This is consistent with RJ25 being a surface model (canopy) and ANADEM a terrain model. Vertical datum differences may also contribute (UNVERIFIED).
- RJ25's minimum is 1 m and its values are integer metres. In the flat lowlands near the bay, this quantisation produces artificial flats, which matters for drainage in Guapimirim/Magé and the Baixada.
- The 77 m spread above 500 m is too large to be canopy alone. Likely causes are slope-induced sampling mismatch between 20 m and ~30 m grids, possible horizontal offsets, or artefacts. It is not yet diagnosed.
- Neither sample shows nodata in this area.

## Next steps (proposals)
- Read the "sigilosas" PDF to check whether any RJ25 sheets in the Guanabara basin are classified (gaps in coverage).
- Compare the drainage network derived from each DEM against IBGE BC25 hydrography in Phase 2, after D001 and the conditioning method are approved.
- Ask the ANADEM authors to confirm the data licence.

## RJ25 classified ("sigilosas") sheets (checked 2026-11-30)
Sources: `ibge_rj25_sigilo` is a single scanned map image (2010-09-29, no text), read visually from renders. Cross-checked against the sheet index (`_sigilosa` suffix in `Image`) and the current FTP listing (HTTP HEAD).
- The map marks 19 sheets as classified, concentrated in Rio de Janeiro city, the Baixada, Niterói/São Gonçalo, Sepetiba/Guaratiba and the Araruama/Cabo Frio coast. The document does not state why they are classified.
- 17 of them are flagged `_sigilosa` in the index **and are currently downloadable from the FTP** under normal names (e.g. `mde_27454ne_v1.zip`, 301,986 B, HTTP 200). They appear to have been released; the date and terms of release were not found.
- **Two sheets are marked classified on the map, are absent from both the index and the FTP, and return 404:** 2744-4-SE (lon ≈ −43.51…−43.37, lat ≈ −23.00…−22.87; Jacarepaguá / west Tijuca massif) and 2745-3-SO (lon ≈ −43.38…−43.25, lat ≈ −23.00…−22.87; Tijuca massif / Zona Sul). Bounds are inferred from neighbouring sheets in the 7′30″ grid. The northern slopes of the Tijuca massif drain to Guanabara (e.g. Maracanã, Joana), so **RJ25 has a coverage gap within the Guanabara basin**. Its extent within the basin still needs to be measured once a basin polygon exists.
- Formerly classified sheets that intersect the Guanabara basin (lead's reading of approximate bounds, to be confirmed with the basin polygon): 2744-4-NE, 2745-3-NO, 2745-3-NE, 2745-4-NO, 2745-4-NE, 2745-2-SO. The others (2743-3-SO, 2744-3-NE/SE, 2744-4-SO, 2773-1-NO/NE, 2773-2-NO, 2747-1-SO, 2747-2-SO/SE, 2747-4-NO/NE) lie in Sepetiba/Guaratiba or east of the bay, outside the basin.
- Also: sheet 2719-2-SE is in the index but not on the FTP (north of the state; outside Guanabara).
