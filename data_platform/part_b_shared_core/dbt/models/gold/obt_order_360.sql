{{
  config(
    unique_key='order_id',
    table_type='iceberg',
    format='parquet',
    partitioned_by=['day(order_date)'],
    table_properties={'format-version': '2', 'write.merge.mode': 'copy-on-write'}
  )
}}

-- Agent-friendly One Big Table (OBT): reduces 5-table LLM joins to 1 table lookup.
WITH order_items_agg AS (
    SELECT
        order_id,
        COUNT(*) AS line_item_count,
        SUM(quantity) AS total_units,
        SUM(quantity * unit_price) AS items_gross_amount
    FROM {{ source('silver', 'fact_order_items') }}
    GROUP BY order_id
),
latest_shipment AS (
    SELECT
        order_id,
        shipment_id,
        carrier,
        tracking_number,
        shipped_at,
        delivered_at,
        status AS shipment_status
    FROM (
        SELECT *,
               ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY COALESCE(delivered_at, shipped_at) DESC) AS rn
        FROM {{ source('silver', 'fact_shipments') }}
    ) s
    WHERE rn = 1
),
latest_return AS (
    SELECT
        order_id,
        return_id,
        return_reason,
        status AS return_status,
        created_at AS return_created_at,
        approved_at AS return_approved_at,
        resolved_at AS return_resolved_at
    FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY created_at DESC) AS rn
        FROM {{ source('silver', 'fact_returns') }}
    ) r
    WHERE rn = 1
),
latest_refund AS (
    SELECT
        order_id,
        refund_id,
        refund_amount,
        status AS refund_status,
        created_at AS refund_created_at,
        resolved_at AS refund_resolved_at
    FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY created_at DESC) AS rn
        FROM {{ source('silver', 'fact_refunds') }}
    ) rf
    WHERE rn = 1
)
SELECT
    o.order_id,
    o.customer_id,
    c.region AS customer_region,
    c.customer_tier AS customer_tier_at_order,
    o.order_date,
    o.total_amount,
    o.status AS order_status,
    o.payment_status,
    o.shipping_status,
    o.region,
    COALESCE(oi.line_item_count, 0) AS line_item_count,
    COALESCE(oi.total_units, 0) AS total_units,
    COALESCE(oi.items_gross_amount, 0) AS items_gross_amount,
    CASE
        WHEN ABS(o.total_amount - COALESCE(oi.items_gross_amount, 0)) > 0.05 THEN TRUE
        ELSE FALSE
    END AS dq_total_mismatch_flag,
    sh.shipment_id,
    sh.carrier,
    sh.tracking_number,
    sh.shipped_at,
    sh.delivered_at,
    sh.shipment_status,
    ret.return_id,
    ret.return_reason,
    ret.return_status,
    rf.refund_id,
    rf.refund_amount,
    rf.refund_status,
    CURRENT_TIMESTAMP AS _data_as_of_ts
FROM {{ source('silver', 'fact_orders') }} o
LEFT JOIN {{ source('silver', 'dim_customers_scd2') }} c
    ON o.customer_id = c.customer_id
   AND o.order_date >= c.valid_from_ts
   AND (o.order_date < c.valid_to_ts OR c.valid_to_ts IS NULL)
LEFT JOIN order_items_agg oi ON o.order_id = oi.order_id
LEFT JOIN latest_shipment sh ON o.order_id = sh.order_id
LEFT JOIN latest_return ret ON o.order_id = ret.order_id
LEFT JOIN latest_refund rf ON o.order_id = rf.order_id
{% if is_incremental() %}
WHERE o.order_date >= {{ lookback_start_date(var('lookback_days')) }}
{% endif %}
