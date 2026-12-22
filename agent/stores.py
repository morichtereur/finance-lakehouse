"""Where the queries run. Both stores take the same SQL and bound parameters."""

import re
import time


class DuckDBStore:
    def __init__(self, path: str, schema: str = "finance_lakehouse"):
        import duckdb
        self._con, self.schema = duckdb.connect(path, read_only=True), schema

    def run(self, sql: str, params: dict[str, str]) -> list[dict]:
        cursor = self._con.execute(re.sub(r":(\w+)", r"$\1", sql.format(schema=self.schema)), params)
        names = [d[0] for d in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]


class DatabricksStore:
    def __init__(self, client, warehouse_id: str, schema: str = "workspace.finance_lakehouse"):
        self._w, self._warehouse, self.schema = client, warehouse_id, schema

    def run(self, sql: str, params: dict[str, str]) -> list[dict]:
        from databricks.sdk.service.sql import StatementParameterListItem, StatementState
        api = self._w.statement_execution
        r = api.execute_statement(
            statement=sql.format(schema=self.schema), warehouse_id=self._warehouse,
            parameters=[StatementParameterListItem(name=k, value=v) for k, v in params.items()])
        while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(1)
            r = api.get_statement(r.statement_id)
        if r.status.state != StatementState.SUCCEEDED:
            raise RuntimeError(f"query failed: {r.status.error}")
        columns = r.manifest.schema.columns
        text = {c.name for c in columns if c.name in ("entity", "month", "item")}
        rows = (r.result.data_array or []) if r.result else []
        return [{c.name: v if v is None or c.name in text else float(v)
                 for c, v in zip(columns, row)} for row in rows]
