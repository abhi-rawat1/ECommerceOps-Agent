# ECommerceOps-Agent — Multi-Cloud Medallion Data Platform

Implements **all three architectural approaches** side-by-side inside `data_platform/` using **Apache Iceberg v2**, **independent S3 buckets**, and **cloud-specific catalogs** (Glue/S3 Tables, Unity Catalog, Snowflake-managed Iceberg), plus a **pluggable `QueryBackend`** so `ECommerceOps-Agent` can query PostgreSQL, Athena, Databricks SQL, or Snowflake directly.

## Directory Guide

| Folder | Approach | Description |
|---|---|---|
| [`contracts/`](contracts/) | Shared | Canonical schemas, feed catalog, DQ rules, semantic metrics (fixes `VIP` → `Platinum`), and Iceberg v2 DDL generator |
| [`part_b_shared_core/`](part_b_shared_core/README.md) | **Part B (Single Codebase)** | Hexagonal Ports & Adapters PySpark core + Iceberg v2 maintenance + multi-target dbt Gold |
| [`part_c_cloud_native/`](part_c_cloud_native/README.md) | **Part C (Cloud-Native)** | Separate best-of-breed implementations for AWS (Flink/Glue), Databricks (Auto Loader/DLT), and Snowflake (Snowpipe Streaming/Dynamic Tables) |
| [`hybrid/`](hybrid/README.md) | **Hybrid (80/20)** | Shared contracts + cloud-native ingestion + thin conformance views + shared dbt Gold runner |
| [`infra/`](infra/README.md) | IaC | Modular Terraform packages deploying independent S3 + IAM + catalog/compute per cloud |
| [`serving/`](serving/) | Consumption | Pluggable read-only `QueryBackend` (`postgres`, `athena`, `databricks_sql`, `snowflake`) bridged via [`../services/query_backend.py`](../services/query_backend.py) |
| [`docs/FEED_MATRIX.md`](docs/FEED_MATRIX.md) | Docs | Full tabular matrix (Frequency, SCD Pattern, Refresh Strategy, Partition Keys, Primary/Unique Keys) |

## Quick Local Validation (no cloud creds required)

```bash
# Validate all contracts, schemas, DQ rules, and cloud configs
python3 data_platform/hybrid/contract_validator.py

# Generate Iceberg v2 DDL for any cloud dialect
python3 data_platform/contracts/iceberg_ddl_generator.py --cloud aws --warehouse s3://my-bucket/warehouse
python3 data_platform/contracts/iceberg_ddl_generator.py --cloud databricks --warehouse s3://my-bucket/warehouse
python3 data_platform/contracts/iceberg_ddl_generator.py --cloud snowflake --warehouse s3://my-bucket/warehouse

# Run stdlib contract & QueryBackend unit tests
python3 -m unittest discover -s data_platform/tests -v
```
