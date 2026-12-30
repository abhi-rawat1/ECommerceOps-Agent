"""AWS adapter for Part B shared core.

Uses:
  - AWS Glue Data Catalog (Iceberg v2)
  - Independent S3 bucket per environment
  - MSK (Kafka) or Kinesis Data Streams for streaming/micro-batch feeds
  - AWS Secrets Manager + CloudWatch metrics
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


class AwsGlueIcebergAdapter(SessionProvider, CatalogAdapter, SourceAdapter, TelemetryAdapter):
    def __init__(self, config: CloudConfig) -> None:
        self.config = config

    def get_spark_session(self, app_name: str) -> Any:
        from pyspark.sql import SparkSession

        cat = self.config.catalog_name
        return (
            SparkSession.builder.appName(app_name)
            .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
            .config(f"spark.sql.catalog.{cat}", "org.apache.iceberg.spark.SparkCatalog")
            .config(f"spark.sql.catalog.{cat}.catalog-impl", "org.apache.iceberg.aws.glue.GlueCatalog")
            .config(f"spark.sql.catalog.{cat}.io-impl", "org.apache.iceberg.aws.s3.S3FileIO")
            .config(f"spark.sql.catalog.{cat}.warehouse", self.config.s3_warehouse_uri)
            .config("spark.sql.adaptive.enabled", "true")
            .config("spark.sql.adaptive.coalescePartitions.enabled", "true")
            .config("spark.sql.adaptive.skewJoin.enabled", "true")
            .getOrCreate()
        )

    def qualify_table(self, layer: str, table: str) -> str:
        return f"{self.config.catalog_name}.{layer}.{table}"

    def ensure_table(self, spark: Any, feed_name: str, layer: str) -> None:
        spark.sql(f"CREATE NAMESPACE IF NOT EXISTS {self.config.catalog_name}.{layer}")
        catalog = load_feed_catalog()
        feed = next(f for f in catalog["feeds"] if f["feed_name"] == feed_name)
        if layer == "silver":
            ddl = generate_silver_iceberg_ddl(
                feed=feed,
                cloud="aws",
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
        broker_type = streaming_cfg["broker_type"]
        region = streaming_cfg["aws_region"]

        if broker_type == "kinesis":
            stream_name = f"{streaming_cfg['kinesis_stream_prefix']}{feed_name}"
            return (
                spark.readStream.format("aws-kinesis")
                .option("kinesis.streamName", stream_name)
                .option("kinesis.region", region)
                .option("kinesis.startingPosition", "LATEST")
                .load()
            )

        # Default AWS streaming broker: Amazon MSK (Kafka-compatible)
        bootstrap = self.get_secret(streaming_cfg["bootstrap_servers_secret"])
        topic = streaming_cfg["topics"][feed_name]
        return (
            spark.readStream.format("kafka")
            .option("kafka.bootstrap.servers", bootstrap)
            .option("subscribe", topic)
            .option("startingOffsets", "latest")
            .option("failOnDataLoss", "false")
            .option("kafka.security.protocol", "SASL_SSL")
            .option("kafka.sasl.mechanism", "AWS_MSK_IAM")
            .load()
        )

    def emit_metric(self, name: str, value: float, tags: dict[str, str]) -> None:
        import boto3

        cw = boto3.client("cloudwatch", region_name=self.config.raw["streaming"]["aws_region"])
        cw.put_metric_data(
            Namespace="ECommerceOps/DataPlatform",
            MetricData=[
                {
                    "MetricName": name,
                    "Value": float(value),
                    "Dimensions": [{"Name": k, "Value": v} for k, v in tags.items()],
                }
            ],
        )

    def get_secret(self, secret_ref: str) -> str:
        import boto3

        sm = boto3.client("secretsmanager", region_name=self.config.raw["streaming"]["aws_region"])
        resp = sm.get_secret_value(SecretId=secret_ref)
        val = resp["SecretString"]
        try:
            parsed = json.loads(val)
            return parsed.get("value", val)
        except json.JSONDecodeError:
            return val
