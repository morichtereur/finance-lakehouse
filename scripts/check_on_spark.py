"""Run the compiled Databricks SQL on local open-source Spark.

This catches dialect errors and different figures without a warehouse. It is
not a Databricks run: read_files() exists only on Databricks, so it is swapped
for Spark's CSV reader, tables become cached views, and Delta, Unity Catalog and
the volume are not exercised.

    dbt compile --target databricks --no-introspect --no-populate-cache
    python scripts/check_on_spark.py            # needs requirements-spark.txt
"""

import json
import re
import sys
from pathlib import Path

from pyspark.sql import SparkSession

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from agent.queries import QUERIES  # noqa: E402

SAMPLE = {"entity": "GROUP", "metric": "dso", "month": "2025-09",
          "from_month": "2025-06", "to_month": "2025-09"}
TARGET = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "target"
READ_FILES = re.compile(r"read_files\(\s*'[^']*/([^/']+\.csv)'.*?\n\)", re.S)


def main() -> int:
    manifest = json.loads((TARGET / "manifest.json").read_text())
    if manifest["metadata"]["adapter_type"] != "databricks":
        sys.exit("The manifest is not from --target databricks. Compile that target first.")
    nodes = manifest["nodes"]
    relations = {n["relation_name"]: n["name"] for n in nodes.values() if n.get("relation_name")}

    spark = (SparkSession.builder.master("local[4]").appName("parity")
             .config("spark.sql.ansi.enabled", "true")      # Databricks SQL default
             .config("spark.sql.shuffle.partitions", "4")
             .config("spark.ui.showConsoleProgress", "false")
             .config("spark.ui.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")

    def csv_view(path: Path) -> str:
        view = "csv_" + path.stem.lower()
        spark.read.csv(str(path), header=True).createOrReplaceTempView(view)
        return view

    def portable(sql: str) -> str:
        for relation, name in relations.items():
            sql = sql.replace(relation, name)
        return READ_FILES.sub(lambda m: csv_view(ROOT / "data" / "raw" / m[1]), sql)

    seed = spark.read.csv(str(ROOT / "seeds" / "expected_figures.csv"), header=True)
    seed.selectExpr("mart", "entity", "month", "metric", "cast(value as double) as value") \
        .createOrReplaceTempView("expected_figures")

    models = {k: n for k, n in nodes.items() if n["resource_type"] == "model"}
    built: set[str] = set()
    while len(built) < len(models):
        ready = [k for k, n in models.items() if k not in built and all(
            d in built or d.startswith("seed.") for d in n["depends_on"]["nodes"])]
        for key in ready:
            frame = spark.sql(portable(models[key]["compiled_code"])).cache()
            frame.count()
            frame.createOrReplaceTempView(models[key]["name"])
            built.add(key)

    failed = 0
    tests = [n for n in nodes.values() if n["resource_type"] == "test"]
    for node in tests:
        rows = spark.sql(portable(node["compiled_code"])).count()
        if rows:
            failed += 1
            print(f"FAIL {node['name']}: {rows} rows")
    for query in QUERIES.values():
        sql = query.sql.replace("{schema}.", "")
        rows = spark.sql(sql, args={k: SAMPLE[k] for k in query.params}).collect()
        if not rows or any(rows[0][c.name] is None for c in query.columns):
            failed += 1
            print(f"FAIL agent query {query.name}")
    figures = spark.table("expected_figures").count()
    baseline_test = next(n for n in tests if n["name"] == "assert_figures_match_baseline")
    gap_sql = re.sub(r"where a\.mart is null.*", "", portable(baseline_test["compiled_code"]), flags=re.S)
    gap = spark.sql(gap_sql).selectExpr("max(abs(actual_value - expected_value))").first()[0]
    print(f"Spark {spark.version}: {len(built)} models built, "
          f"{len(tests) + len(QUERIES) - failed}"
          f"/{len(tests) + len(QUERIES)} checks passed ({len(tests)} tests, {len(QUERIES)} agent queries), "
          f"{figures} baseline figures compared, largest difference {gap:.7f}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
