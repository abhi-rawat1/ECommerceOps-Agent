"""Snowflake QueryBackend (queries Snowflake-managed Iceberg v2 Silver/Gold tables)."""
from __future__ import annotations

import os
from typing import Any

from .base import QueryBackend, QueryResult, validate_read_only_sql


class SnowflakeQueryBackend(QueryBackend):
    backend_name = "snowflake"

    def __init__(
        self,
        account: str | None = None,
        user: str | None = None,
        private_key_path: str | None = None,
        warehouse: str | None = None,
        database: str | None = None,
        schema: str | None = None,
        role: str | None = None,
    ) -> None:
        self.account = account or os.environ.get("SNOWFLAKE_ACCOUNT", "")
        self.user = user or os.environ.get("SNOWFLAKE_USER", "")
        self.private_key_path = private_key_path or os.environ.get("SNOWFLAKE_PRIVATE_KEY_PATH", "")
        self.warehouse = warehouse or os.environ.get("SNOWFLAKE_WAREHOUSE", "ECOMMERCE_OPS_DEV_AGENT_RO_WH")
        self.database = database or os.environ.get("SNOWFLAKE_DATABASE", "ECOMMERCE_OPS_DEV")
        self.schema = schema or os.environ.get("SNOWFLAKE_SCHEMA", "GOLD")
        self.role = role or os.environ.get("SNOWFLAKE_ROLE", "ECOMMERCE_OPS_DEV_AGENT_READONLY")

    def _connect(self, timeout_seconds: int) -> Any:
        import snowflake.connector

        kwargs: dict[str, Any] = {
            "account": self.account,
            "user": self.user,
            "warehouse": self.warehouse,
            "database": self.database,
            "schema": self.schema,
            "role": self.role,
            "network_timeout": timeout_seconds,
            "session_parameters": {"STATEMENT_TIMEOUT_IN_SECONDS": timeout_seconds},
        }
        if self.private_key_path:
            kwargs["private_key_file"] = self.private_key_path
        else:
            kwargs["password"] = os.environ.get("SNOWFLAKE_PASSWORD", "")
        return snowflake.connector.connect(**kwargs)

    def execute_query(self, sql: str, max_rows: int = 500, timeout_seconds: int = 30) -> QueryResult:
        safe_sql = validate_read_only_sql(sql)
        conn = self._connect(timeout_seconds)
        try:
            with conn.cursor() as cur:
                cur.execute(safe_sql)
                columns = [desc[0].lower() for desc in (cur.description or [])]
                raw_rows = cur.fetchmany(max_rows)
                rows = [dict(zip(columns, r)) for r in raw_rows]
                query_id = getattr(cur, "sfqid", None)
        finally:
            conn.close()
        return QueryResult(backend=self.backend_name, rows=rows, row_count=len(rows), columns=columns, query_id=query_id)

    def fetch_table_schema(self, schema: str | None = None) -> dict[str, dict[str, str]]:
        target_schema = (schema or self.schema).upper()
        qr = self.execute_query(
            f"SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM {self.database}.INFORMATION_SCHEMA.COLUMNS "
            f"WHERE TABLE_SCHEMA = '{target_schema}' ORDER BY TABLE_NAME, ORDINAL_POSITION",
            max_rows=1000,
        )
        out: dict[str, dict[str, str]] = {}
        for row in qr.rows:
            out.setdefault(row["table_name"].lower(), {})[row["column_name"].lower()] = row["data_type"]
        return out

    def health_check(self) -> bool:
        return self.execute_query("SELECT 1 AS ok", max_rows=1).row_count == 1
