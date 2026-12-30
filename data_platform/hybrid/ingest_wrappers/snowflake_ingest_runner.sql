-- Hybrid Snowflake Conformance Wrapper:
-- Cloud-native Snowpipe / Snowpipe Streaming / Dynamic Tables own Bronze & Silver.
-- These thin views align native column names with the shared dbt Gold models in part_b_shared_core/dbt/.

CREATE OR REPLACE VIEW ECOMMERCE_OPS_DEV.SILVER.VW_CONFORMED_CUSTOMERS_SCD2 AS
SELECT
  CUSTOMER_ID AS customer_id,
  FIRST_NAME AS first_name,
  LAST_NAME AS last_name,
  EMAIL AS email,
  SIGNUP_DATE AS signup_date,
  REGION AS region,
  CUSTOMER_TIER AS customer_tier,
  VALID_FROM_TS AS valid_from_ts,
  VALID_TO_TS AS valid_to_ts,
  IS_CURRENT AS is_current,
  _INGESTED_AT AS _ingested_at
FROM ECOMMERCE_OPS_DEV.SILVER.DIM_CUSTOMERS_SCD2;

CREATE OR REPLACE VIEW ECOMMERCE_OPS_DEV.SILVER.VW_CONFORMED_ORDERS AS
SELECT
  ORDER_ID AS order_id,
  CUSTOMER_ID AS customer_id,
  ORDER_DATE AS order_date,
  TOTAL_AMOUNT AS total_amount,
  STATUS AS status,
  PAYMENT_STATUS AS payment_status,
  SHIPPING_STATUS AS shipping_status,
  REGION AS region,
  _EVENT_TS AS _event_ts,
  _INGESTED_AT AS _ingested_at
FROM ECOMMERCE_OPS_DEV.SILVER.FACT_ORDERS;

-- Trigger manual refresh check on Dynamic Tables before running shared dbt Gold
ALTER DYNAMIC TABLE ECOMMERCE_OPS_DEV.SILVER.FACT_ORDERS REFRESH;
ALTER DYNAMIC TABLE ECOMMERCE_OPS_DEV.SILVER.FACT_SHIPMENTS REFRESH;
ALTER DYNAMIC TABLE ECOMMERCE_OPS_DEV.SILVER.SNAP_INVENTORY REFRESH;
