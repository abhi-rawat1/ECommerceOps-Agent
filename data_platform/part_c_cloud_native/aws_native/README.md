# AWS-Native Pipeline (Part C)
- **Batch**: `customers`, `products` (daily), `returns`, `refunds` (hourly) via **Glue 5.0**.
- **Micro-batch**: `shipments` (5m), `inventory` (15m) via **Glue 5.0 `availableNow=True`** on EventBridge schedules from **MSK/Kinesis**.
- **Sub-minute Streaming**: `orders`, `order_items` via **Managed Service for Apache Flink SQL** from **MSK/Kinesis** into **Iceberg v2** (Glue Data Catalog / S3 Tables).
- **Governance & Serving**: **AWS Lake Formation** (LF-Tags, row/column masking), **Glue Data Quality (DQDL)**, **Athena** queried by `data_platform/serving/athena_backend.py`.
