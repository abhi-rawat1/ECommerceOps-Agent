-- Unity Catalog Governance: PII Tags, Dynamic Column Masking & Read-Only Agent Grants

ALTER CATALOG ecommerce_ops_dev SET TAGS ('project' = 'ecommerce-ops', 'table_format' = 'iceberg_v2');

CREATE OR REPLACE FUNCTION ecommerce_ops_dev.gold.mask_email(email_val STRING)
RETURNS STRING
RETURN CASE
  WHEN is_account_group_member('ops_managers') THEN email_val
  ELSE concat(left(coalesce(email_val, ''), 2), '***@***')
END;

ALTER TABLE ecommerce_ops_dev.silver.silver_dim_customers_scd2
  ALTER COLUMN email SET MASK ecommerce_ops_dev.gold.mask_email;

-- Least-privilege read-only access for ECommerceOps-Agent
GRANT USE CATALOG ON CATALOG ecommerce_ops_dev TO `ecommerce_agent_readonly`;
GRANT USE SCHEMA ON SCHEMA ecommerce_ops_dev.gold TO `ecommerce_agent_readonly`;
GRANT SELECT ON SCHEMA ecommerce_ops_dev.gold TO `ecommerce_agent_readonly`;
