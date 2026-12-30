"""Ports (abstract interfaces) for the Part B shared-core medallion pipeline.

Business transforms in `transforms.py` depend strictly on these interfaces
and NEVER import boto3, dbutils, or snowflake SDKs directly.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CloudConfig:
    cloud: str
    env: str
    catalog_name: str
    catalog_type: str
    s3_bucket: str
    s3_warehouse_uri: str
    s3_landing_uri: str
    s3_checkpoint_uri: str
    s3_quarantine_uri: str
    raw: dict[str, Any]


class SessionProvider(ABC):
    @abstractmethod
    def get_spark_session(self, app_name: str) -> Any:
        """Create a SparkSession configured for Iceberg v2 and the cloud catalog."""


class CatalogAdapter(ABC):
    @abstractmethod
    def qualify_table(self, layer: str, table: str) -> str:
        """Return fully qualified catalog table name (e.g. glue_catalog.silver.fact_orders)."""

    @abstractmethod
    def ensure_table(self, spark: Any, feed_name: str, layer: str) -> None:
        """Idempotently ensure namespace and Iceberg v2 table exist."""


class SourceAdapter(ABC):
    @abstractmethod
    def read_batch(self, spark: Any, feed_name: str, since_ts: str | None = None) -> Any:
        """Read batch Parquet/JSON drops from S3 landing."""

    @abstractmethod
    def read_stream(self, spark: Any, feed_name: str) -> Any:
        """Read streaming/micro-batch events from cloud broker (MSK/Kinesis on AWS; Kafka elsewhere)."""


class TelemetryAdapter(ABC):
    @abstractmethod
    def emit_metric(self, name: str, value: float, tags: dict[str, str]) -> None:
        """Emit freshness, volume, DQ rate, or compaction metrics."""

    @abstractmethod
    def get_secret(self, secret_ref: str) -> str:
        """Retrieve secret from cloud secret store (never hardcoded)."""
