"""Confirm that every gold model meets the project standard.

Run `dbt parse` first.  This reads the manifest it writes.

    python ci/check_gold_models.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "dbt" / "target" / "manifest.json"
DECISIONS = ROOT / "docs" / "decisions"
KEY_TESTS = {"unique", "unique_combination_of_columns"}


def problems(model, tests, decisions=DECISIONS):
    """Return everything that keeps one model from meeting the standard."""
    found = []
    first_line = model["raw_code"].lstrip().splitlines()[0]
    if not first_line.startswith("-- Grain: one row per "):
        found.append("the first line does not state the grain")
    if not model["config"].get("meta", {}).get("owner"):
        found.append("it has no owner")
    if not model["description"]:
        found.append("it has no description")
    undescribed = [name for name, col in model["columns"].items() if not col["description"]]
    if undescribed:
        found.append(f"no description for {', '.join(undescribed)}")

    enforced = {
        test["test_metadata"]["name"]
        for test in tests
        if test.get("test_metadata") and test["config"]["severity"].lower() == "error"
    }
    if not enforced & KEY_TESTS:
        found.append("no test enforces its key")

    kind = model["config"]["materialized"]
    if kind != "view" and not (decisions / f"{model['name']}.md").exists():
        found.append(f"it is stored as {kind} without a record in docs/decisions")
    return found


def main():
    if not MANIFEST.exists():
        sys.exit("No manifest found.  Run dbt parse first.")
    nodes = json.loads(MANIFEST.read_text())["nodes"].values()
    models = [node for node in nodes if node["resource_type"] == "model"]
    tests = [node for node in nodes if node["resource_type"] == "test"]

    failed = False
    for model in sorted(models, key=lambda node: node["name"]):
        own_tests = [test for test in tests if test.get("attached_node") == model["unique_id"]]
        found = problems(model, own_tests)
        failed = failed or bool(found)
        print(f"{'FAIL' if found else 'PASS'}  {model['name']}")
        for problem in found:
            print(f"      {problem}")
    if failed:
        sys.exit("Some gold models do not meet the standard.")


if __name__ == "__main__":
    main()
