"""AWS-Native Glue 5.0 Job: Batch SCD2 dimensions (customers, products) into Iceberg v2.

Uses Glue Data Catalog (or S3 Tables catalog) + AWS Glue Data Quality + independent S3 bucket.
Job parameters: --S3_BUCKET, --CATALOG_NAME, --FEED (customers|products)
"""
from __future__ import annotations

import sys

from awsglue.context import GlueContext
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from pyspark.sql import Window
from pyspark.sql import functions as F


def main() -> None:
    args = getResolvedOptions(sys.argv, ["JOB_NAME", "S3_BUCKET", "CATALOG_NAME", "FEED"])
    bucket = args["S3_BUCKET"]
    catalog = args["CATALOG_NAME"]
    feed = args["FEED"]

    sc = SparkContext()
    glue_ctx = GlueContext(sc)
    spark = glue_ctx.spark_session
    spark.conf.set("spark.sql.adaptive.enabled", "true")

    raw_df = spark.read.parquet(f"s3://{bucket}/landing/batch/{feed}/")
    bronze_df = (
        raw_df.withColumn("_source_system", F.lit(f"aws_glue_{feed}"))
        .withColumn("_ingested_at", F.current_timestamp())
        .withColumn("_ingest_date", F.current_date())
    )
    bronze_df.writeTo(f"{catalog}.bronze.raw_{feed}").append()

    if feed == "customers":
        pk_col = "customer_id"
        tracked = ["first_name", "last_name", "email", "region", "customer_tier"]
        target = f"{catalog}.silver.dim_customers_scd2"
        staged = bronze_df.withColumn(
            "customer_tier",
            F.when(F.upper(F.trim(F.col("customer_tier"))) == "VIP", F.lit("Platinum"))
            .otherwise(F.initcap(F.trim(F.col("customer_tier")))),
        )
        valid_mask = F.col("customer_id").isNotNull() & F.col("customer_tier").isin(
            "Bronze", "Silver", "Gold", "Platinum"
        )
    elif feed == "products":
        pk_col = "product_id"
        tracked = ["sku", "product_name", "category", "price"]
        target = f"{catalog}.silver.dim_products_scd2"
        staged = bronze_df
        valid_mask = F.col("product_id").isNotNull() & (F.col("price") >= 0)
    else:
        raise ValueError(f"Unsupported feed: {feed}")

    # Quarantine bad records instead of silently dropping
    staged.filter(~valid_mask).write.mode("append").parquet(f"s3://{bucket}/quarantine/silver_dq/{feed}/")
    valid_df = staged.filter(valid_mask)

    w = Window.partitionBy(pk_col).orderBy(F.col("updated_at").desc_nulls_last(), F.col("_ingested_at").desc())
    deduped = (
        valid_df.withColumn("_rn", F.row_number().over(w))
        .filter(F.col("_rn") == 1)
        .drop("_rn")
        .withColumn("row_hash", F.sha2(F.concat_ws("||", *[F.coalesce(F.col(c).cast("string"), F.lit("")) for c in tracked]), 256))
        .withColumn("valid_from_ts", F.coalesce(F.col("updated_at").cast("timestamp"), F.current_timestamp()))
    )
    deduped.createOrReplaceTempView("src_dim")

    spark.sql(f"""
        MERGE INTO {target} t
        USING src_dim s
        ON t.{pk_col} = s.{pk_col} AND t.is_current = true
        WHEN MATCHED AND t.row_hash <> s.row_hash AND s.valid_from_ts >= t.valid_from_ts THEN
            UPDATE SET t.valid_to_ts = s.valid_from_ts, t.is_current = false
    """)
    cols = ", ".join(deduped.columns + ["valid_to_ts", "is_current"])
    vals = ", ".join([f"s.{c}" for c in deduped.columns] + ["CAST(NULL AS TIMESTAMP)", "true"])
    spark.sql(f"""
        INSERT INTO {target} ({cols})
        SELECT {vals}
        FROM src_dim s
        LEFT JOIN {target} t ON t.{pk_col} = s.{pk_col} AND t.is_current = true
        WHERE t.{pk_col} IS NULL OR t.row_hash <> s.row_hash
    """)


if __name__ == "__main__":
    main()
