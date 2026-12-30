{{
  config(
    unique_key='table_name',
    table_type='iceberg',
    format='parquet',
    table_properties={'format-version': '2', 'write.merge.mode': 'copy-on-write'}
  )
}}

-- Exposes live data freshness so ECommerceOps-Agent can communicate data lag to operators.
SELECT 'silver.fact_orders' AS table_name, 'silver' AS layer, MAX(_event_ts) AS max_event_ts, MAX(_ingested_at) AS last_pipeline_run_ts, 2 AS sla_minutes, CURRENT_TIMESTAMP AS _checked_at FROM {{ source('silver', 'fact_orders') }}
UNION ALL
SELECT 'silver.fact_order_items', 'silver', MAX(_event_ts), MAX(_ingested_at), 2, CURRENT_TIMESTAMP FROM {{ source('silver', 'fact_order_items') }}
UNION ALL
SELECT 'silver.fact_shipments', 'silver', MAX(_event_ts), MAX(_ingested_at), 10, CURRENT_TIMESTAMP FROM {{ source('silver', 'fact_shipments') }}
UNION ALL
SELECT 'silver.snap_inventory', 'silver', MAX(updated_at), MAX(_ingested_at), 25, CURRENT_TIMESTAMP FROM {{ source('silver', 'snap_inventory') }}
UNION ALL
SELECT 'silver.dim_customers_scd2', 'silver', MAX(valid_from_ts), MAX(_ingested_at), 1500, CURRENT_TIMESTAMP FROM {{ source('silver', 'dim_customers_scd2') }}
UNION ALL
SELECT 'silver.dim_products_scd2', 'silver', MAX(valid_from_ts), MAX(_ingested_at), 1500, CURRENT_TIMESTAMP FROM {{ source('silver', 'dim_products_scd2') }}
UNION ALL
SELECT 'silver.fact_returns', 'silver', MAX(created_at), MAX(_ingested_at), 90, CURRENT_TIMESTAMP FROM {{ source('silver', 'fact_returns') }}
UNION ALL
SELECT 'silver.fact_refunds', 'silver', MAX(created_at), MAX(_ingested_at), 90, CURRENT_TIMESTAMP FROM {{ source('silver', 'fact_refunds') }}
