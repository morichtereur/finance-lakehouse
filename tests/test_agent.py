"""The agent with a scripted model, so every guarantee is tested without one."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from agent import checks                                             # noqa: E402
from agent.core import PLAN, WRITE, Agent                            # noqa: E402
from agent.models import Reply                                       # noqa: E402
from agent.periods import between, quarter_in                                    # noqa: E402
from agent.queries import QUERIES, BadCall, Fact, OutsideData, apply_quarter, check_call   # noqa: E402
from agent.stores import DuckDBStore                                 # noqa: E402


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    folder = tmp_path_factory.mktemp("agent")
    env = {**os.environ, "DBT_PROFILES_DIR": str(ROOT), "DUCKDB_PATH": str(folder / "l.duckdb"),
           "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    env.pop("RAW_PATH", None)
    subprocess.run([sys.executable, "-m", "dbt.cli.main", "build", "--target", "duckdb",
                    "--target-path", str(folder / "target")],
                   cwd=ROOT, env=env, check=True, capture_output=True)
    return DuckDBStore(str(folder / "l.duckdb"))


class Scripted:
    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def complete(self, system, user, max_tokens=0):
        self.seen.append((system, user))
        reply = self.replies.pop(0)
        return Reply(reply if isinstance(reply, str) else json.dumps(reply), 10, 5)


def plan(name, **params):
    return {"action": "query", "calls": [{"name": name, "params": params}]}


Q3 = {"from_month": "2025-06", "to_month": "2025-09"}
SAMPLE = {"entity": "GROUP", "metric": "dso", "month": "2025-09", **Q3}


@pytest.mark.parametrize("name", QUERIES)
def test_every_query_runs_and_gives_facts(store, name):
    query = QUERIES[name]
    params = check_call(name, {k: SAMPLE[k] for k in query.params})
    rows = store.run(query.sql, params)
    assert rows and set(c.name for c in query.columns) <= set(rows[0])


def test_ccc_drivers_add_up_exactly(store):
    for entity in ("GROUP", "DE01", "NL01", "PL01"):
        r = store.run(QUERIES["ccc_drivers"].sql, {"entity": entity, **Q3})[0]
        assert r["ccc_change"] == pytest.approx(r["dso_effect"] + r["dio_effect"] + r["dpo_effect"])


def test_answer_takes_its_figures_from_the_query(store):
    model = Scripted(plan("kpi_change", entity="GROUP", metric="dso", **Q3),
                     {"answer": "GROUP DSO fell from {F1} in June 2025 to {F2} in September 2025 ({F3})."})
    a = Agent(model, store).ask("How did DSO change in Q3?")
    assert a.text == ("GROUP DSO fell from 41.18 days in June 2025 to 39.70 days in "
                      "September 2025 (−1.48 days). Compared: June 2025 with September 2025.")
    assert not a.rejected and (a.input_tokens, a.output_tokens) == (20, 10)


BAD_DRAFTS = {
    "typed figure": "DSO fell to 39.70 days, a change of {F3}.",
    "invented figure": "DSO was {F2}, roughly 5% better.",
    "figure in words": "DSO was {F2}, about two days better.",
    "unknown placeholder": "DSO was {F9}.",
    "wrong direction": "DSO rose by {F3}.",
    "period not queried": "DSO was {F2} in December 2025.",
    "no figure at all": "DSO improved.",
    "invented cause": "DSO fell by {F3}, which indicates a shorter collection period.",
    "order of the results": "The first entity after GROUP fell by {F3}.",
}


@pytest.mark.parametrize("case", BAD_DRAFTS)
def test_bad_wording_is_caught_and_corrected(store, case):
    good = {"answer": "DSO fell to {F2} ({F3})."}
    model = Scripted(plan("kpi_change", entity="GROUP", metric="dso", **Q3), {"answer": BAD_DRAFTS[case]}, good)
    a = Agent(model, store).ask("How did DSO change in Q3?")
    assert a.wording == "DSO fell to 39.70 days (−1.48 days)."
    assert a.rejected and "rejected" in model.seen[-1][1]


def test_sign_moves_into_the_verb_only_when_they_agree():
    facts = {"F1": Fact("change", -10.1, "days", True), "F2": Fact("change", 3.12, "days", True)}
    months = between("2025-08", "2025-09")
    text = checks.fill("The cycle fell by {F1}, while DSO rose sharply by {F2} and DIO added {F2}. DSO rose {F2}.", facts)
    assert text == ("The cycle fell by 10.10 days, while DSO rose sharply by 3.12 days and DIO added +3.12 days. "
                    "DSO rose 3.12 days.")
    assert checks.check_answer(text, facts, months) == []
    assert checks.check_answer("The cycle rose by 10.10 days.", facts, months)
    assert checks.check_answer("The cycle was 10.10 days.", facts, months)


def test_window_names_are_not_quantities():
    facts = {"F1": Fact("revenue", 1.9, "pct", True)}
    assert checks.check_draft("Trailing three-month revenue changed by {F1}.", facts, set()) == []
    assert checks.check_draft("It took three days, {F1}.", facts, set())
    months = between("2025-07", "2025-12")
    assert checks.check_draft("In the second half of 2025, over six months, all three rose by {F1}.", facts, months) == []
    assert checks.check_draft("It halved, about half, {F1}.", facts, months)
    assert checks.check_draft(checks.tidy("Trailing three\u2011month revenue: {F1}."), facts, months) == []


def test_wording_that_never_passes_falls_back_to_figures(store):
    bad = {"answer": "DSO is 12.3 days."}
    a = Agent(Scripted(plan("kpi_value", entity="GROUP", metric="dso", month="2025-09"), bad, bad, bad),
              store).ask("DSO in September?")
    assert a.fallback and "12.3" not in a.text and "39.70 days" in a.text


@pytest.mark.parametrize("name, params, error", [
    ("drop_table", {}, BadCall),
    ("kpi_value", {"entity": "GROUP", "metric": "dso"}, BadCall),
    ("kpi_value", {"entity": "DE01' or 1=1 --", "metric": "dso", "month": "2025-09"}, BadCall),
    ("kpi_value", {"entity": "GROUP", "metric": "headcount", "month": "2025-09"}, BadCall),
    ("kpi_value", {"entity": "GROUP", "metric": "dso", "month": "2026-03"}, OutsideData),
    ("dso_drivers", {"from_month": "2025-09", "to_month": "2025-06"}, BadCall),
])
def test_calls_outside_the_catalogue_are_refused(name, params, error):
    with pytest.raises(error):
        check_call(name, params)


def test_refusals_use_fixed_text_and_run_no_query():
    class NoStore:
        def run(self, *_):
            raise AssertionError("a refusal must not query")
    for reply, reason in [({"action": "refuse", "reason": "forecast"}, "forecast"),
                          (plan("kpi_value", entity="GROUP", metric="dso", month="2026-03"), "outside_data")]:
        a = Agent(Scripted(reply), NoStore()).ask("DSO next year?")
        assert a.refused == reason and a.text.startswith("I can't answer that.")
    a = Agent(Scripted("SELECT * FROM customers", "DROP TABLE x"), NoStore()).ask("Write SQL")
    assert a.refused == "failed"


def test_kpi_without_a_value_is_refused_not_guessed(store):
    a = Agent(Scripted(plan("kpi_value", entity="GROUP", metric="dso", month="2024-01")), store).ask("DSO Jan 2024?")
    assert a.refused == "outside_data"


def test_the_model_never_sees_sql():
    assert not any(word in PLAN + WRITE for word in ("select ", "from {schema}", "working_capital_monthly"))


def test_final_check_works_on_its_own():
    facts, months = {"F1": Fact("DSO", 39.7, "days")}, between("2025-06", "2025-09")
    assert checks.check_answer("DSO was 39.70 days in Q3 2025.", facts, months) == []
    assert checks.check_answer("DSO was 139.70 days.", facts, months)
    assert checks.check_answer("DSO was 39.71 days.", facts, months)
    assert checks.check_answer("DSO was 39.70 days in 2024.", facts, months) == ["2024"]


@pytest.mark.parametrize("question, months", [
    ("Why did DSO move in Q3?", ("2025-06", "2025-07", "2025-09")),
    ("Krakow's cash conversion cycle in q3 2025?", ("2025-06", "2025-07", "2025-09")),
    ("Opex of NL01 in the first quarter of 2024?", ("2023-12", "2024-01", "2024-03")),
    ("DSO change from Q2 to Q3?", None),
    ("DSO in Q3 against a year earlier?", None),
    ("DSO in Q3 2025 against 2024?", None),
    ("DSO from July to September in Q3?", None),
    ("How did DSO move in September?", None),
])
def test_one_named_quarter_has_fixed_months(question, months):
    assert quarter_in(question) == months


def test_code_overrules_the_months_the_model_chose(store):
    """The one miss in the published eval: July with September for Q3."""
    model = Scripted(plan("ccc_drivers", entity="PL01", from_month="2025-07", to_month="2025-09"),
                     {"answer": "The cycle rose by {F3}. The largest effect was DPO with {F6}."})
    a = Agent(model, store).ask("What was behind the move in Krakow's cash conversion cycle in Q3 2025?")
    assert a.calls[0]["params"] == {"entity": "PL01", **Q3}
    assert "Compared: June 2025 with September 2025." in a.text
    assert a.rejected == ["months: set to 2025-06 and 2025-09"]


def test_a_quarter_total_covers_its_three_months():
    wrong = {"entity": "DE01", "from_month": "2025-06", "to_month": "2025-09"}
    fixed = apply_quarter("pnl_summary", wrong, quarter_in("Revenue of DE01 in Q3 2025?"))
    assert (fixed["from_month"], fixed["to_month"]) == ("2025-07", "2025-09")


def test_a_change_in_the_first_quarter_of_the_data_is_refused(store):
    """It needs December 2023, which the books don't hold."""
    model = Scripted(plan("kpi_change", entity="GROUP", metric="dso", from_month="2024-01", to_month="2024-03"))
    assert Agent(model, store).ask("How did DSO change in Q1 2024?").refused == "outside_data"


def test_open_intercompany_items_name_companies_and_cause(store):
    """Hamburg's March invoice, booked by Krakow in April."""
    model = Scripted(plan("ic_open_items", month="2025-03"),
                     {"answer": "{F1} was open. The largest item was DE01 to PL01 with {F2}, booked late by the buyer."})
    a = Agent(model, store).ask("Which intercompany differences were open in March 2025?")
    assert not a.rejected and "DE01 to PL01" in a.text
    assert "cause: booked late" in a.facts["F2"].label
    assert a.facts["F1"].value == a.facts["F2"].value > 10_000


def test_nothing_open_is_an_answer_not_a_refusal(store):
    model = Scripted(plan("ic_open_items", month="2025-01"), {"answer": "Nothing was open: {F1}."})
    a = Agent(model, store).ask("Open intercompany differences in January 2025?")
    assert a.refused is None and a.facts["F1"].value == 0


def test_elimination_leads_to_the_reported_group_revenue(store):
    year = {"from_month": "2025-01", "to_month": "2025-12"}
    e = store.run(QUERIES["ic_elimination"].sql, year)[0]
    revenue = store.run(QUERIES["pnl_summary"].sql, {"entity": "GROUP", **year})[0]["revenue"]
    assert e["before_amount"] - e["eliminated"] == pytest.approx(e["after_amount"]) == pytest.approx(revenue)
