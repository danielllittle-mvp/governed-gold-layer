"""Load a batch of CSV files into silver, or quarantine it.

A batch is staged first and checked there.  It reaches silver only when every
table passes.  A failed batch is recorded and leaves silver unchanged.

    python loader/load.py data/season
    python loader/load.py data/duplicate_tickets
"""

import argparse
import csv
import os
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from tables import TABLES

CATALOGS = {"dev": "dev_governed", "prod": "governed"}
STAGING = "staging"
AUDIT = "load_audit"
ROWS_PER_INSERT = 1000

# Exit codes that a scheduler can act on.  Any other failure exits with 1.
QUARANTINED = 3
ALREADY_LOADED = 4


class BatchError(Exception):
    """The batch cannot be loaded as requested."""


class AlreadyLoadedError(BatchError):
    """The batch is in silver, so there is nothing to load."""


def literal(value, column_type):
    """Convert CSV text to a SQL literal, or raise ValueError."""
    if value == "":
        return "NULL"
    if column_type == "STRING":
        return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"
    if column_type == "DATE":
        return f"DATE'{date.fromisoformat(value).isoformat()}'"
    if column_type == "BOOLEAN":
        if value not in ("True", "False"):
            raise ValueError(value)
        return value.upper()
    if column_type == "INT":
        return str(int(value))
    if column_type == "DOUBLE":
        return f"CAST({float(value)!r} AS DOUBLE)"
    try:
        number = Decimal(value)
    except InvalidOperation as error:
        raise ValueError(value) from error
    if not number.is_finite():
        raise ValueError(value)
    return f"CAST({number:f} AS {column_type})"


def read_batch(folder):
    """Return ({table: rows of SQL literals}, [type failures])."""
    files = sorted(folder.glob("*.csv"))
    if not files:
        raise BatchError(f"No CSV files found in {folder}")
    unknown = [file.stem for file in files if file.stem not in TABLES]
    if unknown:
        raise BatchError(f"Unknown tables: {', '.join(unknown)}")

    batch, failures = {}, []
    for name in (name for name in TABLES if (folder / f"{name}.csv").exists()):
        columns = TABLES[name].columns
        rows, bad = [], 0
        with open(folder / f"{name}.csv", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != list(columns):
                raise BatchError(f"{name}.csv does not have the expected columns")
            for row in reader:
                try:
                    values = [literal(row[c], kind) for c, kind in columns.items()]
                    rows.append("(" + ", ".join(values) + ")")
                except (ValueError, TypeError, AttributeError):
                    bad += 1
        if bad:
            failures.append((name, "wrong type", bad))
        batch[name] = rows
    return batch, failures


class Loader:
    """Runs the load.  `run` takes a SQL statement and returns its rows."""

    def __init__(self, run, catalog):
        self.run = run
        self.catalog = catalog

    def silver(self, name):
        return f"{self.catalog}.{TABLES[name].schema}.{name}"

    def staged(self, name):
        return f"{self.catalog}.{STAGING}.{name}"

    def audit(self, name):
        return f"{self.catalog}.{AUDIT}.{name}"

    def prepare(self):
        schemas = sorted({table.schema for table in TABLES.values()} | {STAGING, AUDIT})
        for schema in schemas:
            self.run(f"CREATE SCHEMA IF NOT EXISTS {self.catalog}.{schema}")
        for name, table in TABLES.items():
            columns = ", ".join(f"{c} {kind}" for c, kind in table.columns.items())
            self.run(f"CREATE TABLE IF NOT EXISTS {self.silver(name)} ({columns})")
            self.run(f"CREATE TABLE IF NOT EXISTS {self.staged(name)} ({columns})")
        self.run(
            f"CREATE TABLE IF NOT EXISTS {self.audit('batch_events')} "
            "(batch_id STRING, status STRING, recorded_at TIMESTAMP)"
        )
        self.run(
            f"CREATE TABLE IF NOT EXISTS {self.audit('batch_failures')} "
            "(batch_id STRING, table_name STRING, failure STRING, "
            "row_count BIGINT, recorded_at TIMESTAMP)"
        )

    def record(self, batch_id, status):
        self.run(
            f"INSERT INTO {self.audit('batch_events')} "
            f"VALUES ({literal(batch_id, 'STRING')}, '{status}', current_timestamp())"
        )

    def statuses(self, batch_id):
        rows = self.run(
            f"SELECT status FROM {self.audit('batch_events')} "
            f"WHERE batch_id = {literal(batch_id, 'STRING')}"
        )
        return {row[0] for row in rows}

    def clear(self):
        for name in TABLES:
            self.run(f"TRUNCATE TABLE {self.silver(name)}")
        self.run(f"TRUNCATE TABLE {self.audit('batch_events')}")
        self.run(f"TRUNCATE TABLE {self.audit('batch_failures')}")

    def stage(self, batch):
        for name, rows in batch.items():
            self.run(f"TRUNCATE TABLE {self.staged(name)}")
            for start in range(0, len(rows), ROWS_PER_INSERT):
                values = ",\n".join(rows[start : start + ROWS_PER_INSERT])
                self.run(f"INSERT INTO {self.staged(name)} VALUES {values}")

    def check(self, name):
        """Return the failures for one staged table."""
        table = TABLES[name]
        key = ", ".join(table.key)
        missing = " OR ".join(f"{column} IS NULL" for column in table.required)
        matches = " AND ".join(f"s.{column} = t.{column}" for column in table.key)
        rows = self.run(
            f"""
            SELECT 'missing required value' AS failure, COUNT(*) AS row_count
            FROM {self.staged(name)} WHERE {missing}
            UNION ALL
            SELECT 'duplicate key in batch', COALESCE(SUM(copies - 1), 0)
            FROM (SELECT COUNT(*) AS copies FROM {self.staged(name)} GROUP BY {key}) AS k
            UNION ALL
            SELECT 'key already in silver', COUNT(*)
            FROM {self.staged(name)} AS s
            WHERE EXISTS (SELECT 1 FROM {self.silver(name)} AS t WHERE {matches})
            """
        )
        return [(name, failure, count) for failure, count in rows if count]

    def quarantine(self, batch_id, failures):
        values = ", ".join(
            f"({literal(batch_id, 'STRING')}, '{name}', '{failure}', {count}, current_timestamp())"
            for name, failure, count in failures
        )
        self.run(f"INSERT INTO {self.audit('batch_failures')} VALUES {values}")
        self.record(batch_id, "quarantined")

    def publish(self, batch_id, names):
        # Recorded first, so that an interrupted load is visible afterward.
        self.record(batch_id, "publishing")
        for name in names:
            columns = ", ".join(TABLES[name].columns)
            self.run(f"INSERT INTO {self.silver(name)} SELECT {columns} FROM {self.staged(name)}")
        self.record(batch_id, "published")

    def load(self, folder, replace=False, bypass_checks=False):
        """Load a batch.  Return its failures, which are empty on success."""
        batch_id = folder.resolve().name
        batch, failures = read_batch(folder)
        if failures and bypass_checks:
            raise BatchError("Rows of the wrong type cannot be loaded")
        self.prepare()
        if replace:
            self.clear()
        statuses = self.statuses(batch_id)
        if "published" in statuses:
            raise AlreadyLoadedError(f"Batch {batch_id} is already loaded")
        if "publishing" in statuses:
            raise BatchError(
                f"An earlier load of {batch_id} was interrupted.  "
                "Rebuild development with: load.py data/season --replace"
            )

        self.stage(batch)
        if not bypass_checks:
            for name in batch:
                failures += self.check(name)
            if failures:
                self.quarantine(batch_id, failures)
                return failures
        self.publish(batch_id, batch)
        return []


def connect():
    from databricks import sql

    settings = {}
    for argument, variable in (
        ("server_hostname", "DBT_DATABRICKS_HOST"),
        ("http_path", "DBT_DATABRICKS_HTTP_PATH"),
        ("access_token", "DBT_DATABRICKS_TOKEN"),
    ):
        if not os.environ.get(variable):
            raise BatchError(f"{variable} is not set.  Run: source .env")
        settings[argument] = os.environ[variable]
    return sql.connect(**settings)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--target", choices=CATALOGS, default="dev")
    parser.add_argument(
        "--replace",
        action="store_true",
        help="empty every silver table first (development only)",
    )
    parser.add_argument(
        "--bypass-checks",
        action="store_true",
        help="load without checks, to demonstrate the dbt tests (development only)",
    )
    args = parser.parse_args()
    if args.target != "dev" and (args.replace or args.bypass_checks):
        parser.error("--replace and --bypass-checks are for development only")

    try:
        with connect() as connection, connection.cursor() as cursor:

            def run(statement):
                cursor.execute(statement)
                return cursor.fetchall() if cursor.description else []

            loader = Loader(run, CATALOGS[args.target])
            print(f"Loading {args.folder} into {loader.catalog} ...")
            failures = loader.load(args.folder, args.replace, args.bypass_checks)
    except AlreadyLoadedError as error:
        print(error)
        sys.exit(ALREADY_LOADED)
    except BatchError as error:
        sys.exit(str(error))

    if failures:
        print("QUARANTINED: silver was not changed.", file=sys.stderr)
        for name, failure, count in failures:
            print(f"  {name}: {failure} ({count} rows)", file=sys.stderr)
        sys.exit(QUARANTINED)
    print("Published to silver.")


if __name__ == "__main__":
    main()
