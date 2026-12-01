# D016 — INEA hydrometric data (public Google Drive)

Date: 2026-12-01. Status: **approved** (search for INEA discharge: user 2026-12-01 "Vou seguir a
recomendação"; downloads delegated: "so, go on (you manage all download)").

## Source and access
INEA guide "Orientações para uso dos dados" (updated 2023-01-30, linked from the INEA page
Monitoramento Hidrometeorológico) points to a public Google Drive folder with station
inventory and fact sheets, discharge measurements, rating curves ("Curvas-Chave"),
conventional daily databases (Access97, Hidro format) and 15-min telemetric rain and level
since 2008. Telemetric times: local until 2014, UTC from 2015 (guide). Data are raw except the
consolidated/consisted folders. No licence is stated: cite INEA as the source; redistribution
not assumed.
Tool: `tools/audit/inea_drive_fetch.py` (gdown 6.5.2; listing of 2,524 files saved as
`data/raw/inea/drive_listing_2026-12-01.txt`). Downloaded 53 files, 863 MB (manifest with sha256):
telemetry of 25 stations in the catchments, rating-curve workbooks and reports, inventory 2026.

## Daily discharge ("Curvas-Chave/Dados Consistidos")
`tools/audit/inea_daily_discharge.py` → `data/processed/inea_daily_q/` (15 stations): Japuíba
(2008–2025, 5,111 d), Quizanga (5,287 d), Duas Barras (4,354 d), Cachoeiras de Macacu (4,079 d),
Barragem da CEDAE (2014–2025, 3,230 d, incl. 351 d of 2023), Parque Ribeira (2008–2018), Estrada
da Conceição, Reta Nova, Parque São Miguel, Orindí, Tanguá, Tatu, Soarinho, Guapimirim, BR-101.

## Cross-check with ANA (Parque Ribeira 59240000)
2,097 common days 2010–2018: annual means agree in 2013, 2014, 2015, 2017 (e.g. 6.10 vs 6.10,
5.69 vs 5.57), but **2016 differs**: ANA 13.65 vs INEA 6.51 m3/s, with ratios 2–4 in the wet
months (Jan, Feb, Mar, Nov, Dec). ANA 2016 values are consistency level 2, last altered
2024-03-06. The three 2016 ANA gaugings (6.16, 4.30, 4.89 m3/s) lie between both series at low
flow (ANA 5.67/4.29/5.20, INEA 6.00/3.98/4.47), so the wet-season conflict cannot be resolved
here. Consequence: the "anomalous" 2016 runoff found under D003/D004 may be a data conflict;
2016 must be flagged or excluded in calibration until resolved (to ask ANA/INEA).
