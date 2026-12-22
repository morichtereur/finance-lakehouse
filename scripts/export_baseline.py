"""Write seeds/expected_figures.csv from a built DuckDB file.

The committed baseline came from the original finance-data-foundation project
(morichtereur.github.io, commit d26ffdc), not from this repo, so it is an
independent reference. Re-export only when the figures are meant to change.

    python scripts/export_baseline.py path/to/fdf.duckdb [schema]
"""

import csv
import sys
from pathlib import Path

import duckdb

OUT = Path(__file__).parent.parent / "seeds" / "expected_figures.csv"

WIDE = {
    "fct_working_capital_monthly": ("entity", [
        "revenue_eur", "cogs_eur", "ar_end_eur", "ap_end_eur", "inv_end_eur",
        "dso", "dio", "dpo", "ccc"]),
    "fct_dso_definitions": ("'GROUP'", [
        "revenue_eur", "ar_end_eur", "dso_ending_balance",
        "dso_rolling_quarter", "dso_countback"]),
    "fct_naive_consolidation": ("'GROUP'", [
        "naive_revenue", "governed_revenue_eur", "overstatement_eur"]),
}


def main() -> None:
    db = sys.argv[1]
    schema = sys.argv[2] if len(sys.argv) > 2 else "main"
    parts = [f"select 'fct_pnl_monthly', entity, month, line, amount_eur from {schema}.fct_pnl_monthly"]
    for mart, (entity, metrics) in WIDE.items():
        parts += [f"select '{mart}', {entity}, month, '{m}', {m} from {schema}.{mart}" for m in metrics]
    con = duckdb.connect(db, read_only=True)
    rows = con.execute(" union all ".join(parts) + " order by 1, 2, 3, 4").fetchall()
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["mart", "entity", "month", "metric", "value"])
        w.writerows([*r[:4], "" if r[4] is None else f"{r[4]:.6f}"] for r in rows)
    print(f"{len(rows)} figures written to {OUT}")


if __name__ == "__main__":
    main()
