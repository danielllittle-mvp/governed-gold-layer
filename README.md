# Governed Gold Layer

This project provides one set of governed metrics for a sports and entertainment organization.  Ticketing, partnerships, basketball operations and corporate reporting all read from the same definitions, so that the same number is not reported differently by each department.  The gold layer runs on Databricks and is built with dbt.

All data in this project is synthetic.  No real team, player, customer, sponsor or vendor data is used.

## Current status

The project generates synthetic data, checks it, loads it into silver and builds seven tested gold views.  Eleven metrics are published from the glossary as Databricks metric views, and a check confirms that they match it.  A small web application explains why two departments report different ticket revenue.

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

Metrics are defined in `dbt/glossary/metrics.yml` and nowhere else.  Each entry remains marked `verified: false` until its owner approves the definition, and an unverified metric cannot be published to production.

## Layout

```
generator/             synthetic data, including batches with planted defects
loader/                batch checks, quarantine and silver load
semantic/              publishes and checks the metric views
dags/                  Airflow workflow
ci/                    checks gold models against the project standard
tests/                 Python unit tests
docs/decisions/        architecture decision records
app/service/           Python service that reads the metric views
app/web/               React interface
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
cd ..

python semantic/metric_views.py publish
python semantic/metric_views.py check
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

## Semantic layer

The metric views are generated from `dbt/glossary/metrics.yml`, so a definition is changed in one place and reaches every consumer.  The available metric views are `metrics_ticket_sale`, `metrics_sponsorship_delivery`, `metrics_possession`, `metrics_shot` and `metrics_game_revenue`.

```sql
-- The same metric answers two departments, by sale date and by game date.
select date_trunc('month', sale_date) as month, measure(net_ticket_revenue)
from dev_governed.analytics.metrics_ticket_sale
group by all
order by month;
```

Ratios are stored as a numerator and a denominator, so they remain correct at any level of detail.  `total_game_revenue` combines two departments.  Each part is totaled per game before the parts are joined, so no revenue is counted twice.

The `check` command calculates every metric directly from the gold views and compares it with the published result, for each game and in total.  It fails when a published view has been edited by hand, or when the glossary has changed and has not been published.

## Scheduled workflow

An Airflow workflow, `governed_gold_layer`, runs the same commands in order: generate a batch, load it, build and test gold, publish the metrics, and check them.  It is scheduled daily at 06:00 UTC and is paused until it is turned on.

| Result of the load | What the workflow does |
| --- | --- |
| Published | Continues to the build |
| Already in silver | Skips the load, and still tests gold and the metrics |
| Quarantined | Stops without another attempt, because the data itself is wrong |
| Any other failure | Tries once more after two minutes, then stops |

Airflow and dbt require different package versions, so Airflow is installed in its own environment.  `GOLD_PYTHON` tells the workflow where to find the project environment.

```bash
conda create -y -n airflow python=3.12
conda activate airflow
pip install -r dags/requirements.txt --constraint \
  "https://raw.githubusercontent.com/apache/airflow/constraints-3.4.1/constraints-3.12.txt"

source .env
export GOLD_PYTHON="$(conda run -n governed-gold which python)"
export AIRFLOW_HOME="$PWD/.airflow"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
airflow db migrate

# Run the workflow once, from start to finish.
airflow dags test governed_gold_layer
airflow dags test governed_gold_layer --conf '{"batch": "duplicate_tickets"}'
```

On an Intel Mac, change `libcst` to 1.8.6 in the constraints file, because 1.9.0 has no prebuilt package for that platform.  On macOS, also set `OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES` and `no_proxy='*'` before starting Airflow.  The command `airflow standalone` starts the web interface and the schedule.

## Reconciliation application

The application begins with the box office figure and walks to the corporate figure, one step at a time: fees, taxes, refunds, and the difference between the sale date and the game date.  Each half of the walk is compared with its own published metric, and any unexplained amount is displayed as an error.  Three further pages show a game scorecard, the metric catalog, and the state of the latest load and tests.

The interface contains no metric calculation.  Every figure is read from a metric view.  The Databricks token remains in the Python service and is never sent to the browser.

Node.js 22 or later is required to build the interface.

```bash
cd app/web
npm install
npm run build
cd ../..

source .env
uvicorn --app-dir app/service main:app
```

The application is then available at http://127.0.0.1:8000.  It reads development by default.  Set `APP_TARGET=prod` to read production.

## Continuous integration

Every pull request runs the Python style checks and unit tests, validates the glossary, builds the interface, and confirms that each gold model meets the project standard.  The standard requires a grain statement, an owner, a complete set of descriptions and a test that enforces the key.  A model that is not a view also requires a record in `docs/decisions`.

Two further steps use Databricks and are off by default.  When the repository has a host, each pull request also builds and tests development.  When `DEPLOY_PRODUCTION` is set to `true`, each merge to `main` also builds, tests and publishes production.

```bash
gh variable set DBT_DATABRICKS_HOST --body "your-workspace.cloud.databricks.com"
gh variable set DBT_DATABRICKS_HTTP_PATH --body "/sql/1.0/warehouses/your-warehouse"
gh secret set DBT_DATABRICKS_TOKEN        # prompts for the value
gh variable set DEPLOY_PRODUCTION --body true
```

To run the same checks locally:

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check . && pytest
```
