"""AWS-Native Glue 5.0 Micro-Batch Job: Shipments (5m trigger) & Inventory (15m trigger).

Supports both Amazon MSK (default) and Kinesis Data Streams via --BROKER parameter.
Uses trigger(availableNow=True) on EventBridge schedule (every 5m / 15m) to prevent tiny files
and keep Glue DPU costs strictly bounded.
"""
from __future__ import annotations

import sys

from awsglue.context import GlueContext
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from pyspark.sql import Window
from pyspark.sql import functions as F


def main() -> None:
    args = getResolvedOptions(
        sys.argv,
        ["JOB_NAME", "S3_BUCKET", "CATALOG_NAME", "FEED", "BROKER", "SOURCE_NAME", "AWS_REGION"],
    )
    bucket = args["S3_BUCKET"]
    catalog = args["CATALOG_NAME"]
    feed = args["FEED"]
    broker = args["BROKER"]
    source_name = args["SOURCE_NAME"]
    region = args["AWS_REGION"]

    spark = GlueContext(SparkContext()).spark_session
    checkpoint = f"s3://{bucket}/checkpoints/aws_native/{feed}/"

    if broker == "kinesis":
        stream = (
            spark.readStream.format("aws-kinesis")
            .option("kinesis.streamName", source_name)
            .option("kinesis.region", region)
            .option("kinesis.startingPosition", "LATEST")
            .load()
        )
        payload_col = "data"
    else:
        stream = (
            spark.readStream.format("kafka")
            .option("kafka.bootstrap.servers", source_name)
            .option("subscribe", f"ecommerce.{feed}.v1")
            .option("kafka.security.protocol", "SASL_SSL")
            .option("kafka.sasl.mechanism", "AWS_MSK_IAM")
            .option("startingOffsets", "latest")
            .load()
        )
        payload_col = "value"

    def write_batch(batch_df, batch_id: int) -> None:
        if batch_df.isEmpty():
            return
        raw = batch_df.select(F.col(payload_col).cast("string").alias("raw_json"))
        raw.withColumn("_ingested_at", F.current_timestamp()).withColumn("_batch_id", F.lit(str(batch_id))).writeTo(
            f"{catalog}.bronze.raw_{feed}"
        ).append()

        if feed == "shipments":
            valid = batch_df.filter(F.col("shipment_id").isNotNull() & F.col("order_id").isNotNull())
            w = Window.partitionBy("shipment_id").orderBy(F.col("delivered_at").desc_nulls_last(), F.col("shipped_at").desc_nulls_last())
            deduped = valid.withColumn("_rn", F.row_number().over(w)).filter(F.col("_rn") == 1).drop("_rn")
            deduped.createOrReplaceTempView("src_ship")
            cols = deduped.columns
            upd = ", ".join(f"t.{c} = s.{c}" for c in cols if c != "shipment_id")
            spark.sql(f"""
                MERGE INTO {catalog}.silver.fact_shipments t
                USING src_ship s ON t.shipment_id = s.shipment_id
                WHEN MATCHED THEN UPDATE SET {upd}
                WHEN NOT MATCHED THEN INSERT ({', '.join(cols)}) VALUES ({', '.join(f's.{c}' for c in cols)})
            """)
        elif feed == "inventory":
            snap = batch_df.filter(F.col("inventory_id").isNotNull() & (F.col("stock_qty") >= 0)).withColumn(
                "snapshot_date", F.to_date(F.col("updated_at"))
            )
            w = Window.partitionBy("inventory_id", "snapshot_date").orderBy(F.col("updated_at").desc())
            deduped = snap.withColumn("_rn", F.row_number().over(w)).filter(F.col("_rn") == 1).drop("_rn")
            deduped.createOrReplaceTempView("src_inv")
            cols = deduped.columns
            upd = ", ".join(f"t.{c} = s.{c}" for c in cols if c not in {"inventory_id", "snapshot_date"})
            spark.sql(f"""
                MERGE INTO {catalog}.silver.snap_inventory t
                USING src_inv s ON t.inventory_id = s.inventory_id AND t.snapshot_date = s.snapshot_date
                WHEN MATCHED AND s.updated_at >= t.updated_at THEN UPDATE SET {upd}
                WHEN NOT MATCHED THEN INSERT ({', '.join(cols)}) VALUES ({', '.join(f's.{c}' for c in cols)})
            """)

    (
        stream.writeStream.foreachBatch(write_batch)
        .option("checkpointLocation", checkpoint)
        .trigger(availableNow=True)
        .start()
        .awaitTermination()
    )


if __name__ == "__main__":
    main()
