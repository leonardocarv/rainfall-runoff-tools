# D020 — Imunana withdrawal on the Guapi-Macacu outlet

Date: 2026-12-03. Status: **approved** (user answer "6,4 m³/s constante (Recommended)" to the
question on how to discount the Imunana intake). Request: "descontar a captação de Imunana no
Macacu".

## Facts
- CEDAE draws water from the Canal de Imunana (after the Guapiaçu–Macacu confluence, Guapimirim)
  for the Laranjal treatment plant: intake 7,100 L/s, mean treated flow 6,400 L/s (CEDAE annual
  water-quality reports 2022 and 2025, Imunana-Laranjal). The canal also supplies the Porto das
  Caixas, Manilha and Marambaia plants (no rates found).
- Position check (2026-12-03): the calibration gauge "Barragem da CEDAE" (59248900, Rio Macacu,
  1,070 km², -22.6581 -42.9366) drains the Macacu only, upstream of the confluence; the Imunana
  pumping station (SGB-CPRM 2242011, -22.6856 -42.9497) is downstream and falls in the
  `rio_guapi_macacu` catchment of the v3_b10 raster. The calibrated parameters therefore describe
  natural flow; the withdrawal is not already in them. Coordinates are catalogue values.

## Rule
A constant 6.4 m³/s is subtracted from every member of `rio_guapi_macacu` each hour, floored at
zero (the shortfall is counted); configured as data (`operational.withdrawals`), not code. Rows of
the outlet carry `net_of_withdrawal`; hours where a member could not supply the full rate add
`withdrawal_limited`. Return flows (treated water, sewage) reach other parts of the bay and are
not modelled. The withdrawal changes stored statistics, so it joins the state fingerprint.

## Alternatives
7.1 m³/s (capacity); a real withdrawal series from CEDAE/Águas do Rio (preferred when available).

## Implementation (2026-12-03)
`operational.withdrawals` (config), applied in `operational.step` after GR4H; shortfall logged
(member-hours and m3), rows flagged. Guanabara Sep–Nov 2026 hindcast: Guapi-Macacu 87.1 →
80.7 m3/s (with the D021 change elsewhere), 126 of 2,111 hours `withdrawal_limited`.
