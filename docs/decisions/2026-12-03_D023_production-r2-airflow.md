# D023 — Production: daily cycle in Airflow, delivery to Cloudflare R2

Date: 2026-12-03. Status: **approved** (user: "Nós vamos fornecer as previsões/dados. Vamos colocar
em produção, os resultados serão disponibilizados ao colega a partir do R2 cloudflare (retenção de
7 dias). Já há uma pasta que disponibilizo dados do WRF. Vamos entregar o hindcast e também o
forecast diário, com temperatura ligada (orquestre com o airflow)"; IFS access plan: "aprovado";
lowland bias: "deixe como está").

## Configuration (configs/guanabara.example.yaml)
Temperature on (D019, unvalidated, structure-dependent), IFS forecast with GFS fallback (D022),
Imunana withdrawal (D020), Caceribu own parameters (D021); product `rrt-discharge-csv/2`.

## Delivery
- Bucket `metocean` (same as the WRF deliveries; credentials R2_* in the machine-local env file
  already used by the Vitória publisher, read by `rainfall_runoff.publish.s3`, never logged).
- Prefix `private/rivers/guanabara/<YYYYMMDDHH>/`, next to `private/roms/<run>/` (WRF for ROMS),
  same convention: data files first, `_READY.json` last with sizes and SHA-256.
- Each folder: `discharge.csv`, `outlets.csv`, `metadata.json`, `README.txt` and `hindcast/`
  (ERA5-only product from 2026-09-01 to the ERA5 end of the cycle).
- Retention: folders whose cycle is older than 7 days are deleted (only under this prefix);
  local cycle products and GFS/IFS caches older than 14 days are deleted (`rrt ops-clean`).
- A cycle already published is not re-uploaded (a re-run of the same forecast cycle with newer
  ERA5 keeps the first upload).
- S3 client: standard library SigV4 (no new dependency).

## Orchestration
DAG `rrt_guanabara` (source `airflow/dags/rrt_guanabara.py`, linked into the Airflow DAG folder
of deflt3d-operational), daily 08:30 UTC: `cycle` (rrt ops-cycle; exit 3 degraded is published),
`publish`, `clean` (all_done), `run_failed` (one_failed). Runs the `rrt` CLI in the conda env.

## First runs (2026-12-03/04)
Manual cycle 2026120312: IFS forecast; bridge 13 IFS + 11 GFS segments (IFS older than ~3 days
not on data.ecmwf.int, AWS mirror throttled) → `degraded`; published and SHA-256 verified
(7 files). First Airflow run (00:33 UTC 12-04): cycle/publish/clean success; ERA5 request for
2026-11-28 failed (CDS 400, data not released yet; non-fatal).
