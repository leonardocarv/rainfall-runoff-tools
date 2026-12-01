# Phase 0 — Forcing and observations audit (Guanabara pilot)

Audit date: 2026-11-30. Read-only: documentation pages, GRIB `.idx`/`.index` inventories, HTTP HEAD sizes and the ANA station inventory XML only; no data files downloaded. Produced by the forcing-specialist agent; consolidated by lead. V = verified from the cited source; U = unverified.

## A. Atmospheric forcing
"Cells" = grid cells over the ~4,000 km² basin. Catchments <100 km² are sub-cell, so fractional area weighting is mandatory.

| Product | Grid / cells | Step / period / latency | Precipitation semantics | PET vars | Licence / access | Evidence |
|---|---|---|---|---|---|---|
| ERA5 single levels | 0.25° (~31 km native) / ~6 | hourly; 1940–; ERA5T ~5 d | V: `tp` (m) accumulated over the hour ending at validity time | t2m, d2m, ssrd, u10, v10, sp, pev | V: CC-BY; cdsapi (new CDS) | confluence.ecmwf.int/display/CKB/ERA5%3A+data+documentation |
| ERA5-Land | 0.1° (~9 km native) / ~35 | hourly; 1950–; ~5 d | V: accumulated from 00 UTC; the 00 UTC value is the previous day's 24 h total (daily-reset differencing) | same | V: CC-BY; cdsapi | confluence.ecmwf.int/display/CKB/ERA5-Land%3A+data+documentation |
| IFS open data (HRES oper / ENS enfo) | 0.25° (0.1° announced from 2026-10-20) / ~6 | 00/06/12/18; 00/12: 0–144 h 3-hourly then 6-hourly to 360 h; 06/18: 0–144 h; rolling archive ~2–3 days | U: `tp` accumulated from step 0 (confirm via GRIB stepRange on a sample) | V (index): 2t, 2d, 10u, 10v, sp, ssrd, strd, tp, cp | V: CC-BY-4.0 + ECMWF terms; ecmwf-opendata, cloud mirrors | ecmwf.int/en/forecasts/datasets/open-data |
| IFS HRES/ENS via MARS | 9 km | hourly steps, long archive | as above | full | U: licence/cost not checked | — |
| GFS 0.25° | 0.25° / ~6 | V: 00/06/12/18; f000–f120 hourly, f123–f384 3-hourly | V (idx): two APCP records — 6-h resetting bucket (0-1…0-6, 6-7…; 3-h buckets after f120) and running total from 0; PRATE/DSWRF/DLWRF are bucket averages | TMP, DPT, RH, SPFH 2 m; U/V 10 m; PRES; DSWRF; DLWRF; PEVPR | U: public domain (not checked); AWS noaa-gfs-bdp-pds, NOMADS | nco.ncep.noaa.gov/pmb/products/gfs/ |
| WRF (user runs) | user (1–3 km) | user | U: RAINC+RAINNC accumulated from start, optional bucket | full | own | — |
| GPM IMERG V07 | 0.1° (U) / ~35 | V: half-hourly; 1998–; Early ~4 h, Late ~12–14 h, Final ~2.5–3.5 months | V: half-hourly rate mm/h (GeoTIFF: accumulations ×10) | none | V: free, Earthdata/PPS registration | gpm.nasa.gov/data/imerg |
| MERGE/CPTEC | ~10 km (U) | V: daily GRIB2 1998–, IMERG V07B + gauges; hourly "in progress" | U: daily window | pending | U: CC-BY-SA 4.0; FTP | ftp.cptec.inpe.br/modelos/tempo/MERGE/GPM/MERGE_READ-ME.pdf |

Volume estimates (arithmetic, unverified; bbox incl. buffer ~1.7°×1.4°, 8 vars float32): ERA5 10 yr hourly ~160 MB; ERA5-Land 10 yr ~760 MB; IMERG 10 yr ~190 MB; IFS open data per HRES cycle ~250–300 MB via byte ranges (full global files ~8.7 GB; ENS tp-only ~1 GB/cycle; kept subset ~kB); GFS per cycle ~1 GB via AWS byte ranges, <10 MB via NOMADS grib-filter (recent cycles only).

Scale mismatch: 0.25° ≈ 700 km² per cell, 0.1° ≈ 115 km². Serra do Mar orography and convective cells are unresolved; gauge evaluation and bias correction are essential, particularly hourly.

## B. Observation networks
| Network | Access | Status |
|---|---|---|
| ANA HidroWebService | V: registration by email (CPF/CNPJ) → OAuth token (60 min); IP blocking on excessive re-auth. Legacy SOAP inventory answered without login | manual-hidrowebservice_publica.pdf (v20.02.2026) |
| INMET automatic (A6xx) | U: API connection reset (possible geo-block); token unconfirmed; raw, not QC'd | portal.inmet.gov.br |
| CEMADEN | U: no official API found; portal migrating | gov.br/cemaden |
| Alerta Rio (GEO-RIO) | V: 33 stations, 5-min transmission, record from 1997. U: raw-series download route | sistema-alerta-rio.com.br annual report 2024 |
| INEA Sistema de Alerta de Cheias | U: no public endpoint; many INEA stations appear in ANA inventory | — |
| CPRM/SGB | not checked | — |

### Discharge stations in ANA inventory (V: discharge-measurement period in station metadata; U: usable rating curve/series)
Drainage area km², start of open-ended discharge period:
- Macacu: 59235002 Cachoeiras de Macacu (149, 1976); 59237000 Japuíba (256, 1976); 59248900 Barragem CEDAE (1070, 1998)
- Guapiaçu: 59242000 Duas Barras (83, 1976); 59245002 Quizanga (353, 1976)
- Iconha: 59245200 Orindi (47, 1976)
- Guapimirim: 59249010 (2016)
- Inhomirim: 59251700 Piabetá (89, 1998)
- Suruí: 59252000 (34, 1998)
- Saracuruna: 59270000 (93, 2019)
- Capivari: 59281300 (104, 1998)
- Botas: 59280050 (49, 2008)
- Sarapuí: 59284200 (28, 1998); 59285000/59286000 (55, 1985/86); 59287000 (101, 1985)
- Pavuna: 59305002/59305003 (78)
- Faria-Timbó: 59305035 (21)
- Maracanã: 59305054/59305055 (27)
- Colubandê: 59228100 (22)
- Caceribu basin: 59240600, 59240700, 59241800 (2013–14)
- Discontinued: 59240900 Caceribu (235, 1998–2025); 59241200 Caceribu (291, 1998–2018); 59279000 Iguaçu Catavento (87, 1998–2021); 59250900 Majé (89, 1998–2021); DNOS 1950s–60s stations.
- Not Guanabara: 59314600 Guandu, 59256000 (Sepetiba); 59305068–59305112 (Jacarepaguá lagoons).

Tidal/backwater influence (U, flag): lower Sarapuí (BR-040, Gramacho), Pavuna/Meriti, Iguaçu lowlands, Barragem CEDAE/Imunana reach. Upland Macacu, Guapiaçu, Iconha and Duas Barras stations are the most plausible calibration candidates, pending series and rating-curve inspection.

## C. PET options (proposals only)
1. Hourly FAO-56/ASCE Penman–Monteith from reanalysis/NWP fields (GFS radiation needs de-bucketing).
2. Daily FAO-56 PM with approved disaggregation.
3. Hargreaves–Samani fallback (Tmax/Tmin), with evidence.
4. ERA5 `pev` / GFS `PEVPR` — not reference ET; not recommended without evidence.
INMET stations could provide an independent PET check.

## Access blockers for the user
1. CDS token valid for new CDS; accept ERA5 and ERA5-Land licences.
2. ANA HidroWebService credentials (email with CPF/CNPJ).
3. Decide on MARS/licensed IFS need; licence/cost.
4. NASA Earthdata/PPS account (IMERG).
5. INMET token / network reachability.
6. Data agreements with INEA, Alerta Rio, CEMADEN for raw series and rating curves.
7. Approve download/storage/licence plan.

## Unverified, to check on approved single-field samples
IFS tp stepRange and 0.1° layout; MERGE daily window/hourly; IMERG grid; GFS licence text; WRF variables; INMET API; CEMADEN/INEA endpoints; rating curves, series and tidal flags per station.
Proposed synthetic tests: ERA5-Land 00 UTC rollover; GFS 6-h bucket de-accumulation incl. f120 switch; IFS from-start differencing; NaN-not-zero propagation.
