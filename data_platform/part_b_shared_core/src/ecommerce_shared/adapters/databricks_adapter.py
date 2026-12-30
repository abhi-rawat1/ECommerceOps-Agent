"""Databricks adapter for Part B shared core.

Uses:
  - Unity Catalog (Iceberg v2 tables on independent S3 bucket)
  - Apache Kafka for streaming & micro-batch feeds
  - Databricks Secret Scopes & structured telemetry
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from ecommerce_shared.ports import CatalogAdapter, CloudConfig, SessionProvider, SourceAdapter, TelemetryAdapter

DATA_PLATFORM_ROOT = Path(__file__).resolve().parents[4]
if str(DATA_PLATFORM_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_PLATFORM_ROOT))

from contracts.iceberg_ddl_generator import generate_silver_iceberg_ddl, load_feed_catalog


class DatabricksUcIcebergAdapter(SessionProvider, CatalogAdapter, SourceAdapter, TelemetryAdapter):
    def __init__(self, config: CloudConfig) -> None:
        self.config = config

    def get_spark_session(self, app_name: str) -> Any:
        from pyspark.sql import SparkSession

        return (
            SparkSession.builder.appName(app_name)
            .config("spark.sql.adaptive.enabled", "true")
            .config("spark.sql.adaptive.coalescePartitions.enabled", "true")
            .config("spark.sql.adaptive.skewJoin.enabled", "true")
            .getOrCreate()
        )

    def qualify_table(self, layer: str, table: str) -> str:
        return f"{self.config.catalog_name}.{layer}.{table}"

    def ensure_table(self, spark: Any, feed_name: str, layer: str) -> None:
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {self.config.catalog_name}.{layer}")
        catalog = load_feed_catalog()
        feed = next(f for f in catalog["feeds"] if f["feed_name"] == feed_name)
        if layer == "silver":
            ddl = generate_silver_iceberg_ddl(
                feed=feed,
                cloud="databricks",
                s3_warehouse_uri=self.config.s3_warehouse_uri,
                catalog_prefix=self.config.catalog_name,
            )
            spark.sql(ddl)

    def read_batch(self, spark: Any, feed_name: str, since_ts: str | None = None) -> Any:
        from pyspark.sql import functions as F

        path = f"{self.config.s3_landing_uri}/batch/{feed_name}/"
        df = spark.read.parquet(path)
        if since_ts and "updated_at" in df.columns:
            df = df.filter(F.col("updated_at") >= F.lit(since_ts).cast("timestamp"))
        return df

    def read_stream(self, spark: Any, feed_name: str) -> Any:
        streaming_cfg = self.config.raw["streaming"]
        bootstrap = self.get_secret(streaming_cfg["bootstrap_servers_secret"])
        sasl_jaas = self.get_secret(streaming_cfg["sasl_secret_key"])
        topic = streaming_cfg["topics"][feed_name]
        return (
            spark.readStream.format("kafka")
            .option("kafka.bootstrap.servers", bootstrap)
            .option("subscribe", topic)
            .option("startingOffsets", "latest")
            .option("failOnDataLoss", "false")
            .option("kafka.security.protocol", "SASL_SSL")
            .option("kafka.sasl.mechanism", "SCRAM-SHA-256")
            .option("kafka.sasl.jaas.config", sasl_jaas)
            .load()
        )

    def emit_metric(self, name: str, value: float, tags: dict[str, str]) -> None:
        # Structured JSON log scraped by Databricks cluster logs / OTel collector
        print(json.dumps({"metric": name, "value": float(value), "tags": tags}))

    def get_secret(self, secret_ref: str) -> str:
        from pyspark.dbutils import DBUtils
        from pyspark.sql import SparkSession

        dbutils = DBUtils(SparkSession.getActiveSession())
        scope = self.config.raw["secret_scope"]
        return dbutils.secrets.get(scope=scope, key=secret_ref)
