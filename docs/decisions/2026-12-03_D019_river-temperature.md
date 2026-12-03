# D019 — River water temperature at the outlets

Date: 2026-12-03. Status: **approved: option A and the plan** (user 2026-12-03: "pode seguir com o
plano da opção A"). Within the plan: product as `rrt-discharge-csv/2` columns, no pavement
heating in the first version, data audit metadata-only (as recommended). Each data download
and the Delft3D converter (step 5) still need their own approval. User request (2026-12-03): "eu queria
implementar aquela ideia de estimar a temperatura do rio. Audite na internet papers e me
apresente um plano". Earlier answer to the same topic: "ainda não" (now reopened by the user).

## Need
The Delft3D-4 Guanabara case uses one constant river temperature, 21.9 °C, at every river
(deflt3d-operational D058/D073: the CMEMS surface mean at the start of the 2023 run). D073
leaves "river temperature 21.9 °C for a year-round cycle" open. The goal is an hourly
temperature per outlet, consistent with the discharge product, for hindcast and forecast.

## Literature audit (web, 2026-12-03; abstracts and repository pages, full texts not yet read)
| Ref | Work | Relevance |
|---|---|---|
| T1 | Caissie (2006) The thermal regime of rivers: a review. Freshw. Biol. 51, 1389–1406, doi:10.1111/j.1365-2427.2006.01597.x | Three model classes: deterministic heat budget, regression, stochastic |
| T2 | Dugdale, Hannah & Malcolm (2017) review of process-based river temperature models | Process models: data needs and limits |
| T3 | Gallice et al. (2015) HESS 19, 3727–3753, doi:10.5194/hess-19-3727-2015 | Ungauged basins: most regional models predict yearly aggregates; physics-derived statistical model of monthly means (RMSE ≈ 1.3 °C in their Swiss network) |
| T4 | Toffolon & Piccolroaz (2015) ERL, air2stream | Hybrid daily model from air temperature and discharge; lumped heat budget; needs observed water temperature to calibrate (up to 8 parameters) |
| T5 | Piccolroaz et al. (2016) Hydrol. Process. | air2stream better than regression models across time scales |
| T6 | Almeida & Coelho (2023) GMD 16, 4083 | air2stream vs ML vs regression with scarce forcing; choice depends on observations available |
| T7 | Mohseni, Stefan & Erickson (1998) WRR, doi:10.1029/98WR01877; Erickson et al. (1998) | Logistic weekly air–water regression; >3 years of record needed for stable parameters |
| T8 | Edinger et al. (1974); Martin & McCutcheon (1999); Jobson & Schoellhammer (1987) | Equilibrium temperature and heat-exchange coefficient: first-order relaxation of water temperature towards a meteorological equilibrium |
| T9 | SESTET (EPFL): spatially explicit stream temperature model based on equilibrium temperature | Equilibrium temperature with advection through a network |
| T10 | van Vliet et al. (2012) HESS 16, 4303 (VIC-RBM); Wanders et al. (2019) WRR (DynWat); Bosmans et al. (2022) Sci. Data (FutureStreams) | Global process models, 10–50 km, daily/weekly: too coarse for 30–1,300 km² catchments; at most a sanity check |
| T11 | Rahmani et al. (2021) Hydrol. Process. doi:10.1002/hyp.14400; ERL (2021) | LSTM stream temperature, RMSE ≈ 0.7–1.1 °C with hundreds of gauged US basins; ML deferred here (D017) |
| T12 | UFPR thesis (Paraná rivers), "Dinâmica térmica em rios e relações com variáveis meteorológicas" | Brazilian rivers: nonlinear regression on air and equilibrium temperature, daily RMSE 0.39–0.47 °C at two rivers; worse where groundwater matters |
| T13 | EPA CADDIS (urbanisation–temperature); TURM; MINUHET | Runoff from heated pavements can be ~10 °C warmer at the start of a storm; urban baseflow warmer |

## Observations (to be audited before any download; none found as ready series)
- INEA freshwater quality network, RH V (Baía de Guanabara): about 55 points in 33 rivers,
  quarterly grab samples (2015 presentation); water and air temperature are measured (IQA
  uses their difference). Raw values not published as series; a request to INEA (GERQUALI)
  is likely needed.
- ANA national network: about 1,600 stations with multiparameter probes (temperature among
  them); which ones fall inside the 14 catchments is unknown.
- SiMCosta RJ-3/RJ-4 (already used in deflt3d-operational): bay, not rivers.
Grab samples cannot test the diel cycle; at best they test bias and the seasonal cycle.

## Options
- **A. Lumped heat budget per outlet, driven by the existing forcing and GR4H flow
  components (recommended).** Inflow temperature = flow-weighted mix of a slow component
  (groundwater ≈ long-term mean catchment air temperature) and a quick component (rain and
  storm runoff ≈ wet-bulb temperature; optional pavement heating for the impervious
  component, T13). The mix is then carried through a travel time taken from the Kirpich tc
  and relaxed towards the equilibrium temperature computed hourly from ERA5/GFS radiation,
  air temperature, humidity and wind (T8, T9), with an ensemble over uncertain parameters
  (depth–discharge relation, riparian shading, residence time; the bulk transfer
  coefficient is fixed at the Delft3D value). No calibration is required to
  run it; observations would constrain it. Hourly, same states and forcing kinds as
  discharge.
- **B. air2stream (T4) per outlet.** Strong where daily water temperature exists; needs
  calibration data that the 14 outlets do not have; daily only.
- **C. Logistic air–water regression (T7, T12).** Simplest; needs several years of
  observations per site; no flow dependence; weekly/daily.
- **D. ML (T11).** Deferred by D017.
- **E. Global product (T10).** Too coarse; FutureStreams access to be confirmed; check only.

## Proposed plan (each step needs approval)
1. Data audit: list INEA and ANA points with water temperature inside the 14 catchments
   (metadata only), and ask the user whether to request INEA raw data.
2. Implement option A as a separate module (`temperature/`), with unit tests and a mass and
   energy check, on synthetic cases first.
3. Hindcast 2020–2026 with ERA5; compare with the audited observations (labelled
   validation only where independent), with the 21.9 °C constant and with T10 if available.
4. Add temperature to the product: proposal `rrt-discharge-csv/2` with `t_mean_c`,
   `t_p10_c`, `t_p50_c`, `t_p90_c` (alternative: separate `temperature.csv`). Temperature
   must be mixed weighted by discharge, never averaged arithmetically across outlets.
5. Delft3D-4 converter in deflt3d-operational (river temperature series), separate decision
   there.
6. Independent review; report section.

## Open questions for the user
Option (A recommended); data request to INEA; product format (v2 columns recommended);
whether to include pavement heating in the first version (recommended: no, as a later test).

## Implementation, first results and independent review (2026-12-03)
- Data audit (step 1, metadata only): the ANA inventory already on disk lists 38 INEA
  water-quality stations inside the 14 catchments (period from 2000, operating; codes such
  as SP0300 Sarapuí, AC0240 Acari, IR0540 Iriri, SB0998 Soberbo, CN0100 Faria Timbó). Their
  water-temperature series are not downloaded (ANA HidroWebService quality series or an INEA
  request: needs its own approval).
- Code (step 2): `temperature/heat.py`, `operational.step`, temperature restart states,
  product `rrt-discharge-csv/2`, hindcast statistics with a table fingerprint,
  `tools/ops/build_temperature_parameters.py`, `tools/ops/temperature_diagnostics.py`;
  Guanabara table `configs/guanabara/temperature_params_v1.csv` (200 members, seed 20261203).
  Tests 131 passed; ruff and mypy clean. The D018 run was moved to `runs/ops_d018/` and the
  chain spun up again from 2020 (states carry the temperature table fingerprint).
- Hindcast 2021–2026 (step 3, no observations): discharge-weighted bay mean 22.3 °C (Delft
  constant 21.9 °C); monthly cycle only 21.1 (Aug) – 23.4 (Mar) °C, while catchment ERA5 air
  temperature varies by about 6 °C (e.g. Canal do Cunha Jan 26.5, Jul 20.5 °C; water 24.4 /
  21.8 °C). Mean diel range 1.2 (Guapi-Macacu) – 6.6 °C (Guaraí). First real cycle
  2026120312: status ok, schema /2.
- Independent review (read-only agent). Blocking (science): (1) GR4H routing-store outflow
  carries ~90 % of effective rain, so treating it as groundwater-temperature flow makes the
  inflow almost always t_gw; (2) with Kirpich-based residence times the reach equilibrates
  only 4–30 % towards T_e; (3) a 1-year running mean passes ~16 % of the annual air
  amplitude. Together they explain the flat seasonal cycle — a structural artefact, not a
  finding. Important, fixed: hindcast statistics now carry the fingerprint (stale/mixed
  statistics refused; existing files back-filled after checking the 14 states had the same
  fingerprint); labels (at-a-station Leopold & Maddock exponents; "inspired by" air2stream);
  D019 text (no wind-function ensemble); references added (full texts not read); member
  check; tool overwrite guard and table SHA; tests for fine-step integration, outlet
  ordering, refused states/statistics, schema /1. Open: structural options (A1 baseflow
  separation, A2 shallow-subsurface temperature with e-folding 15–90 d, B longer exposure),
  a sensitivity hindcast, and the observation download — all for the user to decide. Until
  then the temperature is structure-dependent and unvalidated.
