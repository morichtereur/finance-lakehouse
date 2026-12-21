#!/usr/bin/env sh
# Install, upload the raw files and build on Databricks, in one command.
#
#   sh deploy.sh <server hostname> <http path>     Databricks
#   sh deploy.sh local                             DuckDB only, no account
#
# Both values are on the SQL warehouse's "Connection details" tab.
set -eu
cd "$(dirname "$0")"

if [ "${1:-}" != "local" ] && [ $# -ne 2 ]; then
    echo "Usage: sh deploy.sh <server hostname> <http path>   or   sh deploy.sh local" >&2
    exit 2
fi

[ -x .venv/bin/python ] || python3 -m venv .venv
. .venv/bin/activate
echo "Installing packages ..."
python -m pip install -q --disable-pip-version-check -r requirements.txt
export DBT_PROFILES_DIR=.

if [ "$1" = "local" ]; then
    dbt build --target duckdb
    exit 0
fi

host="${1#https://}"
export DATABRICKS_HOST="${host%/}"
export DATABRICKS_HTTP_PATH="$2"

echo "1/3 Uploading raw files (sign in when the browser opens) ..."
python scripts/upload_raw.py
echo "2/3 Checking the connection ..."
dbt debug --target databricks
echo "3/3 Building and testing ..."
dbt build --target databricks
