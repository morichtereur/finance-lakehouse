# finance-lakehouse

[![tests](https://github.com/morichtereur/finance-lakehouse/actions/workflows/ci.yml/badge.svg)](https://github.com/morichtereur/finance-lakehouse/actions/workflows/ci.yml)

A finance data pipeline on Databricks in which bad data cannot reach the reports, and an agent that answers questions about it without writing SQL or figures.

All data is synthetic. No client data.

## Problem

Three entities export their ledgers differently. Hamburg uses decimal commas, and its March 2025 file was loaded twice. Kraków posts in PLN. Adding the files up overstates 2025 revenue by €24.5m, and nothing crashes. A language model on top would explain the wrong number fluently.

## How it works

```mermaid
flowchart LR
  A[9 raw CSVs] --> B[Unity Catalog volume]
  B --> C[raw<br/>Delta tables]
  C --> D[staging<br/>dates, FX, duplicates]
  D --> E[audit<br/>marts + 46 tests]
  E -->|all pass| F[published marts]
  E -->|any fail| X[publish skipped]
  F --> G[10 fixed queries]
  Q[question] --> P[model picks query<br/>and parameters]
  P --> G --> W[model writes text<br/>with placeholders]
  W --> K[code inserts and<br/>checks figures] --> R[answer]
```

- **One dbt project, two engines.** DuckDB runs locally and in CI, Databricks is the target. Differences sit in `macros/engine.sql`.
- **Release gate.** dbt alone would publish a ledger-only mart even if the receivables tie failed. `release_gate` depends on every tested model, so any failure blocks all published tables.
- **Agent.** The model chooses from fixed, parameterised queries. It writes `{F3}`, never a number. Code inserts the query result, then checks every figure, period and direction in the text.

```text
Q: Why did the cash conversion cycle improve in September 2025?
A: The cash conversion cycle fell by 10.10 days. The largest effect was the DPO effect
   of −10.49 days. The data shows where a change came from, not why customers or
   suppliers behaved differently.
```

![Run history of the job on Databricks: load and build both succeeded, 2 min 34 s](docs/databricks-job.png)

## Results

| Check | Result |
|---|---|
| Build on Databricks, 2X-Small warehouse | 70/70, about 45 s |
| 1,272 figures, Databricks vs original DuckDB project | all within 0.005 |
| One of 7,394 invoices removed, on Databricks | build failed, published tables unchanged |
| Agent, first run (`gpt-oss-120b`) | 36/43 |
| Agent, after fixes | 57/58 |
| of these, held-out questions | 14/15 |
| Must refuse | 16/16 |
| Median time per question | 3.8 s |
| Cost per 100 questions, list price | $0.04 |
| Bundle deployed from GitHub, job run on Databricks (`dev`) | passed, 2 min 36 s |
| GitHub Actions: DuckDB build, 112 tests, Databricks SQL on Spark | passed |

Expected answers come from separate SQL on the marts. Scoring uses rules, not a second model. Reports: `evals/results/`.

The miss: for Q3, the agent compared July with September instead of June with September. The figures were real, the period was wrong. Since then, code sets the months whenever a question names one quarter. The agent results above are from before that change, and that question no longer counts as held-out.

## Limits

- The checks cover figures, periods and directions, not reasoning in words. A word list catches invented causes, and unusual phrasing could pass.
- The model can still pick the wrong query, or the wrong months when the question does not name a single quarter.
- One run per eval, so no measure of variation. The held-out questions were written by the same author as the fixes.
- Five of 58 questions took a minute, probably Free Edition rate limiting.
- The four published tables are replaced one after another, not in one transaction.
- The data is small and clean apart from planted faults. Nothing here shows scale.
- Built on Databricks Free Edition: non-commercial use only.

## Run it

Local, no account:

```sh
sh deploy.sh local
```

Databricks (values from the warehouse's "Connection details" tab):

```sh
sh deploy.sh <server hostname> <http path>
export DATABRICKS_HOST=<server hostname> DATABRICKS_HTTP_PATH=<http path> DBT_PROFILES_DIR=.
. .venv/bin/activate
python scripts/prove_gate.py              # break a load, show it is not published
python -m agent "Why did DSO move in Q3?"
python -m evals.run
```

Tests: `python -m pytest tests`. `scripts/check_on_spark.py` runs the Databricks SQL on open-source Spark.

Ported from [finance-data-foundation](https://github.com/morichtereur/morichtereur.github.io/tree/main/finance-data-foundation).

MIT License.
