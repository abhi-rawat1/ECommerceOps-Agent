"""Hybrid AWS ingest runner: dispatches native AWS ingestion jobs after contract validation.

Reuses:
  - data_platform/contracts/ (via contract_validator.py)
  - part_c_cloud_native/aws_native/ (Glue 5.0 + MSK/Kinesis + Managed Flink SQL)
Then triggers shared dbt Gold build via hybrid/shared_gold_dbt/run_hybrid_gold.py.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HYBRID_ROOT = Path(__file__).resolve().parents[1]
if str(HYBRID_ROOT) not in sys.path:
    sys.path.insert(0, str(HYBRID_ROOT))

from contract_validator import validate_all_contracts


def dispatch_aws_native_ingest(env: str, dry_run: bool = True) -> dict[str, list[str]]:
    errors = validate_all_contracts()
    if errors:
        raise RuntimeError(f"Contract validation failed before AWS ingest: {errors}")

    plan = {
        "batch_daily": [f"glue_job:ecommerce-{env}-customers", f"glue_job:ecommerce-{env}-products"],
        "batch_hourly": [f"glue_job:ecommerce-{env}-returns", f"glue_job:ecommerce-{env}-refunds"],
        "microbatch_5m": [f"glue_job:ecommerce-{env}-shipments-5m"],
        "microbatch_15m": [f"glue_job:ecommerce-{env}-inventory-15m"],
        "streaming_sub_minute": [f"flink_app:ecommerce-{env}-orders-items"],
    }
    if dry_run:
        return plan

    import boto3

    glue = boto3.client("glue")
    for group in ("batch_daily", "batch_hourly", "microbatch_5m", "microbatch_15m"):
        for item in plan[group]:
            job_name = item.split(":", 1)[1]
            glue.start_job_run(JobName=job_name)
    return plan


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", default="dev")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    print(dispatch_aws_native_ingest(args.env, dry_run=not args.execute))


if __name__ == "__main__":
    main()
