# Medallion Feed & Table Specification Matrix (Iceberg v2)

All tables use **Apache Iceberg v2** with **independent S3 buckets and cloud-specific catalogs** per environment:
- **AWS**: Glue Data Catalog (or S3 Tables) · Broker: MSK / Kinesis · Query: Athena
- **Databricks**: Unity Catalog Iceberg v2 · Broker: Kafka · Query: Databricks SQL
- **Snowflake**: Snowflake-Managed Iceberg v2 (External Volume) · Broker: Kafka · Query: Snowflake SQL Warehouse

## Bronze & Silver Ingestion Feeds

| Feed / Table Name | Frequency | SCD Pattern | Full Refresh or Incremental | Partition Keys (Snapshot Strategy) | Primary / Unique Key |
|---|---|---|---|---|---|
| `customers`<br>(`bronze.raw_customers` → `silver.dim_customers_scd2`) | Daily batch (02:00 UTC) | **SCD Type 2** (`valid_from_ts`, `valid_to_ts`, `is_current`, `row_hash`) | Incremental (`updated_at` watermark + hash diff) | Bronze: `days(_ingested_at)`<br>Silver: `bucket(16, customer_id)`<br>*(Full SCD2 history retained; latest via `is_current = true`)* | PK: `customer_id`<br>UK: `(customer_id, valid_from_ts)` |
| `products`<br>(`bronze.raw_products` → `silver.dim_products_scd2`) | Daily batch (02:15 UTC) | **SCD Type 2** (`valid_from_ts`, `valid_to_ts`, `is_current`, `row_hash`) | Incremental (`updated_at` watermark + hash diff) | Bronze: `days(_ingested_at)`<br>Silver: `category`<br>*(Full SCD2 history retained; latest via `is_current = true`)* | PK: `product_id`<br>UK: `(product_id, valid_from_ts)` |
| `dim_date`<br>(`bronze.raw_dim_date` → `silver.dim_date`) | Yearly / On-demand seed | **Type 0** (Static Calendar Spine) | Full Refresh (overwrite) | Bronze: None<br>Silver: `year_num`<br>*(Single static spine 2024–2030)* | PK: `date_day`<br>UK: `date_day` |
| `orders`<br>(`bronze.raw_orders` → `silver.fact_orders`) | Sub-minute streaming (10–30s trigger) | **SCD Type 1** (latest state via `MERGE`) + append-only lifecycle log | Incremental (watermark + `MERGE`; 7-day late window) | Bronze: `days(_ingested_at)`<br>Silver: `days(order_date)`<br>*(Daily-partitioned current order state; full event log in Bronze)* | PK: `order_id`<br>UK (Event): `event_id` |
| `order_items`<br>(`bronze.raw_order_items` → `silver.fact_order_items`) | Sub-minute streaming (10–30s trigger) | **SCD Type 1** (upsert via `MERGE`) | Incremental (watermark + `MERGE`) | Bronze: `days(_ingested_at)`<br>Silver: `days(order_date), bucket(16, order_id)`<br>*(Daily-partitioned + bucketed line items)* | PK: `order_item_id`<br>UK (Event): `event_id` |
| `shipments`<br>(`bronze.raw_shipments` → `silver.fact_shipments`) | Micro-batch (every 5 minutes) | **SCD Type 1** (latest milestone via `MERGE`; preserves `shipped_at`/`delivered_at`) | Incremental (5m micro-batch + `MERGE`; 14-day late carrier events) | Bronze: `days(_ingested_at)`<br>Silver: `days(shipped_at)`<br>*(Daily-partitioned latest shipment state)* | PK: `shipment_id`<br>UK (Event): `event_id` |
| `inventory`<br>(`bronze.raw_inventory` → `silver.snap_inventory`) | Micro-batch (every 15 minutes) | **Periodic Snapshot** (latest view + daily EOD history) | Incremental (upsert per `snapshot_date`) | Bronze: `days(_ingested_at)`<br>Silver: `days(snapshot_date), warehouse`<br>*(Maintains **daily snapshot history**; latest via `MAX(snapshot_date)`)* | PK: `(inventory_id, updated_at)`<br>UK: `(inventory_id, snapshot_date)` |
| `returns`<br>(`bronze.raw_returns` → `silver.fact_returns`) | Batch (hourly) | **SCD Type 1** (status lifecycle `MERGE`) | Incremental (`updated_at` watermark + `MERGE`) | Bronze: `days(_ingested_at)`<br>Silver: `months(created_at)`<br>*(Monthly-partitioned latest return state)* | PK: `return_id`<br>UK: `return_id` |
| `refunds`<br>(`bronze.raw_refunds` → `silver.fact_refunds`) | Batch (hourly) | **SCD Type 1** (status lifecycle `MERGE`) | Incremental (`updated_at` watermark + `MERGE`) | Bronze: `days(_ingested_at)`<br>Silver: `months(created_at)`<br>*(Monthly-partitioned latest refund state)* | PK: `refund_id`<br>UK: `refund_id` |

## Gold Business Marts & Agent Serving Layer

| Feed / Table Name | Frequency | SCD Pattern | Full Refresh or Incremental | Partition Keys (Snapshot Strategy) | Primary / Unique Key |
|---|---|---|---|---|---|
| `gold.obt_order_360` | Micro-batch (every 5 minutes) | **Type 1** (Consolidated Order 360) | Incremental (7-day lookback `MERGE`) | `days(order_date)`<br>*(Daily-partitioned latest state)* | PK / UK: `order_id` |
| `gold.obt_customer_360` | Hourly (weekly full reconcile) | **Type 1** (PII-masked Customer Profile) | Incremental (affected customers) | `bucket(16, customer_id)`<br>*(Latest snapshot per customer)* | PK / UK: `customer_id` |
| `gold.obt_inventory_risk` | Micro-batch (every 15 minutes) | **Periodic Snapshot** (`is_latest_snapshot` flag) | Incremental (`MERGE` on `sku, warehouse, snapshot_date`) | `days(snapshot_date), warehouse`<br>*(Maintains **daily snapshot history**)* | PK / UK: `(sku, warehouse, snapshot_date)` |
| `gold.mart_daily_support_metrics` | Hourly (trailing 7 days) | **Type 1** (Idempotent KPI Fact) | Incremental (dynamic partition overwrite / `MERGE` 7d) | `months(metric_date)`<br>*(Monthly-partitioned daily KPI history)* | PK: `metric_id`<br>UK: `(metric_date, dimension_name, dimension_value, metric_name)` |
| `gold.meta_freshness_status` | Every pipeline run (1–15 min) | **Type 1** (Watermark Registry) | Incremental (`MERGE` on `table_name`) | None *(tiny table — latest snapshot only)* | PK / UK: `table_name` |
