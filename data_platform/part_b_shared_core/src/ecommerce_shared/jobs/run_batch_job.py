"""Unified batch job entrypoint for Part B (customers, products, dim_date, returns, refunds)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone

from ecommerce_shared.adapters import build_adapters
from ecommerce_shared.transforms import (
    add_bronze_envelope,
    deduplicate_latest,
    merge_scd1_iceberg,
    merge_scd2_iceberg,
    normalize_customer_tier,
    split_dq_quarantine,
)

BATCH_SPECS = {
    "customers": {
        "pk": ["customer_id"],
        "scd": "scd2",
        "tracked": ["first_name", "last_name", "email", "region", "customer_tier"],
        "silver_table": "dim_customers_scd2",
        "critical_dq": [
            "customer_id IS NOT NULL",
            "customer_tier IN ('Bronze', 'Silver', 'Gold', 'Platinum')",
        ],
    },
    "products": {
        "pk": ["product_id"],
        "scd": "scd2",
        "tracked": ["sku", "product_name", "category", "price"],
        "silver_table": "dim_products_scd2",
        "critical_dq": ["product_id IS NOT NULL", "price >= 0"],
    },
    "returns": {
        "pk": ["return_id"],
        "scd": "scd1",
        "silver_table": "fact_returns",
        "critical_dq": ["return_id IS NOT NULL", "order_id IS NOT NULL"],
    },
    "refunds": {
        "pk": ["refund_id"],
        "scd": "scd1",
        "silver_table": "fact_refunds",
        "critical_dq": ["refund_id IS NOT NULL", "order_id IS NOT NULL", "refund_amount >= 0"],
    },
}


def run_batch(cloud: str, feed_name: str, since_ts: str | None = None) -> None:
    if feed_name not in BATCH_SPECS:
        raise ValueError(f"Unsupported batch feed '{feed_name}'. Choose from {list(BATCH_SPECS)}")
    spec = BATCH_SPECS[feed_name]
    config, session_p, catalog_a, source_a, telemetry_a = build_adapters(cloud)
    spark = session_p.get_spark_session(f"ecommerce-batch-{cloud}-{feed_name}")
    batch_id = f"{cloud}-{feed_name}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

    catalog_a.ensure_table(spark, feed_name, "silver")
    raw_df = source_a.read_batch(spark, feed_name, since_ts=since_ts)
    bronze_df = add_bronze_envelope(raw_df, f"{cloud}_batch_{feed_name}", batch_id, spec["pk"])

    bronze_table = catalog_a.qualify_table("bronze", f"raw_{feed_name}")
    bronze_df.writeTo(bronze_table).append()

    clean_df = normalize_customer_tier(bronze_df) if feed_name == "customers" else bronze_df
    valid_df, quarantined_df = split_dq_quarantine(clean_df, spec["critical_dq"])
    quarantined_df.write.mode("append").parquet(f"{config.s3_quarantine_uri}/silver_dq/{feed_name}/")

    deduped_df = deduplicate_latest(valid_df, spec["pk"])
    silver_table = catalog_a.qualify_table("silver", spec["silver_table"])
    if spec["scd"] == "scd2":
        merge_scd2_iceberg(spark, deduped_df, silver_table, spec["pk"][0], spec["tracked"])
    else:
        merge_scd1_iceberg(spark, deduped_df, silver_table, spec["pk"])

    telemetry_a.emit_metric("batch_rows_processed", float(deduped_df.count()), {"cloud": cloud, "feed": feed_name})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cloud", choices=["aws", "databricks", "snowflake"], required=True)
    parser.add_argument("--feed", choices=list(BATCH_SPECS), required=True)
    parser.add_argument("--since-ts", default=None)
    args = parser.parse_args()
    run_batch(args.cloud, args.feed, args.since_ts)


if __name__ == "__main__":
    main()
