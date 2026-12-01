# D013 — Hydrography reference: IBGE BC25_RJ (1:25,000)
- Date: 2026-12-01
- Status: **source approved**; download plan **proposed** (not executed)
- User: "hidrografia pode usar o ibge" (answering whether BC25 size, licence and access may be surveyed).

## Use
Comparison/QC of the derived drainage network and, under D012, possible burning of canalised reaches in flat lowlands. Configured per case; nothing regional is hardcoded.

## Survey (2026-12-01; HEAD requests and the zip central directory only, ~71 KB read)
Base: https://geoftp.ibge.gov.br/cartas_e_mapas/bases_cartograficas_continuas/bc25/rj/
| Version | File | Size |
|---|---|---|
| versao2018_edgv_3.0 (published 2023-06-21) | shapefile/bc25_rj_2018_edgv3.0_2023-06-12.shape.zip | 2,049,295,060 B |
| versao2018_edgv_3.0 | geopackage/bc25_rj_2018_edgv3.0_2023-06-12.gpkg.zip | 2,132,071,979 B |
| versao2018 (EDGV 2.1.3) | shapefiles/bc25_rj_2018-05-21_shp.zip | 1,086,022,305 B |
| versao2016 | (older) | — |

- Server supports HTTP byte ranges (`Accept-Ranges: bytes`), so single zip members can be fetched without the whole archive.
- Technical note NT 01/2023 (238,665 B, sha256 37de97ab…53b4): source is aerial photo interpretation at ~1:30,000, field surveys and partner data; 2018 update mainly of the transport category from RapidEye/Sentinel-2 and orthomosaics; CRS SIRGAS 2000 geographic; joint IBGE / SEA-RJ product.
- Hydrography layers in the EDGV 3.0 shapefile zip (statewide; compressed / uncompressed):
  - hid_trecho_drenagem_l 96.3 / 290.5 MB (drainage lines)
  - hid_massa_dagua_a 17.6 / 33.5 MB (water bodies)
  - hid_terreno_sujeito_inundacao_a 5.0 / 7.4 MB
  - hid_ilha_a 4.2 / 7.9 MB
  - hid_canal_l 2.0 / 16.7 MB (hid_canal_vala_l has identical sizes, likely a duplicate)
  - hid_barragem_l 1.4 / 13.8 MB; hid_foz_maritima_l < 0.01 MB; others small
  - all hid_* layers: 129 MB compressed, 388 MB uncompressed
- Licence: **not stated** in the technical note; IBGE's general terms of use not yet checked. The hydrography was mapped mostly from older aerial photography, so canal positions may predate recent works.

## Proposed download plan (needs approval)
Fetch by byte range only these members of the EDGV 3.0 shapefile zip: hid_trecho_drenagem_l, hid_massa_dagua_a, hid_canal_l, hid_foz_maritima_l (all sidecar files), ~116 MB compressed, ~341 MB on disk statewide; verify CRC32 of each member, record sha256 and the source URL in the raw manifest, then clip to the basin bbox in processed data. Within the D009 raw budget (15 GB; current use 59 MB). Alternative: whole shapefile zip (2.05 GB).

## Addendum 2026-12-01: download executed
User: "Pode seguir" (answering "Autoriza baixar as 4 camadas (~116 MB) como descrito acima?").
Fetched by byte range with tools/audit/fetch_zip_members_by_range.py: hid_trecho_drenagem_l, hid_massa_dagua_a, hid_canal_l, hid_foz_maritima_l (20 files, 115.9 MB compressed, 340.8 MB on disk), CRC32 verified per member, sha256 in data/raw/ibge_bc25/rj_2018_edgv3.0/fetch_manifest.json. CRS EPSG:4674. Licence still to be checked.
