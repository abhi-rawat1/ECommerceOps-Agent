# Hybrid Architecture (80/20 Sweet Spot)

Combines the best of **Part B** and **Part C**:
- **Shared (100% reused)**: `data_platform/contracts/` (schemas, DQ rules, canonical semantic metrics), `part_b_shared_core/dbt/` (Gold OBTs + KPI marts + tests), and `data_platform/serving/` (`QueryBackend`).
- **Cloud-Native (best-of-breed ingestion & streaming)**: delegates Bronze/Silver ingestion to `part_c_cloud_native/{aws_native,databricks_native,snowflake_native}/`.
- **Conformance Layer**: `shared_gold_dbt/silver_conformance_views.sql` aligns minor engine column differences (such as Databricks DLT `__START_AT`/`__END_AT` vs `valid_from_ts`/`valid_to_ts`).

```bash
# 1. Validate shared contracts across all clouds
python3 data_platform/hybrid/contract_validator.py

# 2. Preview cloud-native ingest plan (dry-run by default)
python3 data_platform/hybrid/ingest_wrappers/aws_ingest_runner.py --env dev

# 3. Preview shared Gold dbt build command
python3 data_platform/hybrid/shared_gold_dbt/run_hybrid_gold.py --cloud snowflake
```
