"""rrt Guanabara daily cycle (D023): river discharge + water temperature, delivered to R2.

Source of truth: rainfall-runoff-tools/airflow/dags/rrt_guanabara.py, linked into the Airflow
DAG folder. Airflow only orchestrates short calls of the ``rrt`` CLI (runnable by hand,
docs/OPERATIONS.md):

    cycle -> publish -> clean (all_done) ; run_failed (one_failed) marks the run failed

* ``cycle``: ``rrt ops-cycle`` — ERA5 update (CDS), hindcast from the stored state, newest complete
  IFS cycle (GFS fallback), bridge, forecast, product ``rrt-discharge-csv/2``. Exit 0 ok, 3 degraded
  (published, flagged), 2 failed, 4 another cycle holds the lock (retried).
* ``publish``: ``rrt publish`` — product + ERA5 hindcast since ``publish.hindcast_start_utc`` to
  ``<prefix>/<cycle>/``, ``_READY.json`` last; an already published cycle is skipped.
* ``clean``: ``rrt publish-retention`` (bucket, 7 days) and ``rrt ops-clean`` (local, 14 days).

Schedule 08:30 UTC: the IFS 00 UTC open data are complete about 7 h after the cycle time.
Environment (optional): RRT_REPO, RRT_CONFIG, RRT_CONDA, RRT_ENV (conda environment name).
"""

from __future__ import annotations

import logging
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

from airflow.sdk import TriggerRule, chain, dag, task

log = logging.getLogger(__name__)
REPO = Path(os.environ.get("RRT_REPO", str(Path.home() / "repositories" / "rainfall-runoff-tools")))
CONFIG = os.environ.get("RRT_CONFIG", str(REPO / "configs" / "guanabara.example.yaml"))
CONDA = os.environ.get("RRT_CONDA", str(Path.home() / "miniconda3" / "bin" / "conda"))
ENV_NAME = os.environ.get("RRT_ENV", "rainfall-runoff")


def rrt(*args: str, timeout: int = 3600, ok: tuple[int, ...] = (0,)) -> int:
    """Run ``rrt`` in its conda environment; raise on an exit code outside ``ok``."""
    cmd = [CONDA, "run", "--no-capture-output", "-n", ENV_NAME, "rrt", *args]
    res = subprocess.run(
        cmd, cwd=REPO, capture_output=True, text=True, errors="replace", timeout=timeout
    )
    out = res.stdout + res.stderr
    log.info("rrt %s -> %s\n%s", " ".join(args), res.returncode, out[-3500:])
    if res.returncode not in ok:
        raise RuntimeError(f"rrt {' '.join(args)} failed ({res.returncode}):\n{out[-2000:]}")
    return res.returncode


@dag(
    dag_id="rrt_guanabara",
    schedule="30 8 * * *",
    start_date=datetime(2026, 12, 3, tzinfo=UTC),
    catchup=False,
    max_active_runs=1,
    default_args={"owner": "rrt"},
    tags=["rrt", "guanabara", "rivers"],
    doc_md=__doc__,
)
def rrt_guanabara():
    @task(retries=3, retry_delay=timedelta(minutes=20))
    def cycle() -> int:
        code = rrt("ops-cycle", CONFIG, timeout=3 * 3600, ok=(0, 3, 4))
        if code == 4:  # another cycle holds the lock: try again later
            raise RuntimeError("another rrt cycle is running")
        if code == 3:
            log.warning("cycle degraded (older cycle or fallback); product flagged and published")
        return code

    @task(retries=3, retry_delay=timedelta(minutes=10))
    def publish() -> None:
        rrt("publish", CONFIG, timeout=3600)

    @task(trigger_rule=TriggerRule.ALL_DONE, retries=0)
    def clean() -> None:
        rrt("publish-retention", CONFIG, timeout=1800)
        rrt("ops-clean", CONFIG, "--keep-days", "14", timeout=1800)

    @task(trigger_rule=TriggerRule.ONE_FAILED, retries=0)
    def run_failed() -> None:
        """Marks the run failed when any task failed (clean, an all_done leaf, would hide it)."""
        raise RuntimeError("a task of this run failed; see its log")

    c, p, k, f = cycle(), publish(), clean(), run_failed()
    chain(c, p, k)
    [c, p, k] >> f


rrt_guanabara()
