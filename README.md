# Governed Gold Layer

This project provides one set of governed metrics for a sports and entertainment organization.  Ticketing, partnerships, basketball operations and corporate reporting all read from the same definitions, so that the same number is not reported differently by each department.  The gold layer runs on Databricks and is built with dbt.

All data in this project is synthetic.  No real team, player, customer, sponsor or vendor data is used.

## Current status

This is the starter release.  It contains the dbt project: source declarations, seven gold views, data tests and the metrics glossary.  It does not yet create the silver tables, and the glossary is not yet published as Databricks metric views.  The project therefore requires the silver tables listed in `dbt/models/staging/_sources.yml` before it can be run.

## Design

Every gold model is a view.  A view stores no rows, so it cannot fall out of step with silver, and it is the least expensive object to change.  A model becomes a table only when it is measurably too slow to query, and incremental only when it is measurably too slow to build.

Databricks does not enforce primary, foreign or unique keys.  Each model therefore states its grain in the first line, and a test verifies it on every build.  A grain failure stops the build.  An unmatched key produces a warning, and the row is assigned to an unknown member with the key `-1`.

| Gold view | Grain |
| --- | --- |
| `gold_game` | One row per game |
| `gold_team` | One row per team |
| `gold_ticket_sale` | One row per seat per ticket transaction |
| `gold_sponsorship_delivery` | One row per contracted asset per game |
| `gold_player` | One row per player |
| `gold_possession` | One row per possession |
| `gold_shot` | One row per shot attempt |

Metrics are defined in `dbt/glossary/metrics.yml` and nowhere else.  Each entry remains marked `verified: false` until its owner approves the definition.

## Layout

```
dbt/
  dbt_project.yml      view default, persisted descriptions, thresholds
  profiles.yml         dev and prod targets, no secrets
  packages.yml         dbt_utils
  models/staging/      silver tables declared as sources
  models/marts/        one folder per department, one file per gold view
  glossary/            metric definitions
  macros/              reusable tests that compare more than one model
  seeds/               player identifier crosswalk
```

## Running the project

A Databricks workspace with Unity Catalog and a SQL warehouse is required.  The development target uses the catalog `dev_governed` and the production target uses `governed`.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env      # add the host, warehouse path and token
source .env

cd dbt
dbt deps  --profiles-dir .
dbt build --profiles-dir .
```

Use `dbt build` and not `dbt run`.  The build command runs each test immediately after its model, so a failure stops the models that depend on it.
