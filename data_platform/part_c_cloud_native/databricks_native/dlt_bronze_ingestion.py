"""Databricks-Native Lakeflow Declarative Pipelines (DLT): Bronze Ingestion.

Uses:
  - Auto Loader (cloudFiles) for S3 batch feeds (customers, products, returns, refunds)
  - Kafka sub-minute streaming for orders & order_items
  - Kafka micro-batch for shipments (5m) & inventory (15m)
  - Unity Catalog Iceberg v2 tables on independent S3 bucket
"""
from __future__ import annotations

import dlt
from pyspark.sql import functions as F

S3_LANDING = spark.conf.get("ecommerce.s3_landing_uri")  # noqa: F821
KAFKA_BOOTSTRAP = spark.conf.get("ecommerce.kafka_bootstrap")  # noqa: F821
KAFKA_JAAS = spark.conf.get("ecommerce.kafka_sasl_jaas")  # noqa: F821

ICEBERG_PROPS = {
    "quality": "bronze",
    "delta.enableIcebergCompatV2": "true",
    "delta.universalFormat.enabledFormats": "iceberg",
}


def _kafka_stream(topic: str, trigger_note: str):
    return (
        spark.readStream.format("kafka")  # noqa: F821
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP)
        .option("subscribe", topic)
        .option("startingOffsets", "latest")
        .option("kafka.security.protocol", "SASL_SSL")
        .option("kafka.sasl.mechanism", "SCRAM-SHA-256")
        .option("kafka.sasl.jaas.config", KAFKA_JAAS)
        .load()
        .select(
            F.col("value").cast("string").alias("raw_json"),
            F.col("topic").alias("_kafka_topic"),
            F.col("partition").alias("_kafka_partition"),
            F.col("offset").alias("_kafka_offset"),
            F.lit(trigger_note).alias("_cadence_tier"),
            F.current_timestamp().alias("_ingested_at"),
            F.current_date().alias("_ingest_date"),
        )
    )


def _autoloader_batch(feed: str):
    return (
        spark.readStream.format("cloudFiles")  # noqa: F821
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.schemaEvolutionMode", "addNewColumns")
        .option("cloudFiles.rescuedDataColumn", "_rescued_data")
        .load(f"{S3_LANDING}/batch/{feed}/")
        .withColumn("_source_system", F.lit(f"dbx_autoloader_{feed}"))
        .withColumn("_ingested_at", F.current_timestamp())
        .withColumn("_ingest_date", F.current_date())
    )


# Batch dimensions & operational feeds
@dlt.table(name="bronze_raw_customers", table_properties=ICEBERG_PROPS, partition_cols=["_ingest_date"])
def bronze_raw_customers():
    return _autoloader_batch("customers")


@dlt.table(name="bronze_raw_products", table_properties=ICEBERG_PROPS, partition_cols=["_ingest_date"])
def bronze_raw_products():
    return _autoloader_batch("products")


@dlt.table(name="bronze_raw_returns", table_properties=ICEBERG_PROPS, partition_cols=["_ingest_date"])
def bronze_raw_returns():
    return _autoloader_batch("returns")


@dlt.table(name="bronze_raw_refunds", table_properties=ICEBERG_PROPS, partition_cols=["_ingest_date"])
def bronze_raw_refunds():
    return _autoloader_batch("refunds")


# Sub-minute streaming (configured via pipeline continuous=true / 15s micro-batch)
@dlt.table(name="bronze_raw_orders", table_properties=ICEBERG_PROPS, partition_cols=["_ingest_date"])
def bronze_raw_orders():
    return _kafka_stream("ecommerce.orders.v1", "sub_minute")


@dlt.table(name="bronze_raw_order_items", table_properties=ICEBERG_PROPS, partition_cols=["_ingest_date"])
def bronze_raw_order_items():
    return _kafka_stream("ecommerce.order_items.v1", "sub_minute")


# Micro-batch (shipments: 5 min trigger, inventory: 15 min trigger)
@dlt.table(
    name="bronze_raw_shipments",
    table_properties={**ICEBERG_PROPS, "pipelines.trigger.interval": "5 minutes"},
    partition_cols=["_ingest_date"],
)
def bronze_raw_shipments():
    return _kafka_stream("ecommerce.shipments.v1", "micro_batch_5m")


@dlt.table(
    name="bronze_raw_inventory",
    table_properties={**ICEBERG_PROPS, "pipelines.trigger.interval": "15 minutes"},
    partition_cols=["_ingest_date"],
)
def bronze_raw_inventory():
    return _kafka_stream("ecommerce.inventory.v1", "micro_batch_15m")
