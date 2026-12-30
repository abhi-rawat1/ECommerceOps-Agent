"""AWS Athena QueryBackend (queries Glue Iceberg v2 Silver/Gold tables on S3)."""
from __future__ import annotations

import os
import time
from typing import Any

from .base import QueryBackend, QueryResult, validate_read_only_sql


class AthenaQueryBackend(QueryBackend):
    backend_name = "athena"

    def __init__(
        self,
        database: str | None = None,
        workgroup: str | None = None,
        output_location: str | None = None,
        region_name: str | None = None,
    ) -> None:
        self.database = database or os.environ.get("ATHENA_DATABASE", "gold")
        self.workgroup = workgroup or os.environ.get("ATHENA_WORKGROUP", "ecommerce-aws-dev-agent-wg")
        self.output_location = output_location or os.environ.get("ATHENA_OUTPUT_LOCATION", "")
        self.region_name = region_name or os.environ.get("AWS_REGION", "us-east-1")

    def _client(self) -> Any:
        import boto3

        return boto3.client("athena", region_name=self.region_name)

    def execute_query(self, sql: str, max_rows: int = 500, timeout_seconds: int = 30) -> QueryResult:
        safe_sql = validate_read_only_sql(sql)
        client = self._client()
        kwargs: dict[str, Any] = {
            "QueryString": safe_sql,
            "QueryExecutionContext": {"Database": self.database},
            "WorkGroup": self.workgroup,
        }
        if self.output_location:
            kwargs["ResultConfiguration"] = {"OutputLocation": self.output_location}

        exec_id = client.start_query_execution(**kwargs)["QueryExecutionId"]
        deadline = time.monotonic() + timeout_seconds
        while True:
            state_info = client.get_query_execution(QueryExecutionId=exec_id)["QueryExecution"]["Status"]
            state = state_info["State"]
            if state == "SUCCEEDED":
                break
            if state in {"FAILED", "CANCELLED"}:
                raise RuntimeError(f"Athena query {exec_id} {state}: {state_info.get('StateChangeReason')}")
            if time.monotonic() > deadline:
                client.stop_query_execution(QueryExecutionId=exec_id)
                raise TimeoutError(f"Athena query {exec_id} exceeded {timeout_seconds}s")
            time.sleep(0.5)

        res = client.get_query_results(QueryExecutionId=exec_id, MaxResults=min(max_rows + 1, 1000))
        result_rows = res["ResultSet"]["Rows"]
        if not result_rows:
            return QueryResult(backend=self.backend_name, rows=[], row_count=0, columns=[], query_id=exec_id)

        headers = [col.get("VarCharValue", "") for col in result_rows[0]["Data"]]
        rows = [
            {headers[i]: cell.get("VarCharValue") for i, cell in enumerate(r["Data"])}
            for r in result_rows[1 : max_rows + 1]
        ]
        return QueryResult(backend=self.backend_name, rows=rows, row_count=len(rows), columns=headers, query_id=exec_id)

    def fetch_table_schema(self, schema: str | None = None) -> dict[str, dict[str, str]]:
        target_db = schema or self.database
        qr = self.execute_query(
            f"SELECT table_name, column_name, data_type FROM information_schema.columns "
            f"WHERE table_schema = '{target_db}' ORDER BY table_name, ordinal_position",
            max_rows=1000,
        )
        out: dict[str, dict[str, str]] = {}
        for row in qr.rows:
            out.setdefault(row["table_name"], {})[row["column_name"]] = row["data_type"]
        return out

    def health_check(self) -> bool:
        return self.execute_query("SELECT 1 AS ok", max_rows=1).row_count == 1
