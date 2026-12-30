{{
  config(
    unique_key='metric_id',
    table_type='iceberg',
    format='parquet',
    partitioned_by=['month(metric_date)'],
    table_properties={'format-version': '2', 'write.merge.mode': 'copy-on-write'}
  )
}}

-- Canonical daily support KPIs aligned with data_platform/contracts/semantic_metrics.json
WITH daily_orders AS (
    SELECT
        CAST(order_date AS DATE) AS metric_date,
        region,
        SUM(total_amount) AS total_revenue,
        COUNT(order_id) AS orders_count,
        AVG(total_amount) AS avg_order_value,
        100.0 * COUNT(CASE WHEN status = 'cancelled' THEN 1 END) / NULLIF(COUNT(order_id), 0) AS order_cancellation_rate,
        100.0 * COUNT(CASE WHEN payment_status = 'failed' THEN 1 END) / NULLIF(COUNT(order_id), 0) AS payment_failure_rate
    FROM {{ source('silver', 'fact_orders') }}
    {% if is_incremental() %}
    WHERE order_date >= {{ lookback_start_date(var('lookback_days')) }}
    {% endif %}
    GROUP BY CAST(order_date AS DATE), region
),
daily_refunds AS (
    SELECT
        CAST(resolved_at AS DATE) AS metric_date,
        SUM(refund_amount) AS total_refunded,
        AVG({{ days_between('created_at', 'resolved_at') }}) AS refund_resolution_time_days
    FROM {{ source('silver', 'fact_refunds') }}
    WHERE status = 'completed' AND resolved_at IS NOT NULL
    GROUP BY CAST(resolved_at AS DATE)
),
daily_shipments AS (
    SELECT
        CAST(shipped_at AS DATE) AS metric_date,
        AVG({{ days_between('shipped_at', 'delivered_at') }}) AS avg_transit_time_days
    FROM {{ source('silver', 'fact_shipments') }}
    WHERE shipped_at IS NOT NULL AND delivered_at IS NOT NULL
    GROUP BY CAST(shipped_at AS DATE)
),
unioned AS (
    SELECT metric_date, 'region' AS dimension_name, region AS dimension_value, 'total_revenue' AS metric_name, ROUND(total_revenue, 2) AS value FROM daily_orders
    UNION ALL
    SELECT metric_date, 'region', region, 'orders_count', CAST(orders_count AS DOUBLE) FROM daily_orders
    UNION ALL
    SELECT metric_date, 'region', region, 'avg_order_value', ROUND(avg_order_value, 2) FROM daily_orders
    UNION ALL
    SELECT metric_date, 'region', region, 'order_cancellation_rate', ROUND(order_cancellation_rate, 2) FROM daily_orders
    UNION ALL
    SELECT metric_date, 'region', region, 'payment_failure_rate', ROUND(payment_failure_rate, 2) FROM daily_orders
    UNION ALL
    SELECT metric_date, 'none', 'All', 'net_revenue_after_refunds',
           ROUND(COALESCE((SELECT SUM(o.total_revenue) FROM daily_orders o WHERE o.metric_date = r.metric_date), 0) - COALESCE(r.total_refunded, 0), 2)
    FROM daily_refunds r
    UNION ALL
    SELECT metric_date, 'none', 'All', 'refund_resolution_time_days', ROUND(refund_resolution_time_days, 2) FROM daily_refunds
    UNION ALL
    SELECT metric_date, 'none', 'All', 'avg_transit_time_days', ROUND(avg_transit_time_days, 2) FROM daily_shipments
)
SELECT
    CONCAT(CAST(metric_date AS VARCHAR), '|', dimension_name, '|', COALESCE(dimension_value, 'All'), '|', metric_name) AS metric_id,
    metric_date,
    dimension_name,
    COALESCE(dimension_value, 'All') AS dimension_value,
    metric_name,
    value,
    CURRENT_TIMESTAMP AS _data_as_of_ts
FROM unioned
