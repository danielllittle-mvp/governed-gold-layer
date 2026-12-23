# Governed Gold Layer

This project provides one set of governed metrics for a sports and entertainment organization.  Ticketing, partnerships, basketball operations and corporate reporting all read from the same definitions, so that the same number is not reported differently by each department.  The gold layer runs on Databricks and is built with dbt.

All data in this project is synthetic.  No real team, player, customer, sponsor or vendor data is used.

## Current status

The project generates synthetic data, checks it, loads it into silver and builds seven tested gold views.  The metrics are defined in the glossary but are not yet published as Databricks metric views.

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
generator/             synthetic data, including batches with planted defects
loader/                batch checks, quarantine and silver load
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

Python 3.10 or later is required, and 3.12 is recommended.  A Databricks workspace with Unity Catalog and a SQL warehouse is also required.  The development target uses the catalog `dev_governed` and the production target uses `governed`.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env      # add the host, warehouse path and token
source .env

python generator/generate.py season
python loader/load.py data/season

cd dbt
dbt deps  --profiles-dir .
dbt build --profiles-dir .
```

Use `dbt build` and not `dbt run`.  The build command runs each test immediately after its model, so a failure stops the models that depend on it.

## Loading and quarantine

Each batch is staged and checked before any of it reaches silver.  The loader looks for values of the wrong type, missing values, duplicate keys and keys that silver already holds.  If any table fails, the entire batch is quarantined, the reason is recorded in the `load_audit` schema, and silver is left unchanged.

This control sits ahead of silver because a view shows whatever silver contains.  The dbt tests are a second control for problems that a single table cannot reveal.

| Batch | Planted defect | Expected result |
| --- | --- | --- |
| `season` | None | Published, and all tests pass |
| `duplicate_tickets` | 25 repeated ticket rows | Quarantined by the loader |
| `unmatched_sponsorship` | Two rows for an unknown game | Published, then dbt warns |
| `missing_free_throw` | One point missing from a game | Published, then the dbt build fails |

Two loader options are available in development only.  `--bypass-checks` loads a batch without checks, which shows the dbt tests catching what the loader would have stopped.  `--replace` empties every silver table first, which restores a clean state:

```bash
python loader/load.py data/season --replace
```
