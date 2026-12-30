"""Shared Gold dbt runner for the Hybrid 80/20 architecture.

Validates contracts first, then runs the shared `part_b_shared_core/dbt` Gold models
against the chosen cloud target (`athena_aws` | `databricks_uc` | `snowflake_iceberg`).
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

DATA_PLATFORM_ROOT = Path(__file__).resolve().parents[2]
DBT_DIR = DATA_PLATFORM_ROOT / "part_b_shared_core" / "dbt"
HYBRID_DIR = DATA_PLATFORM_ROOT / "hybrid"
if str(HYBRID_DIR) not in sys.path:
    sys.path.insert(0, str(HYBRID_DIR))

from contract_validator import validate_all_contracts

TARGET_MAP = {
    "aws": "athena_aws",
    "databricks": "databricks_uc",
    "snowflake": "snowflake_iceberg",
}


def run_gold(cloud: str, dry_run: bool = True) -> list[str]:
    errors = validate_all_contracts()
    if errors:
        raise RuntimeError(f"Contract validation failed before Gold dbt run: {errors}")

    target = TARGET_MAP[cloud]
    cmd = ["dbt", "build", "--target", target, "--profiles-dir", str(DBT_DIR), "--project-dir", str(DBT_DIR)]
    if not dry_run:
        env = {**os.environ, "DBT_TARGET": target}
        subprocess.run(cmd, check=True, env=env)
    return cmd


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cloud", choices=["aws", "databricks", "snowflake"], required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    print("Command:", " ".join(run_gold(args.cloud, dry_run=not args.execute)))


if __name__ == "__main__":
    main()
