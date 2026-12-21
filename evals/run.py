"""Run the eval set against Databricks and log it to MLflow.

    export DATABRICKS_HOST=... DATABRICKS_HTTP_PATH=...
    python -m evals.run              # all questions
    python -m evals.run w1 w2 r3     # only some

Writes evals/results/<model>.json and .md, plus one MLflow run with a trace per question.
"""

import json
import os
import statistics
import sys
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from agent import tracing
from agent.core import Agent, Answer
from agent.queries import Fact

from .cases import CASES
from .score import Score, score

RESULTS = Path(__file__).parent / "results"
# USD per million tokens (input, output), Databricks list price, checked 2026-12-21.
# Free Edition is not billed; this is what the same calls would cost on a paid workspace.
PRICES = {"databricks-gpt-oss-120b": (0.15, 0.60)}


def expected_facts(case, store) -> list[Fact]:
    facts = []
    for e in case.expect:
        value = next(iter(store.run(e.sql, {})[0].values()))
        if value is None:
            raise RuntimeError(f"{case.id}: the marts give no expected value")
        facts.append(Fact("expected", float(value), e.unit, e.change))
    return facts


def evaluate(agent: Agent, store, cases, log=print) -> list[tuple[Score, Answer]]:
    done = []
    for case in cases:
        expected = expected_facts(case, store)
        try:
            answer = agent.ask(case.question)
            result = score(case, answer, expected)
        except Exception as error:      # one failed call must not end the run
            answer = Answer(case.question, "")
            result = Score(case.id, case.group, False, [f"error: {str(error)[:200]}"])
        done.append((result, answer))
        log(f"{'ok ' if result.passed else 'BAD'} {case.id:4} {answer.seconds:5.1f}s  {case.question}"
            + "".join(f"\n         {p}" for p in result.problems)
            + (f"\n         said: {answer.text}" if not result.passed else ""))
    return done


HELD_OUT = {c.id for c in CASES if c.holdout}


def summarise(done, model: str) -> dict:
    held_out = [s.passed for s, _ in done if s.case in HELD_OUT]
    answered = [(s, a) for s, a in done if s.group != "refuse"]
    refusals = [(s, a) for s, a in done if s.group == "refuse"]
    seconds = sorted(a.seconds for _, a in done)
    tokens_in, tokens_out = (sum(getattr(a, k) for _, a in done) for k in ("input_tokens", "output_tokens"))
    summary = {
        "questions": len(done), "passed": sum(s.passed for s, _ in done),
        "held_out": len(held_out), "held_out_passed": sum(held_out),
        "answerable": len(answered), "answerable_passed": sum(s.passed for s, _ in answered),
        "must_refuse": len(refusals), "must_refuse_passed": sum(s.passed for s, _ in refusals),
        "wrong_refusals": sum(a.refused is not None for s, a in answered if s.group != "trap"),
        "unsupported_causes": sum(any(p.startswith("cause") for p in s.problems) for s, _ in done),
        "figures_only": sum(a.fallback for _, a in done),
        "needed_correction": sum(bool(a.rejected) for _, a in done),
        "errors": sum(any(p.startswith("error") for p in s.problems) for s, _ in done),
        "seconds_median": round(statistics.median(seconds), 2),
        "seconds_p95": round(seconds[max(0, round(0.95 * len(seconds)) - 1)], 2),
        "input_tokens": tokens_in, "output_tokens": tokens_out,
    }
    if model in PRICES:
        price_in, price_out = PRICES[model]
        cost = (tokens_in * price_in + tokens_out * price_out) / 1e6
        summary["usd_per_100_questions"] = round(100 * cost / len(done), 4)
    return summary


def markdown(summary: dict, done, model: str, when: str) -> str:
    groups = defaultdict(list)
    for s, _ in done:
        groups[s.group].append(s.passed)
    rows = [f"| {g} | {sum(p)}/{len(p)} |" for g, p in groups.items()]
    failed = [f"- **{s.case}** {a.question} {'; '.join(s.problems)}" for s, a in done if not s.passed]
    cost = summary.get("usd_per_100_questions")
    return "\n".join([
        f"# Eval results: {model}", "", f"Run {when}, one pass over {summary['questions']} questions.", "",
        "| Group | Passed |", "|---|---|", *rows, f"| **all** | **{summary['passed']}/{summary['questions']}** |",
        f"| of these, held out from tuning | {summary['held_out_passed']}/{summary['held_out']} |", "",
        f"- Median {summary['seconds_median']} s per question, 95th percentile {summary['seconds_p95']} s",
        f"- {summary['input_tokens']:,} input and {summary['output_tokens']:,} output tokens"
        + (f", ${cost} per 100 questions at list price" if cost is not None else ""),
        f"- {summary['needed_correction']} answers corrected by the checks, {summary['figures_only']} fell back to figures only",
        f"- {summary['unsupported_causes']} answers named a cause the data does not show",
        "", "## Failed", "", *(failed or ["None."]), ""])


def main() -> None:
    sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
    from upload_raw import CATALOG, connect

    from agent.models import DatabricksModel, find_model
    from agent.stores import DatabricksStore

    wanted = set(sys.argv[1:])
    cases = [c for c in CASES if not wanted or c.id in wanted]
    client = connect()
    model = os.environ.get("LAKEHOUSE_MODEL") or find_model(client)
    warehouse = os.environ["DATABRICKS_HTTP_PATH"].rstrip("/").split("/")[-1]
    schema = f"{CATALOG}.{os.environ.get('LAKEHOUSE_SCHEMA', 'finance_lakehouse')}"
    store = DatabricksStore(client, warehouse, schema)

    experiment = f"/Users/{client.current_user.me().user_name}/finance-lakehouse-agent"
    try:
        tracing.enable("databricks", experiment, client)
        import mlflow
        run = mlflow.start_run(run_name=f"eval {model}")
        print(f"MLflow experiment: {experiment}")
    except Exception as error:          # results matter more than their logging
        tracing._mlflow, mlflow, run = None, None, None
        print(f"MLflow is off: {str(error)[:300]}")

    done = evaluate(Agent(DatabricksModel(client, model), store), store, cases)
    summary = summarise(done, model)
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    name = model + ("" if not wanted else "-partial")
    RESULTS.mkdir(exist_ok=True)
    report = RESULTS / f"{name}.md"
    report.write_text(markdown(summary, done, model, when))
    details = RESULTS / f"{name}.json"
    details.write_text(json.dumps({"model": model, "when": when, "summary": summary, "cases": [
        {**asdict(s), "question": a.question, "answer": a.text, "calls": a.calls, "refused": a.refused,
         "rejected": a.rejected, "seconds": round(a.seconds, 2), "input_tokens": a.input_tokens,
         "output_tokens": a.output_tokens} for s, a in done]}, indent=2, ensure_ascii=False) + "\n")

    if run:
        try:
            mlflow.log_param("model", model)
            mlflow.log_metrics({k: float(v) for k, v in summary.items()})
            mlflow.log_artifact(str(report))
            mlflow.log_artifact(str(details))
            mlflow.flush_trace_async_logging()
            mlflow.end_run()
            print("Logged to MLflow.")
        except Exception as error:
            print(f"MLflow logging failed: {str(error)[:300]}")
    print("\n" + report.read_text())
    print(f"EVAL DONE: {summary['passed']}/{summary['questions']} passed")


if __name__ == "__main__":
    main()
