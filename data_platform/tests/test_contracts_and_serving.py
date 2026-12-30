"""Pure-stdlib unit tests verifying contracts, Iceberg v2 DDL generation, Hybrid validator, and QueryBackend."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_PLATFORM_ROOT = REPO_ROOT / "data_platform"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(DATA_PLATFORM_ROOT / "hybrid") not in sys.path:
    sys.path.insert(0, str(DATA_PLATFORM_ROOT / "hybrid"))

from contract_validator import validate_all_contracts
from data_platform.contracts.iceberg_ddl_generator import generate_all_ddl
from data_platform.serving import SUPPORTED_BACKENDS, build_query_backend, validate_read_only_sql
from services.query_backend import get_query_backend


class TestContractsAndServing(unittest.TestCase):
    def test_all_contracts_valid(self) -> None:
        errors = validate_all_contracts()
        self.assertEqual(errors, [], f"Contract errors: {errors}")

    def test_iceberg_v2_ddl_generation_all_clouds(self) -> None:
        aws_ddl = generate_all_ddl("aws", "s3://bkt-aws/warehouse", "glue_catalog")
        self.assertIn("'format-version'='2'", aws_ddl)
        self.assertIn("glue_catalog.silver.fact_orders", aws_ddl)

        dbx_ddl = generate_all_ddl("databricks", "s3://bkt-dbx/warehouse", "ecommerce_ops_dev")
        self.assertIn("USING ICEBERG", dbx_ddl)
        self.assertIn("ecommerce_ops_dev.silver.dim_customers_scd2", dbx_ddl)

        sf_ddl = generate_all_ddl("snowflake", "s3://bkt-sf/warehouse", "ECOMMERCE_OPS_DEV")
        self.assertIn("CREATE ICEBERG TABLE", sf_ddl)
        self.assertIn("EXTERNAL_VOLUME = 'ecommerce_iceberg_vol'", sf_ddl)

    def test_query_backend_factory_all_supported(self) -> None:
        for name in SUPPORTED_BACKENDS:
            backend = build_query_backend(name)
            self.assertEqual(backend.backend_name, name)
        with self.assertRaises(ValueError):
            build_query_backend("unsupported_engine")

    def test_app_bridge_returns_requested_backend(self) -> None:
        self.assertEqual(get_query_backend("athena").backend_name, "athena")
        self.assertEqual(get_query_backend("databricks_sql").backend_name, "databricks_sql")
        self.assertEqual(get_query_backend("snowflake").backend_name, "snowflake")
        self.assertEqual(get_query_backend("postgres").backend_name, "postgres")

    def test_query_backend_read_only_guardrails(self) -> None:
        self.assertTrue(validate_read_only_sql("SELECT * FROM gold.obt_order_360 LIMIT 10").startswith("SELECT"))
        self.assertTrue(validate_read_only_sql("WITH x AS (SELECT 1 AS a) SELECT * FROM x").startswith("WITH"))
        for bad in [
            "",
            "DELETE FROM silver.fact_orders WHERE order_id = 1",
            "DROP TABLE gold.obt_order_360",
            "SELECT * FROM silver.fact_orders; DELETE FROM silver.fact_orders",
            "MERGE INTO silver.fact_orders USING s ON 1=1",
        ]:
            with self.assertRaises(ValueError, msg=f"Should reject: {bad}"):
                validate_read_only_sql(bad)


if __name__ == "__main__":
    unittest.main()
