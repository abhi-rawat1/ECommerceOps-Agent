# Snowflake-Native Pipeline (Part C)
- **Batch**: `customers`, `products`, `returns`, `refunds` via **S3 External Stage + Snowpipe**.
- **Sub-minute Streaming**: `orders`, `order_items` via **Kafka Connect Snowpipe Streaming** (`buffer.flush.time=10s`) into **Managed Iceberg v2** + **Dynamic Table (`TARGET_LAG = '1 minute'`)**.
- **Micro-batch**: `shipments` (`TARGET_LAG = '5 minutes'`), `inventory` (`TARGET_LAG = '15 minutes'`).
- **Storage/Format**: **Snowflake-managed Apache Iceberg v2** on independent S3 External Volume (auto-compaction, snapshot expiry, orphan cleanup!).
- **Governance & Serving**: **Horizon Catalog** (Masking Policies, DMFs) + SQL Warehouse queried by `data_platform/serving/snowflake_backend.py`.
