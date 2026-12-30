"""Snowflake adapter for Part B shared core (Snowpark Container Services / external Spark -> Snowflake Iceberg).

Uses:
  - Snowflake-managed Iceberg v2 Tables backed by independent S3 External Volume
  - Apache Kafka for streaming & micro-batch feeds
  - Snowflake Secrets / OpenTelemetry structured emission
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from ecommerce_shared.ports import CatalogAdapter, CloudConfig, SessionProvider, SourceAdapter, TelemetryAdapter

DATA_PLATFORM_ROOT = Path(__file__).resolve().parents[4]
if str(DATA_PLATFORM_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_PLATFORM_ROOT))

from contracts.iceberg_ddl_generator import generate_silver_iceberg_ddl, load_feed_catalog


class SnowflakeIcebergAdapter(SessionProvider, CatalogAdapter, SourceAdapter, TelemetryAdapter):
    def __init__(self, config: CloudConfig) -> None:
        self.config = config

    def get_spark_session(self, app_name: str) -> Any:
        from pyspark.sql import SparkSession

        cat = self.config.catalog_name
        return (
            SparkSession.builder.appName(app_name)
            .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
            .config(f"spark.sql.catalog.{cat}", "org.apache.iceberg.spark.SparkCatalog")
            .config(f"spark.sql.catalog.{cat}.type", "rest")
            .config(f"spark.sql.catalog.{cat}.uri", os.environ["SNOWFLAKE_ICEBERG_REST_URI"])
            .config(f"spark.sql.catalog.{cat}.warehouse", self.config.catalog_name)
            .config(f"spark.sql.catalog.{cat}.credential", os.environ["SNOWFLAKE_ICEBERG_REST_TOKEN"])
            .config("spark.sql.adaptive.enabled", "true")
            .config("spark.sql.adaptive.coalescePartitions.enabled", "true")
            .getOrCreate()
        )

    def qualify_table(self, layer: str, table: str) -> str:
        return f"{self.config.catalog_name}.{layer.upper()}.{table.upper()}"

    def ensure_table(self, spark: Any, feed_name: str, layer: str) -> None:
        import snowflake.connector

        catalog = load_feed_catalog()
        feed = next(f for f in catalog["feeds"] if f["feed_name"] == feed_name)
        ddl = generate_silver_iceberg_ddl(
            feed=feed,
            cloud="snowflake",
            s3_warehouse_uri=self.config.s3_warehouse_uri,
            catalog_prefix=self.config.catalog_name,
            external_volume=self.config.raw["external_volume"],
        )
        conn = snowflake.connector.connect(
            account=os.environ["SNOWFLAKE_ACCOUNT"],
            user=os.environ["SNOWFLAKE_USER"],
            private_key_file=os.environ.get("SNOWFLAKE_PRIVATE_KEY_PATH"),
            warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "ECOMMERCE_INGEST_WH"),
            database=self.config.catalog_name,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(f"CREATE SCHEMA IF NOT EXISTS {self.config.catalog_name}.{layer.upper()}")
                cur.execute(ddl)
        finally:
            conn.close()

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
        topic = streaming_cfg["topics"][feed_name]
        return (
            spark.readStream.format("kafka")
            .option("kafka.bootstrap.servers", bootstrap)
            .option("subscribe", topic)
            .option("startingOffsets", "latest")
            .option("failOnDataLoss", "false")
            .option("kafka.security.protocol", "SASL_SSL")
            .option("kafka.sasl.mechanism", "SCRAM-SHA-256")
            .load()
        )

    def emit_metric(self, name: str, value: float, tags: dict[str, str]) -> None:
        print(json.dumps({"metric": name, "value": float(value), "tags": tags}))

    def get_secret(self, secret_ref: str) -> str:
        env_key = secret_ref.replace(".", "_").replace("-", "_").upper()
        return os.environ[env_key]
