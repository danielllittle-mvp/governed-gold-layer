"""Publish the metrics glossary as Databricks metric views, and check them.

    python semantic/metric_views.py show       print the SQL without running it
    python semantic/metric_views.py publish    create or replace the metric views
    python semantic/metric_views.py check      compare them with the gold views
"""

import argparse
import os
import sys

import yaml

import glossary as glossary_file

CATALOGS = {"dev": "dev_governed", "prod": "governed"}
SCHEMA = "analytics"
TOLERANCE = 1e-6


def metrics_for(glossary, view):
    return [m for m in glossary["metrics"] if m["source"] == view["source"]]


def source(glossary, view, prefix):
    """Return the gold view, joined to one total per game for each component."""
    components = {}
    for metric in metrics_for(glossary, view):
        for part in metric.get("components", []):
            components[part["name"]] = (part, metric["combine_at"])
    if not components:
        return f"{prefix}.{view['source']}"

    columns = [f"base.{dimension}" for dimension in view["dimensions"]]
    joins = []
    for name, (part, grain) in components.items():
        columns.append(f"{name}.{name}")
        joins.append(
            f"LEFT JOIN (SELECT {grain}, {part['expression']} AS {name} "
            f"FROM {prefix}.{part['source']} GROUP BY {grain}) AS {name} "
            f"ON base.{grain} = {name}.{grain}"
        )
    return (
        f"SELECT {', '.join(columns)} FROM {prefix}.{view['source']} AS base "
        + " ".join(joins)
    )


def definition(glossary, view, prefix):
    """Return the metric view definition as a dictionary."""
    return {
        "version": 1.1,
        "comment": "Generated from dbt/glossary/metrics.yml.  Do not edit here.",
        "source": source(glossary, view, prefix),
        "dimensions": [{"name": name, "expr": name} for name in view["dimensions"]],
        "measures": [
            {
                "name": metric["name"],
                "expr": glossary_file.expression(metric),
                "comment": f"{metric['description']}  Owner: {metric['owner']}.",
                "display_name": metric["name"].replace("_", " ").capitalize(),
            }
            for metric in metrics_for(glossary, view)
        ],
    }


def create_statement(glossary, view, prefix):
    body = yaml.safe_dump(definition(glossary, view, prefix), sort_keys=False, width=1000)
    return (
        f"CREATE OR REPLACE VIEW {prefix}.{view['name']}\n"
        f"WITH METRICS LANGUAGE YAML AS $$\n{body}$$"
    )


def check_view(run, glossary, view, prefix):
    """Compare each metric with the same calculation on gold, by game and in total."""
    metrics = metrics_for(glossary, view)
    published = ", ".join(f"MEASURE({m['name']})" for m in metrics)
    expected = ", ".join(glossary_file.expression(m) for m in metrics)
    gold = source(glossary, view, prefix)
    gold = f"({gold})" if gold.startswith("SELECT") else gold

    differences = []
    for level, grain in (("total", "'all games'"), ("game", "game_id")):
        group = "" if level == "total" else " GROUP BY game_id"
        actual_rows = run(f"SELECT {grain}, {published} FROM {prefix}.{view['name']}{group}")
        gold_rows = run(f"SELECT {grain}, {expected} FROM {gold} AS gold{group}")
        actual = {row[0]: row[1:] for row in actual_rows}
        correct = {row[0]: row[1:] for row in gold_rows}
        for key in sorted(actual.keys() | correct.keys()):
            for index, metric in enumerate(metrics):
                left = actual[key][index] if key in actual else None
                right = correct[key][index] if key in correct else None
                same = left == right
                if left is not None and right is not None:
                    same = abs(float(left) - float(right)) <= TOLERANCE
                if not same:
                    differences.append((metric["name"], key, left, right))
    return differences


def connect():
    from databricks import sql

    names = ("DBT_DATABRICKS_HOST", "DBT_DATABRICKS_HTTP_PATH", "DBT_DATABRICKS_TOKEN")
    missing = [name for name in names if not os.environ.get(name)]
    if missing:
        sys.exit(f"{', '.join(missing)} not set.  Run: source .env")
    host, path, token = (os.environ[name] for name in names)
    return sql.connect(server_hostname=host, http_path=path, access_token=token)


def publish(run, glossary, prefix):
    for view in glossary["views"]:
        run(create_statement(glossary, view, prefix))
        names = ", ".join(m["name"] for m in metrics_for(glossary, view))
        print(f"Published {view['name']}: {names}")


def check(run, glossary, prefix):
    """Print the result for each view.  Return True when everything matches."""
    matched = True
    for view in glossary["views"]:
        differences = check_view(run, glossary, view, prefix)
        print(f"{'FAIL' if differences else 'PASS'}  {view['name']}")
        for name, key, actual, expected in differences[:5]:
            print(f"      {name}, {key}: published {actual}, glossary {expected}")
        if len(differences) > 5:
            print(f"      and {len(differences) - 5} more")
        matched = matched and not differences
    return matched


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("show", "publish", "check"))
    parser.add_argument("--target", choices=CATALOGS, default="dev")
    args = parser.parse_args()
    prefix = f"{CATALOGS[args.target]}.{SCHEMA}"

    try:
        glossary = glossary_file.load()
    except glossary_file.GlossaryError as error:
        sys.exit(str(error))

    if args.command == "show":
        for view in glossary["views"]:
            print(create_statement(glossary, view, prefix) + ";\n")
        return

    unverified = [m["name"] for m in glossary["metrics"] if not m["verified"]]
    if args.command == "publish" and args.target == "prod" and unverified:
        sys.exit("Not approved for production: " + ", ".join(unverified))

    with connect() as connection, connection.cursor() as cursor:

        def run(statement):
            cursor.execute(statement)
            return cursor.fetchall() if cursor.description else []

        if args.command == "publish":
            publish(run, glossary, prefix)
        elif not check(run, glossary, prefix):
            sys.exit("The metric views do not match the glossary.  Run: publish")


if __name__ == "__main__":
    main()
