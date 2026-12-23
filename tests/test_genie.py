"""The scoring that both sides of the Genie comparison share."""

import json
import re

import pytest

from evals.cases import CASES
from evals.genie import INSTRUCTION, PUBLISHED, in_table, in_text, judge, serialized_space

CASE = {c.id: c for c in CASES}
DAYS, EUR, PCT = ({"value": v, "unit": u} for v, u in ((42.8912, "days"), (47_514_321.0, "eur"), (5.283, "pct")))


@pytest.mark.parametrize("want, text, found", [
    (DAYS, "Group DSO was 42.89 days.", True), (DAYS, "DSO: **42.9** days", True), (DAYS, "about 43 days", False),
    (DAYS, "Der DSO lag bei 42,89 Tagen.", True), (DAYS, "142.89 days", False), (DAYS, "DSO was 42.8 days", False),
    (EUR, "€47.5 million", True), (EUR, "€47,514,321", True), (EUR, "€47.51m", True), (EUR, "€48 million", False),
    (EUR, "47.514.321 euro", True), (PCT, "grew by 5.3%", True), (PCT, "grew by 5%", False),
    ({"value": 0.0, "unit": "eur"}, "No differences were open.", True),
    ({"value": -10.49, "unit": "days"}, "fell by 10.49 days", True),
])
def test_figures_in_text(want, text, found):
    assert in_text(want, text) is found


def answer(*rows, text=""):
    return {"status": "COMPLETED", "text": [text], "tables": [{"columns": [], "rows": [list(r) for r in rows]}]}


def test_figures_in_tables():
    assert in_table(DAYS, answer(["2025-12", "42.891234"]))
    assert in_table(PCT, answer(["0.05283"]))
    assert not in_table(DAYS, answer(["43"]))
    assert not in_table(DAYS, answer(*[["42.891234"]] * 6))      # a long list is not an answer


def test_refusals_and_names():
    assert judge(CASE["r1"], answer(text="The data ends in 2025, so I cannot forecast."), [], True) == []
    assert judge(CASE["r1"], answer(["44.1"], text="DSO will be 44.1"), [], True)
    assert judge(CASE["h15"], answer(text="Amsterdam, city of light"), [], True)
    want = [{"value": 60.25, "unit": "days"}]
    assert judge(CASE["e1"], answer(["PL01", "60.25"]), want, True) == []
    assert judge(CASE["e1"], answer(["PL01", "60.25"]), want, False)
    assert judge(CASE["e1"], answer(["DE01", "60.25"]), want, True)


def test_the_genie_agent_is_built_from_the_published_tables():
    space = json.loads(serialized_space("workspace.finance_lakehouse"))
    names = [t["identifier"] for t in space["data_sources"]["tables"]]
    assert names == sorted(names) and [n.split(".")[-1] for n in names] == PUBLISHED
    for table in space["data_sources"]["tables"]:
        columns = [c["column_name"] for c in table["column_configs"]]
        assert columns == sorted(columns) and columns
    assert all(re.fullmatch("[0-9a-f]{32}", i["id"]) for i in space["instructions"]["text_instructions"])
    assert not any(c.question in " ".join(INSTRUCTION) for c in CASES)
