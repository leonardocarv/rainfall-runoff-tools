# Phase 0 — Terrain source audit (Guanabara pilot)

Audit date: 2026-11-30. Read-only: documentation/metadata pages only, no rasters downloaded. Produced by the terrain-specialist agent; consolidated by lead. Verified facts carry a URL; everything else is marked UNVERIFIED.

## Headline
No free source verified so far covers the whole Guanabara contributing area at native spacing ≤15 m. Every open product checked fails the gate. Whole-basin candidates that pass on spacing are restricted (TanDEM-X 12 m DSM, science proposal) or commercial (WorldDEM Neo 5 m DTM). Bare-earth LiDAR is verified only for Rio de Janeiro municipality (and reported for Niterói), with public availability not confirmed.

## Basin area
- ~4,080 km² watershed, bay ~384 km² — secondary source (UMCES report), not official: https://www.umces.edu/sites/default/files/Qualidade%20das%20A%CC%81guas%20na%20Bai%CC%81a%20e%20Bacia_Water%20Quality%20in%20the%20Bay%20and%20Watershed.pdf
- INEA hydrographic region RH V also includes Maricá and Jacarepaguá lagoon systems; do not use its area. https://www.inea.rj.gov.br/wp-content/uploads/2019/02/relatorio_de_consistencia_RHV.pdf
- Official INEA/CBH-BG figure: outstanding.

## Candidates
Size estimates assume a ~100 × 90 km box (9,000 km²), float32 uncompressed; they are estimates, not provider figures.

| Product | Native res | DTM/DSM | Coverage | Licence | Access | Est. size | Gate | Evidence |
|---|---|---|---|---|---|---|---|---|
| IBGE MDE RJ25 | 20 m | Surface model | Whole RJ state | IBGE public (terms not checked) | Open FTP, 314 zips | ~25 MB zipped | FAIL | https://geoftp.ibge.gov.br/modelos_digitais_de_superficie/modelo_digital_de_elevacao_mde/rj25/informacoes_tecnicas/Metadados_MDE_RJ25.pdf |
| Rio municipality LiDAR 2019 (IPP; 2024 reflight) | 8 pts/m²; raster spacing UNVERIFIED | DTM + DSM | Rio city only (part drains to bay) | UNVERIFIED | Not on Data.Rio; request to IPP | ~4.8 GB at 1 m DTM | Pass where covered; partial; access uncertain | https://ipp.prefeitura.rio/wp-content/uploads/sites/64/2023/02/2021-12-Ata-Dezembro.pdf ; https://ojs.sites.ufsc.br/index.php/fig/article/download/8826/7378/33312 |
| Niterói LiDAR | 5 pts/m²; 0.5 m DTM in a study | DTM + DSM | Niterói only | UNVERIFIED | SIGeo, UNVERIFIED | small | Uncertain, partial | https://www.e-publicacoes.uerj.br/tamoios/article/view/48507 |
| TanDEM-X DEM 0.4" | 12 m | DSM (X-band, canopy bias) | Global | DLR science licence | Science proposal | ~250 MB | Spacing passes; not bare earth; access pending | https://elib.dlr.de/192963/1/TDX_hajnsek_igarss_2022.pdf ; https://geoservice.dlr.de/resources/licenses/tsx/TSX-TDX-user-license-v2.2.pdf |
| WorldDEM Neo DTM (Airbus) | 5 m | DTM (edited from DSM) | Global | Commercial EULA (not read) | UP42, 964 credits/km², 250 km² AOI cap; 2017–2021; EGM2008; 1.4 m LE90 | ~1.4 GB | Spacing passes; paid; effective detail UNVERIFIED | https://docs.up42.com/data/worlddem-neo |
| ALOS PALSAR RTC "12.5 m" | SRTM 30 m resampled (Brazil) | DSM | Global | Free | ASF | — | FAIL (resampled, not native) | https://www.earthdata.nasa.gov/data/projects/alos-palsar-rtc-project |
| ANADEM v1 | 30 m | DTM | South America | Open | GEE / tiles | ~40 MB | FAIL (reference only) | https://www.ufrgs.br/hge/anadem-modelo-digital-de-terreno-mdt/ |
| Copernicus GLO-30/90, FABDEM, AW3D30 | 30/90 m | DSM (FABDEM DTM) | Global | various | open | ~40 MB | FAIL | not re-fetched |

Verified RJ25 details: grid 20 × 20 m; automatic image matching of ~1:30,000 aerial photos (2005–06); accuracy ±5 m; SIRGAS2000/UTM 23S and 24S; vertical datum not stated; IBGE itself recommends LiDAR/InSAR for accurate drainage/divides.

UNVERIFIED: IPP/Niterói raster spacing and licence; WorldDEM Neo EULA, effective detail and price; any INEA/CEPERJ/state/IBGE LiDAR (none found ≠ none exists); LiDAR for Duque de Caxias, São Gonçalo, Petrópolis, Magé, Guapimirim, Itaboraí, Cachoeiras de Macacu; Copernicus/FABDEM/AW3D30 licence re-check; Maxar Precision3D, AW3D 2.5/5 m.

## Reference hydrography (for Phase 2 comparison)
- IBGE BC25_RJ 1:25,000 (2018): https://metadadosgeo.ibge.gov.br/geonetwork_ibge/srv/api/records/f1a9e5f5-5f30-4d38-9915-1d12e5f03e0f
- ANA BHO 2017 multiscale: https://metadados.snirh.gov.br/geonetwork/srv/api/records/4fd91f0d-f34f-4fca-a961-c2dcb3e0446e (RJ record returned 403; scale UNVERIFIED)

## Drainage issues to handle
DSM canopy/building bias (Serra do Mar forest, urban areas); Guapimirim mangroves and tidal flats (near-zero relief); canalised rivers, polders and dikes in Baixada Fluminense (Sarapuí, Iguaçu, Pavuna/Meriti, Estrela) needing burning/enforcement and culvert records; Rio–Petrópolis road/rail embankments; storm-drain outfalls (Rio, Niterói, São Gonçalo) as diffuse coastal drainage; Guandu inter-basin transfer as explicit flux.

## Options for D001 (none adopted)
a) Default: stop the terrain gate; never resample 20/30 m products.
b) TanDEM-X 12 m DSM via DLR science proposal (requires accepting a DSM and a canopy-correction method).
c) WorldDEM Neo 5 m DTM (commercial quote).
d) Hybrid: municipal LiDAR DTMs + (b) or (c) upstream; needs seam/datum harmonisation.
e) Formal data requests to IBGE, INEA, CEPERJ, IPP, Niterói and Baixada municipalities.
