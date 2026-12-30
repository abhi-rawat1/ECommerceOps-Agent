"""AWS-Native Glue 5.0 Job: Build Gold Iceberg v2 marts + run Glue/Iceberg compaction."""
from __future__ import annotations

import sys

from awsglue.context import GlueContext
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext


def main() -> None:
    args = getResolvedOptions(sys.argv, ["JOB_NAME", "CATALOG_NAME"])
    cat = args["CATALOG_NAME"]
    spark = GlueContext(SparkContext()).spark_session

    spark.sql(f"""
        CREATE OR REPLACE TABLE {cat}.gold.obt_order_360
        USING iceberg
        PARTITIONED BY (days(order_date))
        TBLPROPERTIES ('format-version'='2', 'write.merge.mode'='copy-on-write')
        AS
        SELECT
            o.order_id, o.customer_id, c.customer_tier AS customer_tier_at_order,
            o.order_date, o.total_amount, o.status AS order_status,
            o.payment_status, o.shipping_status, o.region,
            sh.carrier, sh.tracking_number, sh.shipped_at, sh.delivered_at, sh.status AS shipment_status,
            CURRENT_TIMESTAMP() AS _data_as_of_ts
        FROM {cat}.silver.fact_orders o
        LEFT JOIN {cat}.silver.dim_customers_scd2 c
          ON o.customer_id = c.customer_id
         AND o.order_date >= c.valid_from_ts
         AND (o.order_date < c.valid_to_ts OR c.valid_to_ts IS NULL)
        LEFT JOIN {cat}.silver.fact_shipments sh ON o.order_id = sh.order_id
    """)

    # Small file compaction (can also be delegated to AWS S3 Tables automatic maintenance)
    for tbl in ["silver.fact_orders", "silver.fact_order_items", "silver.fact_shipments", "gold.obt_order_360"]:
        spark.sql(
            f"CALL {cat}.system.rewrite_data_files(table => '{cat}.{tbl}', "
            f"options => map('target-file-size-bytes', '268435456', 'min-input-files', '5'))"
        )
        spark.sql(f"CALL {cat}.system.rewrite_manifests(table => '{cat}.{tbl}')")


if __name__ == "__main__":
    main()
