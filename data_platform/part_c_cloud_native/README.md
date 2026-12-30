# Part C — Three Best-of-Breed Cloud-Native Codebases

Each cloud directory uses its native managed services and catalog while maintaining **Iceberg v2** on an **independent S3 bucket per environment**:

- [`aws_native/`](aws_native/README.md): MSK/Kinesis + Managed Apache Flink SQL (sub-minute orders/items) + Glue 5.0 `availableNow` (5m shipments, 15m inventory, batch dims/returns/refunds) + Glue/S3 Tables Iceberg v2 + DQDL + Athena.
- [`databricks_native/`](databricks_native/README.md): Kafka + Auto Loader + Lakeflow DLT (`APPLY CHANGES INTO` SCD2/SCD1, Expectations, Liquid Clustering) + Unity Catalog Iceberg v2 + Databricks SQL.
- [`snowflake_native/`](snowflake_native/README.md): Kafka Connect Snowpipe Streaming + Snowpipe + Snowflake-managed Iceberg v2 (External Volume) + Dynamic Tables + Horizon Governance.
