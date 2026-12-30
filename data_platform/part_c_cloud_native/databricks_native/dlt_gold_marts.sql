-- Databricks-Native Lakeflow DLT Gold Materialized Views

CREATE OR REFRESH MATERIALIZED VIEW gold_obt_order_360
CLUSTER BY (region, order_status, order_id)
COMMENT 'Agent-friendly Order 360 One Big Table (reduces multi-table LLM joins)'
AS
SELECT
  o.order_id,
  o.customer_id,
  c.customer_tier AS customer_tier_at_order,
  o.order_date,
  o.total_amount,
  o.status AS order_status,
  o.payment_status,
  o.shipping_status,
  o.region,
  sh.carrier,
  sh.tracking_number,
  sh.shipped_at,
  sh.delivered_at,
  sh.status AS shipment_status,
  current_timestamp() AS _data_as_of_ts
FROM LIVE.silver_fact_orders o
LEFT JOIN LIVE.silver_dim_customers_scd2 c
  ON o.customer_id = c.customer_id
 AND o.order_date >= c.__START_AT
 AND (o.order_date < c.__END_AT OR c.__END_AT IS NULL)
LEFT JOIN LIVE.silver_fact_shipments sh
  ON o.order_id = sh.order_id;

CREATE OR REFRESH MATERIALIZED VIEW gold_mart_daily_support_metrics
CLUSTER BY (metric_name, metric_date)
AS
SELECT
  concat_ws('|', cast(date(order_date) as string), 'region', region, 'total_revenue') AS metric_id,
  date(order_date) AS metric_date,
  'region' AS dimension_name,
  region AS dimension_value,
  'total_revenue' AS metric_name,
  round(sum(total_amount), 2) AS value,
  current_timestamp() AS _data_as_of_ts
FROM LIVE.silver_fact_orders
GROUP BY date(order_date), region;
