-- AWS Managed Service for Apache Flink SQL: Sub-minute streaming ingestion
-- Reads orders & order_items from Amazon MSK (or swap connector to 'kinesis')
-- Writes Iceberg v2 Bronze & Silver tables with 15-second checkpoints.

CREATE CATALOG glue_catalog WITH (
  'type' = 'iceberg',
  'catalog-impl' = 'org.apache.iceberg.aws.glue.GlueCatalog',
  'io-impl' = 'org.apache.iceberg.aws.s3.S3FileIO',
  'warehouse' = 's3://ecommerce-ops-lakehouse-aws-dev/warehouse'
);

CREATE TABLE orders_stream_src (
  event_id STRING,
  order_id INT,
  customer_id INT,
  order_date TIMESTAMP(3),
  total_amount DECIMAL(12, 2),
  status STRING,
  payment_status STRING,
  shipping_status STRING,
  region STRING,
  created_at TIMESTAMP(3),
  WATERMARK FOR order_date AS order_date - INTERVAL '2' MINUTES
) WITH (
  'connector' = 'kafka',
  'topic' = 'ecommerce.orders.v1',
  'properties.bootstrap.servers' = '${MSK_BOOTSTRAP_SERVERS}',
  'properties.security.protocol' = 'SASL_SSL',
  'properties.sasl.mechanism' = 'AWS_MSK_IAM',
  'scan.startup.mode' = 'latest-offset',
  'format' = 'json',
  'json.ignore-parse-errors' = 'false'
);

-- Sub-minute append to Iceberg v2 Bronze (checkpoint interval configured to 15s on Flink app)
INSERT INTO glue_catalog.bronze.raw_orders
SELECT
  event_id,
  order_id,
  customer_id,
  order_date,
  total_amount,
  status,
  payment_status,
  shipping_status,
  region,
  created_at,
  CURRENT_TIMESTAMP AS _ingested_at,
  CAST(CURRENT_DATE AS DATE) AS _ingest_date
FROM orders_stream_src;

-- Sub-minute UPSERT into Iceberg v2 Silver (equality deletes + scheduled S3 Tables / Glue compaction)
INSERT INTO glue_catalog.silver.fact_orders /*+ OPTIONS('upsert-enabled'='true') */
SELECT
  event_id,
  order_id,
  customer_id,
  order_date,
  total_amount,
  status,
  payment_status,
  shipping_status,
  region,
  created_at,
  order_date AS _event_ts,
  CURRENT_TIMESTAMP AS _ingested_at
FROM orders_stream_src
WHERE order_id IS NOT NULL
  AND customer_id IS NOT NULL
  AND total_amount >= 0;
