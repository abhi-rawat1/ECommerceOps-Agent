"""Databricks-Native Lakeflow DLT: Silver Transforms, Expectations & APPLY CHANGES (SCD2/SCD1).

Note: Using `delta.enableIcebergCompatV2` + `delta.universalFormat.enabledFormats = iceberg`
exposes every managed Delta table as Iceberg v2 metadata on S3, OR create Unity Catalog
Managed Iceberg tables directly via SQL DDL (`USING ICEBERG`).
"""
from __future__ import annotations

import dlt
from pyspark.sql import functions as F
from pyspark.sql.types import DecimalType, IntegerType, StringType, StructField, StructType, TimestampType

ORDER_SCHEMA = StructType([
    StructField("event_id", StringType(), False),
    StructField("order_id", IntegerType(), False),
    StructField("customer_id", IntegerType(), False),
    StructField("order_date", TimestampType(), False),
    StructField("total_amount", DecimalType(12, 2), False),
    StructField("status", StringType(), False),
    StructField("payment_status", StringType(), True),
    StructField("shipping_status", StringType(), True),
    StructField("region", StringType(), True),
    StructField("created_at", TimestampType(), False),
])

SHIPMENT_SCHEMA = StructType([
    StructField("event_id", StringType(), False),
    StructField("shipment_id", IntegerType(), False),
    StructField("order_id", IntegerType(), False),
    StructField("carrier", StringType(), True),
    StructField("tracking_number", StringType(), True),
    StructField("shipped_at", TimestampType(), True),
    StructField("delivered_at", TimestampType(), True),
    StructField("status", StringType(), False),
])


@dlt.view(name="stg_customers_clean")
@dlt.expect_or_drop("valid_customer_pk", "customer_id IS NOT NULL")
@dlt.expect_or_drop("valid_customer_tier", "customer_tier IN ('Bronze','Silver','Gold','Platinum')")
def stg_customers_clean():
    return dlt.read_stream("bronze_raw_customers").withColumn(
        "customer_tier",
        F.when(F.upper(F.trim(F.col("customer_tier"))) == "VIP", F.lit("Platinum"))
        .otherwise(F.initcap(F.trim(F.col("customer_tier")))),
    )


# Declarative SCD Type 2 for customers (zero manual MERGE boilerplate!)
dlt.create_streaming_table(
    name="silver_dim_customers_scd2",
    cluster_by=["customer_id", "region"],
)
dlt.apply_changes(
    target="silver_dim_customers_scd2",
    source="stg_customers_clean",
    keys=["customer_id"],
    sequence_by=F.col("updated_at"),
    stored_as_scd_type=2,
    except_column_list=["_ingested_at", "_ingest_date", "_rescued_data"],
)


# Declarative SCD Type 2 for products
dlt.create_streaming_table(name="silver_dim_products_scd2", cluster_by=["category", "product_id"])
dlt.apply_changes(
    target="silver_dim_products_scd2",
    source="bronze_raw_products",
    keys=["product_id"],
    sequence_by=F.col("updated_at"),
    stored_as_scd_type=2,
)


# Sub-minute orders SCD1 current state + DQ expectations
@dlt.view(name="stg_orders_parsed")
@dlt.expect_or_drop("orders_pk_not_null", "order_id IS NOT NULL AND customer_id IS NOT NULL")
@dlt.expect_or_drop("orders_total_non_negative", "total_amount >= 0")
@dlt.expect("orders_status_valid", "status IN ('pending','processing','shipped','delivered','cancelled','returned')")
def stg_orders_parsed():
    return (
        dlt.read_stream("bronze_raw_orders")
        .select(F.from_json(F.col("raw_json"), ORDER_SCHEMA).alias("d"), F.col("_ingested_at"))
        .select("d.*", "_ingested_at")
    )


dlt.create_streaming_table(name="silver_fact_orders", cluster_by=["region", "status", "order_date"])
dlt.apply_changes(
    target="silver_fact_orders",
    source="stg_orders_parsed",
    keys=["order_id"],
    sequence_by=F.col("order_date"),
    stored_as_scd_type=1,
)


# 5-minute micro-batch shipments SCD1
@dlt.view(name="stg_shipments_parsed")
@dlt.expect_or_drop("shipments_pk_not_null", "shipment_id IS NOT NULL AND order_id IS NOT NULL")
def stg_shipments_parsed():
    return (
        dlt.read_stream("bronze_raw_shipments")
        .select(F.from_json(F.col("raw_json"), SHIPMENT_SCHEMA).alias("d"), F.col("_ingested_at"))
        .select("d.*", "_ingested_at")
    )


dlt.create_streaming_table(name="silver_fact_shipments", cluster_by=["carrier", "status", "order_id"])
dlt.apply_changes(
    target="silver_fact_shipments",
    source="stg_shipments_parsed",
    keys=["shipment_id"],
    sequence_by=F.coalesce(F.col("delivered_at"), F.col("shipped_at"), F.col("_ingested_at")),
    stored_as_scd_type=1,
)
