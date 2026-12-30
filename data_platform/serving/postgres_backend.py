"""PostgreSQL QueryBackend (default backend reusing ECommerceOps-Agent OLTP/cache DB)."""
from __future__ import annotations

import os
from typing import Any

from .base import QueryBackend, QueryResult, validate_read_only_sql


class PostgresQueryBackend(QueryBackend):
    backend_name = "postgres"

    def __init__(self, postgres_url: str | None = None, schema: str | None = None) -> None:
        self.postgres_url = postgres_url or os.environ.get("POSTGRES_URL", "")
        self.schema = schema or os.environ.get("DB_SCHEMA", "ecommerce")
        self._engine: Any = None

    def _get_engine(self) -> Any:
        if self._engine is None:
            if not self.postgres_url:
                raise RuntimeError("POSTGRES_URL must be set for PostgresQueryBackend.")
            from sqlalchemy import create_engine

            self._engine = create_engine(
                self.postgres_url,
                connect_args={"options": f"-csearch_path={self.schema}"},
                pool_pre_ping=True,
                future=True,
            )
        return self._engine

    def execute_query(self, sql: str, max_rows: int = 500, timeout_seconds: int = 30) -> QueryResult:
        from sqlalchemy import text

        safe_sql = validate_read_only_sql(sql)
        with self._get_engine().connect() as conn:
            conn.execute(text(f"SET LOCAL statement_timeout = {int(timeout_seconds * 1000)}"))
            result = conn.execute(text(safe_sql))
            columns = list(result.keys())
            rows = [dict(row._mapping) for row in result.fetchmany(max_rows)]
        return QueryResult(backend=self.backend_name, rows=rows, row_count=len(rows), columns=columns)

    def fetch_table_schema(self, schema: str | None = None) -> dict[str, dict[str, str]]:
        from sqlalchemy import text

        target_schema = schema or self.schema
        out: dict[str, dict[str, str]] = {}
        with self._get_engine().connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT table_name, column_name, data_type "
                    "FROM information_schema.columns "
                    "WHERE table_schema = :schema ORDER BY table_name, ordinal_position"
                ),
                {"schema": target_schema},
            )
            for table_name, col_name, data_type in rows:
                out.setdefault(table_name, {})[col_name] = data_type
        return out

    def health_check(self) -> bool:
        from sqlalchemy import text

        with self._get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
