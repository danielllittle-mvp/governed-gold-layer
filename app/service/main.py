"""Serve the reconciliation application.

    uvicorn --app-dir app/service main:app

The Databricks token stays in this process.  The browser never receives it.
"""

import json
import os
import re
import sys
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from queries import Questions

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "semantic"))

import glossary as glossary_file  # noqa: E402
from metric_views import CATALOGS, connect  # noqa: E402

CACHE_SECONDS = 300
MONTH_PATTERN = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
GAME_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,40}")


class Warehouse:
    """One shared connection, reopened once if it has expired."""

    def __init__(self):
        self.connection = None
        self.lock = threading.Lock()

    def run(self, sql, parameters):
        with self.lock:
            for attempt in (1, 2):
                try:
                    if self.connection is None:
                        self.connection = connect()
                    with self.connection.cursor() as cursor:
                        cursor.execute(sql, parameters or None)
                        return cursor.fetchall()
                except Exception:
                    self.connection = None
                    if attempt == 2:
                        raise


def test_results(target, path=ROOT / "dbt" / "target" / "run_results.json"):
    """Summarize the latest dbt run on this machine, if it used this target."""
    if not path.exists():
        return None
    run = json.loads(path.read_text())
    # dbt records no target when it used the default, which is dev.
    if (run.get("args", {}).get("target") or "dev") != target:
        return None
    statuses = [r["status"] for r in run["results"] if r["unique_id"].startswith("test.")]
    if not statuses:
        return None
    return {
        "at": run["metadata"]["generated_at"],
        "passed": statuses.count("pass"),
        "warned": statuses.count("warn"),
        "failed": len(statuses) - statuses.count("pass") - statuses.count("warn"),
    }


def create_app(run, target):
    app = FastAPI(title="Governed Gold Layer")
    questions = Questions(run, CATALOGS[target])
    cache = {}

    def cached(key, answer):
        saved = cache.get(key)
        if saved and time.monotonic() - saved[0] < CACHE_SECONDS:
            return saved[1]
        try:
            result = answer()
        except Exception as error:
            print(f"Query failed for {key}: {error}", file=sys.stderr)
            raise HTTPException(502, "Databricks did not answer the query.") from error
        cache[key] = (time.monotonic(), result)
        return result

    @app.get("/api/months")
    def months():
        return cached("months", questions.months)

    @app.get("/api/reconciliation")
    def reconciliation(month: str | None = None):
        if month is not None and not MONTH_PATTERN.fullmatch(month):
            raise HTTPException(422, "A month looks like 2025-11.")
        return cached(("reconciliation", month), lambda: questions.reconciliation(month))

    @app.get("/api/games")
    def games():
        return cached("games", questions.games)

    @app.get("/api/games/{game_id}")
    def scorecard(game_id: str):
        if not GAME_PATTERN.fullmatch(game_id):
            raise HTTPException(422, "That is not a game identifier.")
        return cached(("game", game_id), lambda: questions.scorecard(game_id))

    @app.get("/api/metrics")
    def metrics():
        glossary = glossary_file.load()
        views = {view["source"]: view["name"] for view in glossary["views"]}
        fields = ("name", "description", "owner", "consumers", "verified")
        return [
            {field: metric[field] for field in fields}
            | {
                "view": views[metric["source"]],
                "calculation": glossary_file.expression(metric),
            }
            for metric in glossary["metrics"]
        ]

    @app.get("/api/health")
    def health():
        loads = cached("loads", questions.loads)
        return loads | {"target": target, "tests": test_results(target)}

    built = ROOT / "app" / "web" / "dist"
    if built.exists():
        app.mount("/", StaticFiles(directory=built, html=True))
    return app


app = create_app(Warehouse().run, os.environ.get("APP_TARGET", "dev"))
