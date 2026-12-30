"""Databricks SQL Serverless QueryBackend (queries Unity Catalog Iceberg v2 Silver/Gold tables)."""
from __future__ import annotations

import os
from typing import Any

from .base import QueryBackend, QueryResult, validate_read_only_sql


class DatabricksSqlQueryBackend(QueryBackend):
    backend_name = "databricks_sql"

    def __init__(
        self,
        server_hostname: str | None = None,
        http_path: str | None = None,
        access_token: str | None = None,
        catalog: str | None = None,
        schema: str | None = None,
    ) -> None:
        self.server_hostname = server_hostname or os.environ.get("DATABRICKS_HOST", "").replace("https://", "")
        self.http_path = http_path or os.environ.get("DATABRICKS_HTTP_PATH", "")
        self.access_token = access_token or os.environ.get("DATABRICKS_TOKEN", "")
        self.catalog = catalog or os.environ.get("DATABRICKS_CATALOG", "ecommerce_ops_dev")
        self.schema = schema or os.environ.get("DATABRICKS_SCHEMA", "gold")

    def _connect(self) -> Any:
        from databricks import sql as dbsql

        return dbsql.connect(
            server_hostname=self.server_hostname,
            http_path=self.http_path,
            access_token=self.access_token,
            catalog=self.catalog,
            schema=self.schema,
        )

    def execute_query(self, sql: str, max_rows: int = 500, timeout_seconds: int = 30) -> QueryResult:
        safe_sql = validate_read_only_sql(sql)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(safe_sql)
                columns = [desc[0] for desc in (cur.description or [])]
                raw_rows = cur.fetchmany(max_rows)
                rows = [dict(zip(columns, r)) for r in raw_rows]
                query_id = getattr(cur, "query_id", None)
        return QueryResult(backend=self.backend_name, rows=rows, row_count=len(rows), columns=columns, query_id=query_id)

    def fetch_table_schema(self, schema: str | None = None) -> dict[str, dict[str, str]]:
        target_schema = schema or self.schema
        qr = self.execute_query(
            f"SELECT table_name, column_name, data_type FROM {self.catalog}.information_schema.columns "
            f"WHERE table_schema = '{target_schema}' ORDER BY table_name, ordinal_position",
            max_rows=1000,
        )
        out: dict[str, dict[str, str]] = {}
        for row in qr.rows:
            out.setdefault(row["table_name"], {})[row["column_name"]] = row["data_type"]
        return out

    def health_check(self) -> bool:
        return self.execute_query("SELECT 1 AS ok", max_rows=1).row_count == 1
