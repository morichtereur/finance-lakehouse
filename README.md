# finance-lakehouse

[![tests](https://github.com/morichtereur/finance-lakehouse/actions/workflows/ci.yml/badge.svg)](https://github.com/morichtereur/finance-lakehouse/actions/workflows/ci.yml)

A finance data pipeline on Databricks in which bad data cannot reach the reports, and an agent that answers questions about it without writing SQL or figures.

All data is synthetic. No client data.

## Problem

Three entities export their ledgers differently. Hamburg uses decimal commas, and its March 2025 file was loaded twice. Kraków posts in PLN. Adding the files up overstates 2025 revenue by €24.5m, and nothing crashes. Most of it is not the duplicate (€1.8m) but the currency: złoty added as if they were euros (€22.7m). A language model on top would explain the wrong number fluently.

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

| Check | Result |
|---|---|
| Build on Databricks, 2X-Small warehouse | 98/98, 73 s |
| 1,272 figures, Databricks vs original DuckDB project | all within 0.005 |
| One of 7,394 invoices removed, on Databricks | build failed, published tables unchanged |
| Agent, first run (`gpt-oss-120b`) | 36/43 |
| Agent, after fixes, on a larger set | 57/58 |
| Agent, before the intercompany part | 56/58 |
| Agent, latest run, with six intercompany questions | 61/64 |
| of these, held-out questions | 15/16 |
| Must refuse | 16/16 |
| Median time per question | 2.8 s |
| Cost per 100 questions, list price | $0.04 |
| Bundle deployed from GitHub, job run on Databricks (`dev`) | passed, 2 min 36 s |
| GitHub Actions: DuckDB build, 148 tests, Databricks SQL on Spark | passed |

Expected answers come from separate SQL on the marts. Scoring uses rules, not a second model. Reports: `evals/results/`.

None of the three misses showed a wrong figure. Two named the right company but left out its figure. One listed the right figure without a sentence, because the model kept repeating the false figure from the question and the checks rejected it three times.

Earlier runs led to two rules in code: it sets the months whenever a question names one quarter, and it rejects causes the data does not show.

## Compared with Databricks Genie

Genie is Databricks' own tool for questions in plain language. It writes SQL freely. I gave it the same tables, descriptions and business rules, and asked the same 64 questions once. The scoring rules were fixed before the run.

| | This agent | Genie |
|---|---|---|
| By the rules set before the run | 62/64 | 55/64 |
| After reading every answer | 62/64 | 63/64 |
| Median time per question | 2.8 s | 10.5 s |

The rules were too strict for Genie: on seven "why" questions it named the right cause and both values, but not the difference. Its one real miss was a what-if question it should have declined. This agent scores 62 here and 61 above because the shared rules accept an answer without a full sentence.

So this agent does not answer better, although it was tuned on most of these questions. For questions on clean, published tables I would start with Genie. The agent is worth building where every figure has to come from an approved query and be checked before anyone sees it. This test does not show how often that check would matter.

Rules: `evals/genie_rules.md`. What the rules got wrong: `evals/results/genie/reading.md`.

## Limits

- The checks cover figures, periods and directions, not reasoning in words. A word list rejects invented causes. The scorer uses the same list, so a phrase that is missing from it gets past both.
- The model can still pick the wrong query, or the wrong months when the question does not name a single quarter.
- One run per version, so variation is not measured. The held-out questions were written by the same author as the fixes.
- Nine of 64 questions took a minute or more, probably Free Edition rate limiting.
- The seven published tables are replaced one after another, not in one transaction.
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
