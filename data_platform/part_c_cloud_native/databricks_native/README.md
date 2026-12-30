# Databricks-Native Pipeline (Part C)
- **Batch**: `customers`, `products`, `returns`, `refunds` via **Auto Loader (`cloudFiles`)** + **DLT `APPLY CHANGES INTO`** (native SCD2 for dims!).
- **Micro-batch**: `shipments` (5m trigger), `inventory` (15m trigger) from **Kafka**.
- **Sub-minute Streaming**: `orders`, `order_items` via **Lakeflow DLT Streaming Tables** from **Kafka**.
- **Storage/Format**: **Unity Catalog Iceberg v2** (via UniForm `enableIcebergCompatV2` or Managed Iceberg) + **Liquid Clustering** + **Predictive Optimization** (zero manual compaction jobs!).
- **Serving**: **Databricks SQL Serverless** queried by `data_platform/serving/databricks_sql_backend.py`.
