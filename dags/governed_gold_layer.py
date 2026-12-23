"""Load a batch, rebuild and test gold, then publish and check the metrics.

Each step runs a command that also works by hand.  Airflow supplies the order,
the schedule and the retries.  The commands use the project's own Python
environment, named by GOLD_PYTHON, so Airflow and dbt never share packages.
"""

import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from airflow.sdk import Param, dag, task
from airflow.sdk.exceptions import (
    AirflowException,
    AirflowFailException,
    AirflowSkipException,
)

ROOT = Path(__file__).resolve().parent.parent
BATCHES = ["season", "duplicate_tickets", "unmatched_sponsorship", "missing_free_throw"]

# Exit codes set by loader/load.py.
QUARANTINED = 3
ALREADY_LOADED = 4


def run(program, *arguments, folder=ROOT):
    """Run a program from the project environment and return its exit code."""
    python = os.environ.get("GOLD_PYTHON")
    if not python:
        raise AirflowFailException("GOLD_PYTHON is not set.  See the README.")
    command = [str(Path(python).parent / program), *arguments]
    print("Running:", " ".join(command), flush=True)
    return subprocess.run(command, cwd=folder, check=False).returncode


def succeed(program, *arguments, **options):
    """Run a program and fail the task unless it succeeds."""
    code = run(program, *arguments, **options)
    if code:
        raise AirflowException(f"{program} stopped with exit code {code}.")


@dag(
    schedule="0 6 * * *",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    # Batches are staged in shared tables, so only one run may be active.
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=2)},
    params={
        "batch": Param("season", enum=BATCHES, description="The batch to load"),
        "target": Param("dev", enum=["dev", "prod"], description="The environment"),
    },
    tags=["gold"],
    doc_md=__doc__,
)
def governed_gold_layer():
    @task
    def generate_batch(params):
        succeed("python", "generator/generate.py", params["batch"])

    @task
    def load_batch(params):
        folder = f"data/{params['batch']}"
        code = run("python", "loader/load.py", folder, "--target", params["target"])
        if code == QUARANTINED:
            # The data is wrong, so another attempt would fail in the same way.
            raise AirflowFailException("The batch was quarantined.  Silver was not changed.")
        if code == ALREADY_LOADED:
            raise AirflowSkipException("The batch is already in silver.")
        if code:
            raise AirflowException(f"The loader stopped with exit code {code}.")

    # Gold is tested on every run, including runs with nothing new to load.
    @task(trigger_rule="none_failed")
    def build_gold(params):
        options = ("--profiles-dir", ".", "--target", params["target"])
        succeed("dbt", "deps", *options, folder=ROOT / "dbt")
        succeed("dbt", "build", *options, folder=ROOT / "dbt")

    @task
    def publish_metrics(params):
        succeed("python", "semantic/metric_views.py", "publish", "--target", params["target"])

    @task
    def check_metrics(params):
        succeed("python", "semantic/metric_views.py", "check", "--target", params["target"])

    generate_batch() >> load_batch() >> build_gold() >> publish_metrics() >> check_metrics()


governed_gold_layer()
