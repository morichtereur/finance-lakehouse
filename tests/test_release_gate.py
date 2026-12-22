"""A bad build must not reach the published tables.

Each case starts from a good build, breaks one thing, rebuilds, and checks
three points: the build fails, the intended test is the one that caught it,
and the published tables still hold the figures of the good build.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).parent.parent
PUBLISHED = ["pnl_monthly", "working_capital_monthly", "dso_definitions", "naive_consolidation",
             "ic_open_items", "ic_status_monthly", "ic_elimination_monthly"]


def dbt_build(project: Path) -> tuple[int, dict]:
    env = {**os.environ, "DBT_PROFILES_DIR": str(project), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    env.pop("RAW_PATH", None)
    env.pop("DUCKDB_PATH", None)
    proc = subprocess.run(
        [sys.executable, "-m", "dbt.cli.main", "build", "--target", "duckdb"],
        cwd=project, env=env, capture_output=True, text=True,
    )
    results = json.loads((project / "target" / "run_results.json").read_text())
    status = {r["unique_id"].split(".")[2]: r["status"] for r in results["results"]}
    assert status, proc.stdout
    return proc.returncode, status


def snapshot(project: Path) -> dict:
    con = duckdb.connect(str(project / "lakehouse.duckdb"), read_only=True)
    try:
        out = {t: con.execute(f"select * from finance_lakehouse.{t} order by all").fetchall()
               for t in PUBLISHED}
        out["build_id"] = con.execute(
            "select build_id from finance_lakehouse_audit.release_gate").fetchall()
        return out
    finally:
        con.close()


@pytest.fixture(scope="module")
def good_build(tmp_path_factory):
    project = tmp_path_factory.mktemp("good") / "p"
    shutil.copytree(ROOT, project, ignore=shutil.ignore_patterns(
        "target", "logs", "*.duckdb*", ".venv", ".git", "__pycache__"))
    code, status = dbt_build(project)
    assert code == 0, status
    return project


def edit(path: Path, change) -> None:
    lines = path.read_text().splitlines()
    new = change(lines)
    assert new != lines, "the fault was not injected"
    path.write_text("\n".join(new) + "\n")


def drop_line(n):
    return lambda lines: lines[:n] + lines[n + 1:]


def replace_in_line(n, old, new):
    def change(lines):
        assert old in lines[n], lines[n]
        return lines[:n] + [lines[n].replace(old, new, 1)] + lines[n + 1:]
    return change


def replace_everywhere(old, new):
    return lambda lines: [line.replace(old, new) for line in lines]


FAULTS = {
    "missing customer invoice": (
        "data/raw/ar_invoices.csv", drop_line(1), "assert_ar_subledger_ties_to_gl"),
    "missing vendor invoice": (
        "data/raw/ap_invoices.csv", drop_line(1), "assert_ap_subledger_ties_to_gl"),
    "wrong inventory count": (
        "data/raw/inventory_snapshots.csv", replace_in_line(1, "1456047.49", "1456147.49"),
        "assert_inventory_snapshot_ties_to_gl"),
    "one-sided posting": (
        "data/raw/gl_NL01.csv", replace_in_line(1, "700000.00", "700001.00"),
        "assert_journals_balance"),
    "deduplication removed": (
        "models/staging/stg_gl_lines.sql",
        replace_everywhere("select distinct * from unioned", "select * from unioned"),
        "assert_gl_line_unique"),
    "changed KPI definition": (
        "models/marts/fct_working_capital_monthly.sql",
        replace_everywhere("m.month_idx - 11", "m.month_idx - 0"),
        "assert_figures_match_baseline"),
    "buyer never booked an intercompany invoice": (       # the last invoice of December 2025
        "data/raw/ic_postings.csv", lambda lines: lines[:-2], "assert_ic_open_within_tolerance"),
    "intercompany invoice booked against the wrong partner": (
        "data/raw/ic_postings.csv",
        lambda lines: lines[:-2] + [x.replace(",PLN,NL01,", ",PLN,DE01,") for x in lines[-2:]],
        "assert_ic_open_within_tolerance"),
    "tolerance tightened below what is open": (
        "dbt_project.yml", replace_everywhere("ic_tolerance_pct: 0.5", "ic_tolerance_pct: 0.01"),
        "assert_ic_open_within_tolerance"),
}


@pytest.mark.parametrize("name", FAULTS)
def test_fault_is_caught_and_not_published(good_build, tmp_path, name):
    file, change, expected_test = FAULTS[name]
    project = tmp_path / "p"
    shutil.copytree(good_build, project)
    before = snapshot(project)

    edit(project / file, change)
    code, status = dbt_build(project)

    assert code != 0
    assert status[expected_test] == "fail"
    assert status["release_gate"] == "skipped"
    assert all(status[t] == "skipped" for t in PUBLISHED)
    assert snapshot(project) == before


def test_good_rebuild_is_published(good_build, tmp_path):
    project = tmp_path / "p"
    shutil.copytree(good_build, project)
    before = snapshot(project)
    code, status = dbt_build(project)
    after = snapshot(project)
    assert code == 0
    assert after["build_id"] != before["build_id"]
    # Parallel sums of doubles can differ in the last bits between two runs, so
    # an identical rebuild is identical to a tolerance, not bit for bit.
    for table in PUBLISHED:
        assert len(after[table]) == len(before[table])
        for new, old in zip(after[table], before[table]):
            assert new == pytest.approx(old, abs=0.005)
