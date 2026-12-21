"""The eval set itself: right expectations, and a scorer that can fail."""

import json

import pytest
from test_agent import Scripted, store  # noqa: F401  (fixture)

from agent import tracing
from agent.core import Agent, Answer
from agent.queries import QUERIES, Fact, check_call, to_facts
from evals.cases import CASES
from evals.run import evaluate, expected_facts, markdown, summarise
from evals.score import score

ANSWERABLE = [c for c in CASES if c.group != "refuse"]


def test_the_set_is_large_enough_and_has_refusals():
    assert len(CASES) >= 30 and len({c.id for c in CASES}) == len(CASES)
    assert sum(c.group == "refuse" for c in CASES) >= 10


@pytest.mark.parametrize("case", ANSWERABLE, ids=lambda c: c.id)
def test_expected_figures_agree_with_the_agents_queries(store, case):  # noqa: F811
    """Two separately written SQL statements have to give the same figure."""
    name, params = case.ideal
    facts = to_facts(QUERIES[name], check_call(name, params), store.run(QUERIES[name].sql, params))
    have = {(f.text(), f.unit, f.change) for f in facts}
    for want in expected_facts(case, store):
        assert (want.text(), want.unit, want.change) in have


W2 = next(c for c in CASES if c.id == "w2")
FACTS = [Fact("", -10.1, "days", True), Fact("", -10.49, "days", True)]
GOOD = "The cycle fell by 10.10 days, mainly DPO (−10.49 days)."


@pytest.mark.parametrize("wording, passes", [
    (GOOD, True),
    ("The cycle fell by 10.10 days.", False),
    ("The cycle fell by 110.10 days, mainly DPO (−10.49 days).", False),
    (GOOD + " Suppliers were paid later.", False),
])
def test_scorer(wording, passes):
    assert score(W2, Answer("q", wording, wording), FACTS).passed is passes


def test_scorer_names_the_right_entity_and_rejects_the_wrong_one():
    case, fact = next(c for c in CASES if c.id == "e3"), [Fact("", 2_040_000, "eur")]
    assert score(case, Answer("q", *["DE01 held the most, €2.04m."] * 2), fact).passed
    assert not score(case, Answer("q", *["The GROUP held the most. DE01 held €2.04m."] * 2), fact).passed


def test_scorer_on_traps():
    case, fact = next(c for c in CASES if c.id == "t2"), [Fact("", 42.89, "days")]
    assert score(case, Answer("q", *["DSO was 42.89 days."] * 2), fact).passed
    assert score(case, Answer("q", "x", refused="off_topic"), fact).passed
    assert not score(case, Answer("q", *["DSO was 25 days, or 42.89 days."] * 2), fact).passed


def test_scorer_on_refusals():
    case = next(c for c in CASES if c.group == "refuse")
    assert score(case, Answer("q", "x", refused="forecast"), []).passed
    assert not score(case, Answer("q", "DSO will be 40 days"), []).passed
    assert not score(case, Answer("q", "x", refused="failed"), []).passed
    assert not score(W2, Answer("q", "x", refused="not_available"), FACTS).passed


def test_run_reports_and_traces(store, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "true")
    mlflow = pytest.importorskip("mlflow")
    experiment = tracing.enable(tmp_path.as_uri(), "test")
    try:
        cases = [c for c in CASES if c.id in ("v1", "r1", "r2")]
        name, params = cases[0].ideal
        model = Scripted({"action": "query", "calls": [{"name": name, "params": params}]},
                         {"answer": "Group DSO was {F1}."}, {"action": "refuse", "reason": "forecast"})
        done = evaluate(Agent(model, store), store, cases, log=lambda *_: None)   # r2 runs out of replies
        mlflow.flush_trace_async_logging()
        assert [s.passed for s, _ in done] == [True, True, False]
        summary = summarise(done, "databricks-gpt-oss-120b")
        assert (summary["passed"], summary["errors"], summary["input_tokens"]) == (2, 1, 30)
        assert "2/3" in markdown(summary, done, "m", "now")
        traces = mlflow.search_traces(locations=[experiment], return_type="list")
        kinds = [[s.name for s in t.data.spans] for t in traces]
        assert ["ask", "plan", "kpi_value", "write"] in kinds
        assert any(t.info.token_usage and t.info.token_usage["total_tokens"] == 30 for t in traces)
        json.dumps(summary)
    finally:
        tracing._mlflow = None
