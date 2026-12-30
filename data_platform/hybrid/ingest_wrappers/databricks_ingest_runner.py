"""Hybrid Databricks ingest runner: triggers native Lakeflow DLT pipeline after contract validation."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HYBRID_ROOT = Path(__file__).resolve().parents[1]
if str(HYBRID_ROOT) not in sys.path:
    sys.path.insert(0, str(HYBRID_ROOT))

from contract_validator import validate_all_contracts


def dispatch_databricks_dlt(pipeline_id: str, dry_run: bool = True) -> dict[str, str]:
    errors = validate_all_contracts()
    if errors:
        raise RuntimeError(f"Contract validation failed before Databricks ingest: {errors}")

    plan = {"pipeline_id": pipeline_id, "mode": "dry_run" if dry_run else "triggered", "broker": "kafka"}
    if dry_run:
        return plan

    import urllib.request
    import json

    host = os.environ["DATABRICKS_HOST"].rstrip("/")
    token = os.environ["DATABRICKS_TOKEN"]
    req = urllib.request.Request(
        f"{host}/api/2.0/pipelines/{pipeline_id}/updates",
        data=json.dumps({"full_refresh": False}).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        plan["response"] = resp.read().decode("utf-8")
    return plan


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pipeline-id", required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    print(dispatch_databricks_dlt(args.pipeline_id, dry_run=not args.execute))


if __name__ == "__main__":
    main()
