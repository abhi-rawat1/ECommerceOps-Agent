"""Unified Iceberg v2 maintenance job (compaction, manifest rewrite, snapshot expiry, orphan cleanup)."""
from __future__ import annotations

import argparse

from ecommerce_shared.adapters import build_adapters
from ecommerce_shared.maintenance import run_iceberg_maintenance

MANAGED_TABLES = [
    ("silver", "fact_orders", "sort", "region, status, order_id"),
    ("silver", "fact_order_items", "sort", "order_id, sku"),
    ("silver", "fact_shipments", "sort", "carrier, status, order_id"),
    ("silver", "snap_inventory", "binpack", None),
    ("silver", "dim_customers_scd2", "binpack", None),
    ("silver", "dim_products_scd2", "binpack", None),
    ("silver", "fact_returns", "binpack", None),
    ("silver", "fact_refunds", "binpack", None),
    ("gold", "obt_order_360", "sort", "region, order_status, order_id"),
    ("gold", "obt_customer_360", "binpack", None),
    ("gold", "obt_inventory_risk", "binpack", None),
    ("gold", "mart_daily_support_metrics", "sort", "metric_name, metric_date"),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cloud", choices=["aws", "databricks", "snowflake"], required=True)
    parser.add_argument("--strategy", choices=["binpack", "sort"], default="binpack")
    args = parser.parse_args()

    config, session_p, catalog_a, _, _ = build_adapters(args.cloud)
    spark = session_p.get_spark_session(f"ecommerce-maintenance-{args.cloud}")
    ice_cfg = config.raw["iceberg"]

    for layer, table, default_strat, sort_order in MANAGED_TABLES:
        fqn = catalog_a.qualify_table(layer, table)
        target_bytes = (
            ice_cfg["target_file_size_silver_bytes"]
            if layer == "silver"
            else ice_cfg["target_file_size_gold_bytes"]
        )
        run_iceberg_maintenance(
            spark=spark,
            catalog_name=config.catalog_name,
            table_fqn=fqn,
            strategy=args.strategy if args.strategy == "binpack" else default_strat,
            sort_order=sort_order,
            target_file_size_bytes=target_bytes,
            snapshot_retention_days=ice_cfg["snapshot_retention_days"],
            orphan_min_age_days=ice_cfg["orphan_min_age_days"],
        )


if __name__ == "__main__":
    main()
