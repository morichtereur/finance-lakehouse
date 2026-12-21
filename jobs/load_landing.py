"""Job task 1: copy the raw CSVs from the deployed bundle into the volume.

Arguments: source folder, catalog, schema, fault ("none" or "missing_invoice").
Checks every file by size after copying, so a partial copy stops the job.
"""

import shutil
import sys
from pathlib import Path


def copy_files(source: Path, target: Path, fault: str) -> list[str]:
    files = sorted(source.glob("*.csv"))
    if not files:
        raise RuntimeError(f"no CSV files in {source}")
    for path in files:
        shutil.copyfile(path, target / path.name)
        if (target / path.name).stat().st_size != path.stat().st_size:
            raise RuntimeError(f"{path.name} did not arrive complete")
    if fault == "missing_invoice":
        lines = (source / "ar_invoices.csv").read_text().splitlines(keepends=True)
        (target / "ar_invoices.csv").write_text("".join(lines[:1] + lines[2:]))
    return [p.name for p in files]


def main(argv: list[str]) -> None:
    source, catalog, schema, fault = argv
    if fault not in ("none", "missing_invoice"):
        raise ValueError(f"unknown fault: {fault}")
    if fault != "none" and not schema.endswith("_dev"):
        raise ValueError("faults may only be injected into a _dev schema")

    from pyspark.sql import SparkSession

    spark = SparkSession.builder.getOrCreate()
    spark.sql(f"create schema if not exists `{catalog}`.`{schema}_raw`")
    spark.sql(f"create volume if not exists `{catalog}`.`{schema}_raw`.landing")
    names = copy_files(Path(source), Path(f"/Volumes/{catalog}/{schema}_raw/landing"), fault)
    print(f"{len(names)} files loaded, fault: {fault}")


if __name__ == "__main__":
    main(sys.argv[1:])
