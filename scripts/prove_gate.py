"""Show on Databricks that a bad load is not published.

Works in its own schemas (finance_lakehouse_gatetest*), never in the real ones:
1. load good files and build: must pass and publish
2. load again with one customer invoice missing and build: must fail
3. check that the AR tie caught it and that no published table changed
4. drop the test schemas

    export DATABRICKS_HOST=... DATABRICKS_HTTP_PATH=... DBT_PROFILES_DIR=.
    python scripts/prove_gate.py
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from databricks.sdk.service.sql import StatementState

sys.path.insert(0, str(Path(__file__).parent))
from upload_raw import CATALOG, connect, raw_files, upload  # noqa: E402

ROOT = Path(__file__).parent.parent
SCHEMA = "finance_lakehouse_gatetest"
TABLES = ["pnl_monthly", "working_capital_monthly", "dso_definitions", "naive_consolidation",
          "ic_open_items", "ic_status_monthly", "ic_elimination_monthly"]
CAUGHT_BY = "assert_ar_subledger_ties_to_gl"


def query(w, sql: str) -> list[list[str]]:
    warehouse = os.environ["DATABRICKS_HTTP_PATH"].rstrip("/").split("/")[-1]
    r = w.statement_execution.execute_statement(statement=sql, warehouse_id=warehouse)
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(2)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        sys.exit(f"Query failed: {sql}\n{r.status.error}")
    return (r.result.data_array or []) if r.result else []


def build() -> tuple[int, dict[str, str]]:
    results = ROOT / "target" / "run_results.json"
    results.unlink(missing_ok=True)
    code = subprocess.run(
        [sys.executable, "-m", "dbt.cli.main", "build", "--target", "databricks"],
        cwd=ROOT, env={**os.environ, "LAKEHOUSE_SCHEMA": SCHEMA}).returncode
    if not results.exists():
        sys.exit("dbt stopped before it ran anything.")
    rows = json.loads(results.read_text())["results"]
    return code, {r["unique_id"].split(".")[2]: r["status"] for r in rows}


def published(w) -> dict[str, str]:
    """Last write to each published table, plus the last build that passed."""
    state = {t: str(query(w, f"describe history `{CATALOG}`.`{SCHEMA}`.`{t}` limit 1")[0][:2])
             for t in TABLES}      # Delta version and timestamp
    state["build_id"] = query(
        w, f"select build_id from `{CATALOG}`.`{SCHEMA}_audit`.release_gate")[0][0]
    return state


def main() -> None:
    w = connect()
    good = raw_files()
    lines = good["ar_invoices.csv"].splitlines(keepends=True)
    bad = {**good, "ar_invoices.csv": b"".join(lines[:1] + lines[2:])}

    print("\n== 1/3 Good files: this build must pass")
    upload(w, SCHEMA, good)
    code, _ = build()
    if code != 0:
        sys.exit("The good build failed, so this proves nothing.")
    before = published(w)

    print("\n== 2/3 One customer invoice missing: this build must fail")
    upload(w, SCHEMA, bad)
    code, status = build()

    print("\n== 3/3 Result")
    checks = {
        "bad build failed": code != 0,
        f"caught by {CAUGHT_BY}": status.get(CAUGHT_BY) == "fail",
        "publishing was skipped": all(status.get(t) == "skipped" for t in TABLES),
        "published tables unchanged": published(w) == before,
    }
    for name, ok in checks.items():
        print(f"{'ok ' if ok else 'BAD'} {name}")
    if not all(checks.values()):
        sys.exit(f"GATE NOT PROVEN. Test schemas kept for inspection: {SCHEMA}*")

    for suffix in ("", "_audit", "_staging", "_raw"):
        query(w, f"drop schema if exists `{CATALOG}`.`{SCHEMA}{suffix}` cascade")
    print("GATE PROVEN on Databricks. Test schemas removed.")


if __name__ == "__main__":
    main()
