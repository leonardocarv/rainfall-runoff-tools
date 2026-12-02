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

## Addendum 2026-12-01 — telemetric rain extraction and annual water-balance audit
- `tools/audit/inea_telemetry_rain.py` reads the three sheet layouts (2014–2015 no time zone,
  taken as UTC-3 up to 2014 and UTC from 2015 per the guide; 2016–2020 "UTC"; 2021+ "GMT"/"GTM"),
  corrected value when present, else raw (counted) → `data/processed/inea_rain_hourly_v2`
  (2013–2018, 2023–2024). Four sheets unreadable (Estrada da Conceição 2015–2017, Orindi 2017).
- Raw telemetric rain before 2021 has gross errors: annual totals of 66,495 and 99,628 mm,
  hourly values up to 68,158 mm, and near-zero years (Tanguá 2014: 2 mm in 335 days). Not used
  without a quality control (none approved). 2023 unchanged by the new reading rule.
- `tools/pilot/water_balance_audit.py` → `runs/water_balance_audit` (indicator (P − Q)/ET0 ≈
  AE/ET0 + storage change; humid catchment expectation roughly 0.6–1.0):
  - Parque Ribeira with ANA gauge rain: 1.36 (2013), 1.13 (2015), 1.20 (2016 ANA) or 1.84 (2016
    INEA), 1.07 (2017), 1.78 (2018): the catchment yields less water than the rain implies in
    every year (consistent with the negative X2 found in calibration).
  - The 2016 "anomaly" is mostly a forcing artefact: gauges give 2,857 mm in 2016 vs 1,941 mm
    in 2015, while ERA5 gives 2,186 vs 2,197 mm. With gauge rain, ANA 2016 (runoff ratio 0.51)
    fits the other years (0.32–0.46) better than INEA 2016 (0.25). The ANA/INEA conflict stays
    open, but it no longer explains the calibration problem by itself.
  - 2018 with ERA5 rain, neighbouring gauges: Duas Barras 0.44, Guapimirim 0.42, Japuíba 0.83,
    Cachoeiras de Macacu 0.94, Quizanga 1.07, CEDAE 1.12, Tatu 1.10, Soarinho 1.55, Parque
    Ribeira 1.27. The spread is larger than plausible AE differences: rainfall varies within one
    ERA5 cell (orography; cf. Japuíba 1,588 vs Quizanga 3,094 mm in 2023).
  - 2023 with INEA gauge rain: CEDAE 0.55 (Q 1,249 mm, high; 966 mm in 2018 with similar ERA5
    rain), Cachoeiras de Macacu 0.79, Quizanga 0.89.
- Area check: Orindí and Reta Nova did not snap within 3 cells (0.1 km2); snapped by agency
  area within 10 cells (101 and 374 km2), marked in the CSV.
