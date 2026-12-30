"""Non-breaking bridge exposing the pluggable Silver/Gold QueryBackend to ECommerceOps-Agent.

Controlled by env var `QUERY_BACKEND`:
  - postgres (default — existing app behavior)
  - athena
  - databricks_sql
  - snowflake

Transactonal app state (users, approvals, sessions, memories, checkpoints) ALWAYS stays on PostgreSQL.
"""
from __future__ import annotations

from typing import Any

from data_platform.serving import QueryBackend, QueryResult, build_query_backend

_cached_backend: QueryBackend | None = None


def get_query_backend(backend_name: str | None = None) -> QueryBackend:
    global _cached_backend
    if backend_name is not None:
        return build_query_backend(backend_name)
    if _cached_backend is None:
        _cached_backend = build_query_backend()
    return _cached_backend


def execute_lakehouse_read_query(sql: str, max_rows: int = 500, timeout_seconds: int = 30) -> list[dict[str, Any]]:
    result: QueryResult = get_query_backend().execute_query(
        sql=sql, max_rows=max_rows, timeout_seconds=timeout_seconds
    )
    return result.rows


def fetch_lakehouse_schema(schema: str | None = None) -> dict[str, dict[str, str]]:
    return get_query_backend().fetch_table_schema(schema=schema)
