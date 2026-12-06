WITH

cte_order_cancellation_rate AS (

    SELECT
        DATE_TRUNC('day', t0.order_date)::DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'order_cancellation_rate' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND((CAST(COUNT(CASE WHEN t0.status = 'cancelled' THEN 1 END) AS DECIMAL) / NULLIF(COUNT(t0.order_id), 0) * 100)::NUMERIC, 2) AS value
    FROM ecommerce.orders t0
    
    WHERE 1=1
    
    
    
    
    GROUP BY 1
    


),

cte_payment_failure_rate AS (

    SELECT
        DATE_TRUNC('day', t0.order_date)::DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'payment_failure_rate' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND((CAST(COUNT(CASE WHEN t0.payment_status = 'failed' THEN 1 END) AS DECIMAL) / NULLIF(COUNT(t0.order_id), 0) * 100)::NUMERIC, 2) AS value
    FROM ecommerce.orders t0
    
    WHERE 1=1
    
    
    
    
    GROUP BY 1
    


),

cte_avg_basket_size_units AS (

    SELECT
        CURRENT_DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'avg_basket_size_units' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND((CAST(SUM(t0.quantity) AS DECIMAL) / NULLIF(COUNT(DISTINCT t0.order_id), 0))::NUMERIC, 2) AS value
    FROM ecommerce.order_items t0
    
    WHERE 1=1
    
    
    
    


),

cte_low_stock_sku_count AS (

    SELECT
        DATE_TRUNC('day', t0.updated_at)::DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'low_stock_sku_count' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND((COUNT(DISTINCT CASE WHEN t0.stock_qty <= t0.reorder_level THEN t0.sku END))::NUMERIC, 2) AS value
    FROM ecommerce.inventory t0
    
    WHERE 1=1
    
    
    
    
    GROUP BY 1
    


),

cte_active_catalog_avg_price AS (

    SELECT
        CURRENT_DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'active_catalog_avg_price' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND((CAST(AVG(t0.price) AS DECIMAL))::NUMERIC, 2) AS value
    FROM ecommerce.products t0
    
    WHERE 1=1
    
    
    
    


),

cte_vip_customer_share_pct AS (

    SELECT
        CURRENT_DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'vip_customer_share_pct' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND((CAST(COUNT(CASE WHEN t0.customer_tier = 'VIP' THEN 1 END) AS DECIMAL) / NULLIF(COUNT(t0.customer_id), 0) * 100)::NUMERIC, 2) AS value
    FROM ecommerce.customers t0
    
    WHERE 1=1
    
    
    
    


),

cte_return_approval_turnaround_hours AS (

    SELECT
        DATE_TRUNC('day', t0.created_at)::DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'return_approval_turnaround_hours' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND((AVG(EXTRACT(EPOCH FROM (t0.approved_at - t0.created_at)) / 3600.0))::NUMERIC, 2) AS value
    FROM ecommerce.returns t0
    
    WHERE 1=1
    
    
    
    
    GROUP BY 1
    


),

cte_refund_resolution_time_days AS (

    SELECT
        DATE_TRUNC('day', t0.created_at)::DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'refund_resolution_time_days' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND((AVG(EXTRACT(EPOCH FROM (t0.resolved_at - t0.created_at)) / 86400.0))::NUMERIC, 2) AS value
    FROM ecommerce.refunds t0
    
    WHERE 1=1
    
    
    
    
    GROUP BY 1
    


),

cte_avg_transit_time_days AS (

    SELECT
        DATE_TRUNC('day', t0.shipped_at)::DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'avg_transit_time_days' AS metric_name,
        'derived_fact' AS metric_category,
        ROUND((AVG(EXTRACT(EPOCH FROM (t0.delivered_at - t0.shipped_at)) / 86400.0))::NUMERIC, 2) AS value
    FROM ecommerce.shipments t0
    
    WHERE 1=1
    
    
    
    
    GROUP BY 1
    


),

cte_net_revenue_after_refunds AS (

    SELECT
        DATE_TRUNC('day', metric_date)::DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'net_revenue_after_refunds' AS metric_name,
        'cross_table_metric' AS metric_category,
        ROUND(AVG(value)::NUMERIC, 2) AS value
    FROM (
        WITH daily_orders AS (  SELECT    DATE_TRUNC('day', order_date)::DATE AS metric_date,    SUM(total_amount) AS gross_revenue  FROM ecommerce.orders  WHERE status NOT IN ('cancelled', 'failed')  GROUP BY 1),daily_refunds AS (  SELECT    DATE_TRUNC('day', resolved_at)::DATE AS metric_date,    SUM(refund_amount) AS total_refunded  FROM ecommerce.refunds  WHERE status = 'completed'    AND resolved_at IS NOT NULL  GROUP BY 1)SELECT  d.date_day AS metric_date,  COALESCE(o.gross_revenue, 0) - COALESCE(r.total_refunded, 0) AS value   FROM ecommerce.dim_date d   LEFT JOIN daily_orders o ON d.date_day = o.metric_date  LEFT JOIN daily_refunds r ON d.date_day = r.metric_date
    ) sub_net_revenue_after_refunds
    WHERE 1=1
    
    
    
    GROUP BY 1
    

),

cte_rolling_7d_return_rate_spike AS (

    SELECT
        DATE_TRUNC('day', metric_date)::DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'rolling_7d_return_rate_spike' AS metric_name,
        'cross_table_metric' AS metric_category,
        ROUND(AVG(value)::NUMERIC, 2) AS value
    FROM (
        WITH daily_return_rates AS (  SELECT   d.date_day AS metric_date,  COUNT(DISTINCT ret.return_id)::NUMERIC / NULLIF(COUNT(DISTINCT ord.order_id), 0) * 100 AS daily_return_pct   FROM ecommerce.dim_date d   LEFT JOIN ecommerce.orders ord ON d.date_day = ord.order_date::DATE   LEFT JOIN ecommerce.returns ret ON ord.order_id = ret.order_id  GROUP BY 1)SELECT  metric_date,  ROUND(    daily_return_pct - AVG(daily_return_pct) OVER (      ORDER BY metric_date ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING    ), 2  ) AS value   FROM daily_return_rates
    ) sub_rolling_7d_return_rate_spike
    WHERE 1=1
    
    
    
    GROUP BY 1
    

),

cte_top_10_velocity_sku_stockout_exposure AS (

    SELECT
        DATE_TRUNC('day', metric_date)::DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'top_10_velocity_sku_stockout_exposure' AS metric_name,
        'cross_table_metric' AS metric_category,
        ROUND(AVG(value)::NUMERIC, 2) AS value
    FROM (
        WITH sku_velocity AS (  SELECT    oi.product_id,    oi.sku,    SUM(oi.quantity) / 7.0 AS avg_daily_units,    DENSE_RANK() OVER (ORDER BY SUM(oi.quantity) DESC) AS velocity_rank   FROM ecommerce.order_items oi     JOIN ecommerce.orders o ON oi.order_id = o.order_id   WHERE o.order_date >= CURRENT_DATE - INTERVAL '7 days'   GROUP BY 1, 2)SELECT  CURRENT_DATE AS metric_date,  COALESCE(SUM(sv.avg_daily_units * p.price), 0) AS value   FROM sku_velocity sv   JOIN ecommerce.inventory inv ON sv.product_id = inv.product_id   JOIN ecommerce.products p ON sv.product_id = p.product_id   WHERE sv.velocity_rank <= 10 AND inv.stock_qty <= inv.reorder_level
    ) sub_top_10_velocity_sku_stockout_exposure
    WHERE 1=1
    
    
    
    GROUP BY 1
    

),

cte_vip_post_delivery_refund_cycle_hours AS (

    SELECT
        DATE_TRUNC('day', metric_date)::DATE AS period_start,
        'none' AS dimension_name,
        'All' AS dimension_value,
        'vip_post_delivery_refund_cycle_hours' AS metric_name,
        'cross_table_metric' AS metric_category,
        ROUND(AVG(value)::NUMERIC, 2) AS value
    FROM (
        SELECT  o.order_date::DATE AS metric_date,  ROUND(    AVG(EXTRACT(EPOCH FROM (ref.resolved_at - shp.delivered_at)) / 3600.0)::NUMERIC,    2  ) AS value FROM ecommerce.orders o JOIN ecommerce.customers c ON o.customer_id = c.customer_id JOIN ecommerce.shipments shp ON o.order_id = shp.order_id JOIN ecommerce.returns ret ON o.order_id = ret.order_id JOIN ecommerce.refunds ref ON o.order_id = ref.order_id WHERE c.customer_tier = 'VIP' AND shp.delivered_at IS NOT NULL AND ref.resolved_at IS NOT NULL GROUP BY 1
    ) sub_vip_post_delivery_refund_cycle_hours
    WHERE 1=1
    
    
    
    GROUP BY 1
    

)


SELECT
    period_start AS metric_date,
    dimension_name,
    dimension_value,
    metric_name,
    metric_category,
    value
FROM (

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_order_cancellation_rate
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_payment_failure_rate
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_avg_basket_size_units
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_low_stock_sku_count
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_active_catalog_avg_price
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_vip_customer_share_pct
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_return_approval_turnaround_hours
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_refund_resolution_time_days
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_avg_transit_time_days
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_net_revenue_after_refunds
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_rolling_7d_return_rate_spike
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_top_10_velocity_sku_stockout_exposure
    UNION ALL

    SELECT period_start, dimension_name, dimension_value, metric_name, metric_category, value FROM cte_vip_post_delivery_refund_cycle_hours
    

) final_results
ORDER BY metric_name, metric_date, dimension_value;
