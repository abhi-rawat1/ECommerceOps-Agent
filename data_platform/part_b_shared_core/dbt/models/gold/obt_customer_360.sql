{{
  config(
    unique_key='customer_id',
    table_type='iceberg',
    format='parquet',
    partitioned_by=['bucket(16, customer_id)'],
    table_properties={'format-version': '2', 'write.merge.mode': 'copy-on-write'}
  )
}}

-- PII-safe Customer 360 mart (masks email for support agent reads).
WITH orders_agg AS (
    SELECT
        customer_id,
        COUNT(order_id) AS lifetime_orders,
        SUM(total_amount) AS lifetime_revenue,
        MAX(order_date) AS last_order_date,
        COUNT(CASE WHEN status IN ('pending', 'processing', 'shipped') THEN 1 END) AS open_orders_count,
        COUNT(CASE WHEN status = 'returned' THEN 1 END) AS returned_orders_count,
        COUNT(CASE WHEN status = 'cancelled' THEN 1 END) AS cancelled_orders_count
    FROM {{ source('silver', 'fact_orders') }}
    GROUP BY customer_id
)
SELECT
    c.customer_id,
    c.region,
    c.customer_tier,
    c.signup_date,
    CONCAT(LEFT(COALESCE(c.email, ''), 2), '***@***') AS email_masked,
    COALESCE(o.lifetime_orders, 0) AS lifetime_orders,
    COALESCE(o.lifetime_revenue, 0) AS lifetime_revenue,
    o.last_order_date,
    COALESCE(o.open_orders_count, 0) AS open_orders_count,
    COALESCE(o.returned_orders_count, 0) AS returned_orders_count,
    COALESCE(o.cancelled_orders_count, 0) AS cancelled_orders_count,
    ROUND(
        100.0 * COALESCE(o.returned_orders_count, 0) / NULLIF(COALESCE(o.lifetime_orders, 0), 0),
        2
    ) AS lifetime_return_rate_pct,
    CURRENT_TIMESTAMP AS _data_as_of_ts
FROM {{ source('silver', 'dim_customers_scd2') }} c
LEFT JOIN orders_agg o ON c.customer_id = o.customer_id
WHERE c.is_current = TRUE
