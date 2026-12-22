# finance-lakehouse

[![tests](https://github.com/morichtereur/finance-lakehouse/actions/workflows/ci.yml/badge.svg)](https://github.com/morichtereur/finance-lakehouse/actions/workflows/ci.yml)

A finance data pipeline on Databricks in which bad data cannot reach the reports, and an agent that answers questions about it without writing SQL or figures.

All data is synthetic. No client data.

## Problem

Three entities export their ledgers differently. Hamburg uses decimal commas, and its March 2025 file was loaded twice. Kraków posts in PLN. Adding the files up overstates 2025 revenue by €24.5m, and nothing crashes. A language model on top would explain the wrong number fluently.

## How it works

```mermaid
flowchart LR
  A[10 raw CSVs] --> B[Unity Catalog volume]
  B --> C[raw<br/>Delta tables]
  C --> D[staging<br/>dates, FX, duplicates]
  D --> E[audit<br/>marts + 65 tests]
  E -->|all pass| F[published marts]
  E -->|any fail| X[publish skipped]
  F --> G[12 fixed queries]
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

## Intercompany

The three companies charge each other for logistics and IT. Every invoice is matched between seller and buyer, and the seller's figure leads.

| Planted in the data | What the pipeline does |
|---|---|
| Hamburg invoices Kraków in March 2025, Kraków books it in April | €14,868 open at the end of March, gone in April |
| Amsterdam's August invoice is booked €120 too low in Hamburg | €120 stays open |
| Kraków converts June at the May rate | reported, never stops a release |
| Test: the buyer never books a December invoice | over the tolerance, nothing is published |

A release stops when a seller and buyer have more than 0.5% of their volume since January open at the latest month end. Elimination takes 2025 revenue from €50.1m to €47.5m, which equals what was invoiced to customers.

## Results

The Databricks and agent rows were measured before the intercompany part was added.

| Check | Result |
|---|---|
| Build on Databricks, 2X-Small warehouse | 70/70, about 45 s |
| 1,272 figures, Databricks vs original DuckDB project | all within 0.005 |
| One of 7,394 invoices removed, on Databricks | build failed, published tables unchanged |
| Agent, first run (`gpt-oss-120b`) | 36/43 |
| Agent, after fixes, on a larger set | 57/58 |
| Agent, latest run on the current code | 56/58 |
| of these, held-out questions | 14/14 |
| Must refuse | 16/16 |
| Median time per question | 2.6 s |
| Cost per 100 questions, list price | $0.04 |
| Bundle deployed from GitHub, job run on Databricks (`dev`) | passed, 2 min 36 s |
| GitHub Actions: DuckDB build, 129 tests, Databricks SQL on Spark | passed |

Expected answers come from separate SQL on the marts. Scoring uses rules, not a second model. Reports: `evals/results/`.

Neither miss in the latest run showed a wrong figure. One answer added "a shorter collection period", a cause the data does not show. The agent now rejects such wording itself, before only the scorer did. One listed the right figure without a sentence, because the model kept repeating the false figure from the question and the checks rejected it three times.

In the run before, the agent compared July with September for Q3 instead of June with September. Code now sets the months whenever a question names one quarter, and that question no longer counts as held-out.

## Limits

- The checks cover figures, periods and directions, not reasoning in words. A word list rejects invented causes. The scorer uses the same list, so a phrase that is missing from it gets past both.
- The model can still pick the wrong query, or the wrong months when the question does not name a single quarter.
- One run per version. The two latest differ by one question, which says little about variation. The held-out questions were written by the same author as the fixes.
- Nine of 58 questions took a minute or more, probably Free Edition rate limiting.
- The four published tables are replaced one after another, not in one transaction.
- Intercompany covers services only: no goods, so no unrealised profit in inventory, and no payments or loans. The tolerance is invented.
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
