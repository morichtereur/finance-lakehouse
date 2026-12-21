"""Create the landing volume (first run only) and upload the raw CSVs to it.

Uses the Databricks SDK that dbt-databricks already installs, so no separate
CLI is needed. Signs in through the browser; no token is stored in the repo.

    export DATABRICKS_HOST=dbc-....cloud.databricks.com
    python scripts/upload_raw.py
"""

import io
import os
import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.catalog import VolumeType

RAW = Path(__file__).parent.parent / "data" / "raw"
CATALOG = os.environ.get("DATABRICKS_CATALOG", "workspace")


def connect() -> WorkspaceClient:
    host = os.environ.get("DATABRICKS_HOST")
    if not host:
        sys.exit("Set DATABRICKS_HOST first.")
    token = os.environ.get("DATABRICKS_TOKEN")
    if token:
        return WorkspaceClient(host=host, token=token)
    return WorkspaceClient(host=host, auth_type="external-browser")


def raw_files() -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(RAW.glob("*.csv"))}


def upload(w: WorkspaceClient, schema: str, files: dict[str, bytes]) -> str:
    """Upload to <schema>_raw.landing and check every file by size."""
    raw_schema = f"{schema}_raw"
    try:
        w.schemas.get(f"{CATALOG}.{raw_schema}")
    except NotFound:
        w.schemas.create(name=raw_schema, catalog_name=CATALOG)
    try:
        w.volumes.read(f"{CATALOG}.{raw_schema}.landing")
    except NotFound:
        w.volumes.create(catalog_name=CATALOG, schema_name=raw_schema, name="landing",
                         volume_type=VolumeType.MANAGED)

    target = f"/Volumes/{CATALOG}/{raw_schema}/landing"
    for name, content in files.items():
        w.files.upload(f"{target}/{name}", io.BytesIO(content), overwrite=True)
    remote = {e.name: e.file_size for e in w.files.list_directory_contents(target)}
    for name, content in files.items():
        if remote.get(name) != len(content):
            sys.exit(f"{name} did not arrive complete.")
        print(f"ok  {name} {len(content):,} bytes")
    print(f"{len(files)} files in {target}")
    return target


if __name__ == "__main__":
    upload(connect(), os.environ.get("LAKEHOUSE_SCHEMA", "finance_lakehouse"), raw_files())
