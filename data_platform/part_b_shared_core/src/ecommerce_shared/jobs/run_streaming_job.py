"""Unified micro-batch & sub-minute streaming job for Part B.

Cadences (from contracts/feed_catalog.json & environment configs):
  - orders / order_items: sub-minute streaming (15s trigger)
  - shipments:            5-minute micro-batch trigger
  - inventory:            15-minute micro-batch snapshot trigger
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from typing import Any

from ecommerce_shared.adapters import build_adapters
from ecommerce_shared.transforms import (
    add_bronze_envelope,
    build_inventory_snapshot_write,
    deduplicate_latest,
    merge_scd1_iceberg,
    split_dq_quarantine,
)

STREAM_SPECS = {
    "orders": {
        "pk": ["order_id"],
        "silver_table": "fact_orders",
        "event_ts": "order_date",
        "critical_dq": ["order_id IS NOT NULL", "customer_id IS NOT NULL", "total_amount >= 0"],
        "warning_dq": [("orders_status_valid_enum", "status IN ('pending','processing','shipped','delivered','cancelled','returned')")],
    },
    "order_items": {
        "pk": ["order_item_id"],
        "silver_table": "fact_order_items",
        "event_ts": "order_date",
        "critical_dq": ["order_item_id IS NOT NULL", "order_id IS NOT NULL", "quantity > 0", "unit_price >= 0"],
        "warning_dq": [],
    },
    "shipments": {
        "pk": ["shipment_id"],
        "silver_table": "fact_shipments",
        "event_ts": "shipped_at",
        "critical_dq": ["shipment_id IS NOT NULL", "order_id IS NOT NULL"],
        "warning_dq": [("shipments_timestamps_coherent", "delivered_at IS NULL OR shipped_at IS NULL OR delivered_at >= shipped_at")],
    },
    "inventory": {
        "pk": ["inventory_id", "updated_at"],
        "silver_table": "snap_inventory",
        "event_ts": "updated_at",
        "critical_dq": ["inventory_id IS NOT NULL", "stock_qty >= 0", "reorder_level >= 0"],
        "warning_dq": [],
    },
}


def run_stream(cloud: str, feed_name: str, available_now: bool = False) -> None:
    if feed_name not in STREAM_SPECS:
        raise ValueError(f"Unsupported stream feed '{feed_name}'")
    spec = STREAM_SPECS[feed_name]
    config, session_p, catalog_a, source_a, telemetry_a = build_adapters(cloud)
    spark = session_p.get_spark_session(f"ecommerce-stream-{cloud}-{feed_name}")
    catalog_a.ensure_table(spark, feed_name, "silver")

    trigger_interval = config.raw["triggers"][feed_name]
    checkpoint = f"{config.s3_checkpoint_uri}/{feed_name}/"
    bronze_table = catalog_a.qualify_table("bronze", f"raw_{feed_name}")
    silver_table = catalog_a.qualify_table("silver", spec["silver_table"])

    raw_stream = source_a.read_stream(spark, feed_name)

    def _process_microbatch(batch_df: Any, batch_id: int) -> None:
        if batch_df.isEmpty():
            return
        run_id = f"{cloud}-{feed_name}-b{batch_id}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        # Expect JSON payload in `value` (Kafka) or `data` (Kinesis)
        from pyspark.sql import functions as F

        payload_col = "data" if "data" in batch_df.columns else "value"
        parsed = batch_df.select(F.col(payload_col).cast("string").alias("raw_json"))
        # Write raw Bronze immutable envelope; production wires explicit StructType from contracts/schemas/
        bronze_df = add_bronze_envelope(parsed, f"{cloud}_stream_{feed_name}", run_id, ["raw_json"], event_ts_col="_ingested_at")
        bronze_df.writeTo(bronze_table).append()

        valid_df, quarantined_df = split_dq_quarantine(batch_df, spec["critical_dq"], spec["warning_dq"])
        quarantined_df.write.mode("append").parquet(f"{config.s3_quarantine_uri}/silver_dq/{feed_name}/")

        if feed_name == "inventory":
            build_inventory_snapshot_write(spark, valid_df, silver_table)
        else:
            enriched = add_bronze_envelope(valid_df, f"{cloud}_stream_{feed_name}", run_id, spec["pk"], event_ts_col=spec["event_ts"])
            deduped = deduplicate_latest(enriched, spec["pk"])
            merge_scd1_iceberg(spark, deduped, silver_table, spec["pk"])

        telemetry_a.emit_metric(
            "stream_microbatch_rows",
            float(batch_df.count()),
            {"cloud": cloud, "feed": feed_name, "batch_id": str(batch_id)},
        )

    writer = raw_stream.writeStream.foreachBatch(_process_microbatch).option("checkpointLocation", checkpoint)
    if available_now:
        query = writer.trigger(availableNow=True).start()
    else:
        query = writer.trigger(processingTime=trigger_interval).start()
    query.awaitTermination()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cloud", choices=["aws", "databricks", "snowflake"], required=True)
    parser.add_argument("--feed", choices=list(STREAM_SPECS), required=True)
    parser.add_argument("--available-now", action="store_true", help="Run one bounded catch-up micro-batch")
    args = parser.parse_args()
    run_stream(args.cloud, args.feed, args.available_now)


if __name__ == "__main__":
    main()
