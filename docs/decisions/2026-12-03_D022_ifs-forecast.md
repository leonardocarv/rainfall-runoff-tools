# D022 — ECMWF IFS open data for the forecast and the ERA5 bridge

Date: 2026-12-03. Status: **approved in principle** (user answer "IFS 0,25° + desagregação
(Recommended)"); the access plan below is to be confirmed by inspecting real index files before
any bulk download. Request: "usar o IFS na previsão, para casar com o vento da oper".

## Source
ECMWF open data, IFS high-resolution forecast (`oper`, 00/06/12/18 UTC), 0.25° grid, GRIB2,
licence CC-BY-4.0, anonymous HTTPS (data.ecmwf.int; mirrors on cloud providers). Parameters used:
tp, ssrd, strd (accumulated from the start), 2t, 2d, 10u, 10v, sp. Steps every 3 h to 144 h.
Only global fields are published: messages are fetched by byte range from each step's index, then
cropped to the case box and discarded (size per cycle to be measured; expected hundreds of MB
transferred, kB kept).

## Hourly disaggregation (the model is hourly)
- tp: each 3-h increment split equally over its three hours (mass conserved);
- ssrd: each 3-h energy split by the hourly top-of-atmosphere insolation of the cell (solar
  geometry), so that the total is conserved and night hours stay zero; strd split equally;
- 2t, 2d, 10u, 10v, sp: linear in time between steps, then interval means as for ERA5.

## Chain
IFS replaces GFS for the forecast and for the bridge (steps 0–6 of past cycles; fallback steps
6–12 of the cycle before). GFS stays as fallback when an IFS cycle is missing, labelled. New
`forcing_kind` values `ifs_bridge`, `ifs_forecast` (column set unchanged; readers must accept them).
Retention on the ECMWF server is short (days), so subset cycles are cached locally on each run.

## Access plan confirmed on real files (2026-12-03)
- Index files of cycle 2026-12-03 00 UTC: the 8 surface parameters exist at every step; one
  step's 8 messages total about 3.9 MB (step 0: 2.6 MB, accumulations are constant fields).
  A 120-h forecast is 41 steps, about 160 MB transferred; a bridge segment 3 steps, ~12 MB;
  cropped files kept: a few kB per step.
- Retention: data.ecmwf.int had 2026-12-01 but not 2026-11-30 (about 3 days). The AWS mirror
  (`ecmwf-forecasts`, eu-central-1) had 2026-11-20, but answered `503 SlowDown` to range
  requests during testing; it is kept as a fallback host. Throughput from this machine to
  data.ecmwf.int was ~0.1–0.3 MB/s per connection, so the 8 messages of a step are fetched
  with at most 4 concurrent range requests.
- Live check (steps 0–21 of 2026120300): window totals conserved by the hourly split
  (ssrd 668.893 MJ both ways; tp within the 4 rounding zeros); daytime short-wave rises from
  ~170 W m-2 (09–10 UTC) to ~680 W m-2 (14–15 UTC) and falls to ~50 W m-2 (20–21 UTC).
- Implementation: `providers/ifs.py`, `operational.forecast_provider: ifs`, `ifs_dir`; bridge
  and forecast try IFS first and fall back to GFS (`gfs_fallback` flag, degraded status).

## Independent review (2026-12-03) and status
- Claimed blocking: 06/18 UTC runs as stream `scda` up to 90 h. Checked on the server the same
  day: `…/06z/ifs/0p25/oper/…-{0,90,120,144}h-oper-fc.index` and the 18z equivalents all
  exist (HTTP 200) and the `scda` path does not (404). Not applicable.
- Fixed: provider-specific publication delay (GFS 3.5 h, IFS 7 h; the 12 UTC IFS cycle was
  complete at 20:27 UTC, 18 UTC not yet); `old_cycle` kept on GFS fallback; any IFS fetch or
  decode error counts as missing so GFS can stand in; responses whose length differs from the
  index (Range not honoured) are rejected; `gfs_cycle_utc` only when GFS is used; config
  validator for `ifs_dir`; tests for real eccodes decode/crop, IFS→GFS choice, limited flags.
- Status: implemented and tested; **not switched on** in `configs/guanabara.example.yaml`
  (`forecast_provider: gfs`) until the user approves the access plan above (~160 MB per
  forecast from data.ecmwf.int, a few minutes per cycle from this network).
