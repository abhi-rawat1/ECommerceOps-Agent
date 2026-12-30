"""Factory selecting the active QueryBackend via `QUERY_BACKEND` env var."""
from __future__ import annotations

import os

from .athena_backend import AthenaQueryBackend
from .base import QueryBackend
from .databricks_sql_backend import DatabricksSqlQueryBackend
from .postgres_backend import PostgresQueryBackend
from .snowflake_backend import SnowflakeQueryBackend

SUPPORTED_BACKENDS = ("postgres", "athena", "databricks_sql", "snowflake")


def build_query_backend(backend_name: str | None = None) -> QueryBackend:
    selected = (backend_name or os.getenv("QUERY_BACKEND", "postgres")).strip().lower()
    if selected == "postgres":
        return PostgresQueryBackend()
    if selected == "athena":
        return AthenaQueryBackend()
    if selected == "databricks_sql":
        return DatabricksSqlQueryBackend()
    if selected == "snowflake":
        return SnowflakeQueryBackend()
    raise ValueError(f"Unsupported QUERY_BACKEND '{selected}'. Choose from {SUPPORTED_BACKENDS}")
