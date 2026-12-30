-- Thin Silver Conformance Views unifying Databricks DLT SCD2 column names (__START_AT/__END_AT)
-- with Part B & Snowflake (valid_from_ts/valid_to_ts/is_current) so shared dbt Gold runs unmodified.

-- Databricks target:
CREATE OR REPLACE VIEW ecommerce_ops_dev.silver.dim_customers_scd2 AS
SELECT
  customer_id,
  first_name,
  last_name,
  email,
  signup_date,
  region,
  customer_tier,
  __START_AT AS valid_from_ts,
  __END_AT AS valid_to_ts,
  (__END_AT IS NULL) AS is_current,
  _ingested_at
FROM ecommerce_ops_dev.silver.silver_dim_customers_scd2;

CREATE OR REPLACE VIEW ecommerce_ops_dev.silver.dim_products_scd2 AS
SELECT
  product_id,
  sku,
  product_name,
  category,
  price,
  __START_AT AS valid_from_ts,
  __END_AT AS valid_to_ts,
  (__END_AT IS NULL) AS is_current
FROM ecommerce_ops_dev.silver.silver_dim_products_scd2;
