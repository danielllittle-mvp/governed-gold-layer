"""Read and validate the metrics glossary."""

from pathlib import Path

import yaml

GLOSSARY = Path(__file__).resolve().parent.parent / "dbt" / "glossary" / "metrics.yml"
REQUIRED = ("name", "description", "owner", "consumers", "source", "additive", "verified")


class GlossaryError(Exception):
    """The glossary is not valid."""


def expression(metric):
    """Return the SQL that calculates a metric from its source.

    A ratio divides two sums.  It is never an average of row-level ratios.
    """
    if "components" in metric:
        parts = (f"COALESCE(SUM({part['name']}), 0)" for part in metric["components"])
        return " + ".join(parts)
    if "expression" in metric:
        return metric["expression"]
    only = f" FILTER (WHERE {metric['filter']})" if "filter" in metric else ""
    return f"try_divide({metric['numerator']}{only}, {metric['denominator']}{only})"


def problems(glossary):
    """Return a list of everything wrong with the glossary."""
    found = []
    names = [item["name"] for item in glossary["views"] + glossary["metrics"]]
    found += [f"{name} is defined twice" for name in sorted(set(names)) if names.count(name) > 1]

    views = {view["source"]: view for view in glossary["views"]}
    for metric in glossary["metrics"]:
        name = metric["name"]
        missing = [field for field in REQUIRED if metric.get(field) in (None, "", [])]
        if missing:
            found.append(f"{name} is missing {', '.join(missing)}")
            continue
        if metric["source"] not in views:
            found.append(f"{name} uses {metric['source']}, which has no view")
            continue
        for date in metric.get("dates", []):
            if date not in views[metric["source"]]["dimensions"]:
                found.append(f"{name} uses {date}, which is not a dimension of its view")

        ratio = "numerator" in metric and "denominator" in metric
        if sum([ratio, "expression" in metric, "components" in metric]) != 1:
            found.append(
                f"{name} needs exactly one of: an expression, "
                "a numerator and denominator, or components"
            )
        if ratio and metric["additive"]:
            found.append(f"{name} is a ratio, so it cannot be additive")
    for view in glossary["views"]:
        if not any(metric.get("source") == view["source"] for metric in glossary["metrics"]):
            found.append(f"{view['name']} has no metrics")
    return found


def load(path=GLOSSARY):
    glossary = yaml.safe_load(path.read_text())
    found = problems(glossary)
    if found:
        raise GlossaryError("The glossary is not valid:\n  " + "\n  ".join(found))
    return glossary
