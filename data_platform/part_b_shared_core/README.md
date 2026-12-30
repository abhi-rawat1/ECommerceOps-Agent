# Part B — Single Shared Codebase (Ports & Adapters + Iceberg v2 + dbt)

One shared PySpark + dbt codebase deployed across **AWS**, **Databricks**, and **Snowflake** using **independent S3 buckets**, **cloud-specific catalogs**, and **Apache Iceberg v2**.

## How it works
- `src/ecommerce_shared/transforms.py` — 100% cloud-agnostic PySpark transforms (zero `boto3`, `dbutils`, or `snowflake.*` imports).
- `src/ecommerce_shared/maintenance.py` — Iceberg v2 compaction (`binpack`/`sort`), `rewrite_manifests`, `expire_snapshots`, and safe `remove_orphan_files`.
- `src/ecommerce_shared/adapters/` — thin per-cloud adapters:
  - `aws_adapter.py`: Glue Data Catalog + MSK/Kinesis + Secrets Manager + CloudWatch
  - `databricks_adapter.py`: Unity Catalog Iceberg v2 + Kafka + Secret Scopes
  - `snowflake_adapter.py`: Snowflake-managed Iceberg v2 (External Volume) + Kafka (Snowpark Container Services / REST catalog)
- `dbt/` — shared Gold SQL marts (`obt_order_360`, `obt_customer_360`, `obt_inventory_risk`, `mart_daily_support_metrics`, `meta_freshness_status`) runnable via `athena_aws`, `databricks_uc`, or `snowflake_iceberg` targets.

## Example commands
```bash
# Batch feeds (daily customers/products, hourly returns/refunds)
python -m ecommerce_shared.jobs.run_batch_job --cloud aws --feed customers
python -m ecommerce_shared.jobs.run_batch_job --cloud databricks --feed returns

# Streaming (orders/order_items: 15s) & micro-batch (shipments: 5m, inventory: 15m)
python -m ecommerce_shared.jobs.run_streaming_job --cloud aws --feed orders
python -m ecommerce_shared.jobs.run_streaming_job --cloud databricks --feed shipments
python -m ecommerce_shared.jobs.run_streaming_job --cloud snowflake --feed inventory --available-now

# Iceberg v2 compaction & snapshot hygiene
python -m ecommerce_shared.jobs.run_maintenance_job --cloud aws --strategy sort

# Shared dbt Gold layer
cd dbt && DBT_TARGET=athena_aws dbt run --profiles-dir . && DBT_TARGET=athena_aws dbt test --profiles-dir .
```
