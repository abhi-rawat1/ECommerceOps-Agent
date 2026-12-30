"""Pluggable QueryBackend abstractions & read-only SQL guardrails for Silver/Gold serving."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

_FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|MERGE|GRANT|REVOKE|COPY|CALL|EXECUTE)\b",
    re.IGNORECASE,
)


def validate_read_only_sql(sql: str) -> str:
    """Reject empty, multi-statement, or mutating SQL before hitting any warehouse."""
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise ValueError("SQL query must not be empty.")
    if ";" in cleaned:
        raise ValueError("Multiple SQL statements are forbidden in QueryBackend.")
    first_token = cleaned.split(None, 1)[0].upper()
    if first_token not in {"SELECT", "WITH", "SHOW", "DESCRIBE"}:
        raise ValueError(f"Only read-only SELECT/WITH queries are allowed (got {first_token}).")
    match = _FORBIDDEN_KEYWORDS.search(cleaned)
    if match:
        raise ValueError(f"Forbidden SQL keyword detected: {match.group(1)}")
    return cleaned


@dataclass(frozen=True)
class QueryResult:
    backend: str
    rows: list[dict[str, Any]]
    row_count: int
    columns: list[str]
    query_id: str | None = None


class QueryBackend(ABC):
    """Unified read-only interface for ECommerceOps-Agent & any future agentic app."""

    backend_name: str

    @abstractmethod
    def execute_query(self, sql: str, max_rows: int = 500, timeout_seconds: int = 30) -> QueryResult:
        """Execute a validated read-only SQL query and return normalized rows."""

    @abstractmethod
    def fetch_table_schema(self, schema: str | None = None) -> dict[str, dict[str, str]]:
        """Inspect available Silver/Gold tables and column types for Text-to-SQL grounding."""

    @abstractmethod
    def health_check(self) -> bool:
        """Verify connectivity to the configured serving backend."""
