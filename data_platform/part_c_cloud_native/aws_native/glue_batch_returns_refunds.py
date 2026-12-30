"""AWS-Native Glue 5.0 Job: Hourly batch returns & refunds SCD1 MERGE into Iceberg v2."""
from __future__ import annotations

import sys

from awsglue.context import GlueContext
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from pyspark.sql import Window
from pyspark.sql import functions as F


def main() -> None:
    args = getResolvedOptions(sys.argv, ["JOB_NAME", "S3_BUCKET", "CATALOG_NAME", "FEED"])
    bucket, catalog, feed = args["S3_BUCKET"], args["CATALOG_NAME"], args["FEED"]
    spark = GlueContext(SparkContext()).spark_session

    cfg = {
        "returns": ("return_id", "fact_returns", F.col("return_id").isNotNull() & F.col("order_id").isNotNull()),
        "refunds": ("refund_id", "fact_refunds", F.col("refund_id").isNotNull() & F.col("order_id").isNotNull() & (F.col("refund_amount") >= 0)),
    }
    pk, silver_tbl, valid_mask = cfg[feed]

    raw = spark.read.parquet(f"s3://{bucket}/landing/batch/{feed}/")
    bronze = raw.withColumn("_source_system", F.lit(f"aws_glue_{feed}")).withColumn("_ingested_at", F.current_timestamp())
    bronze.writeTo(f"{catalog}.bronze.raw_{feed}").append()

    bronze.filter(~valid_mask).write.mode("append").parquet(f"s3://{bucket}/quarantine/silver_dq/{feed}/")
    valid = bronze.filter(valid_mask)
    w = Window.partitionBy(pk).orderBy(F.col("updated_at").desc_nulls_last(), F.col("_ingested_at").desc())
    deduped = valid.withColumn("_rn", F.row_number().over(w)).filter(F.col("_rn") == 1).drop("_rn")
    deduped.createOrReplaceTempView("src_rr")

    cols = deduped.columns
    set_clause = ", ".join(f"t.{c} = s.{c}" for c in cols if c != pk)
    spark.sql(f"""
        MERGE INTO {catalog}.silver.{silver_tbl} t
        USING src_rr s ON t.{pk} = s.{pk}
        WHEN MATCHED AND COALESCE(s.updated_at, s._ingested_at) >= COALESCE(t.updated_at, t._ingested_at)
            THEN UPDATE SET {set_clause}
        WHEN NOT MATCHED THEN INSERT ({', '.join(cols)}) VALUES ({', '.join(f's.{c}' for c in cols)})
    """)


if __name__ == "__main__":
    main()
