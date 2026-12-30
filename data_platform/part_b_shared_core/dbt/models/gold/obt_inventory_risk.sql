{{
  config(
    unique_key=['sku', 'warehouse', 'snapshot_date'],
    table_type='iceberg',
    format='parquet',
    partitioned_by=['day(snapshot_date)', 'warehouse'],
    table_properties={'format-version': '2', 'write.merge.mode': 'copy-on-write'}
  )
}}

WITH velocity_7d AS (
    SELECT
        oi.sku,
        SUM(oi.quantity) / 7.0 AS avg_daily_units_7d
    FROM {{ source('silver', 'fact_order_items') }} oi
    WHERE oi.order_date >= {{ lookback_start_date(7) }}
    GROUP BY oi.sku
),
latest_date AS (
    SELECT MAX(snapshot_date) AS max_snapshot_date
    FROM {{ source('silver', 'snap_inventory') }}
)
SELECT
    inv.sku,
    inv.warehouse,
    inv.snapshot_date,
    p.product_name,
    p.category,
    p.price,
    inv.stock_qty,
    inv.reorder_level,
    COALESCE(v.avg_daily_units_7d, 0) AS avg_daily_units_7d,
    CASE
        WHEN COALESCE(v.avg_daily_units_7d, 0) > 0 THEN ROUND(inv.stock_qty / v.avg_daily_units_7d, 1)
        ELSE NULL
    END AS estimated_days_of_supply,
    CASE WHEN inv.stock_qty <= inv.reorder_level THEN TRUE ELSE FALSE END AS stockout_risk_flag,
    CASE
        WHEN inv.stock_qty <= inv.reorder_level THEN ROUND(COALESCE(v.avg_daily_units_7d, 0) * p.price, 2)
        ELSE 0
    END AS daily_revenue_at_risk,
    CASE WHEN inv.snapshot_date = ld.max_snapshot_date THEN TRUE ELSE FALSE END AS is_latest_snapshot,
    CURRENT_TIMESTAMP AS _data_as_of_ts
FROM {{ source('silver', 'snap_inventory') }} inv
CROSS JOIN latest_date ld
LEFT JOIN {{ source('silver', 'dim_products_scd2') }} p
    ON inv.product_id = p.product_id AND p.is_current = TRUE
LEFT JOIN velocity_7d v ON inv.sku = v.sku
{% if is_incremental() %}
WHERE inv.snapshot_date >= {{ lookback_start_date(var('lookback_days')) }}
{% endif %}
