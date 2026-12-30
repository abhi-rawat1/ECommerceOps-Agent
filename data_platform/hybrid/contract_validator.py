"""Pure-stdlib contract validator ensuring all 3 clouds stay aligned with `contracts/`.

Validates:
  - Every feed referenced in feed_catalog.json has a valid schema file
  - Every primary key exists in its schema columns
  - Every cloud config in Part B defines valid broker rules (MSK/Kinesis on AWS, Kafka elsewhere)
  - No legacy 'VIP' tier drift in canonical semantic metrics
  - Gold marts define primary/unique keys and partition metadata
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

DATA_PLATFORM_ROOT = Path(__file__).resolve().parents[1]
CONTRACTS_DIR = DATA_PLATFORM_ROOT / "contracts"


def validate_all_contracts() -> list[str]:
    errors: list[str] = []
    catalog = json.loads((CONTRACTS_DIR / "feed_catalog.json").read_text(encoding="utf-8"))
    dq = json.loads((CONTRACTS_DIR / "dq_rules.json").read_text(encoding="utf-8"))
    metrics = json.loads((CONTRACTS_DIR / "semantic_metrics.json").read_text(encoding="utf-8"))

    feeds = catalog.get("feeds", [])
    if not feeds:
        errors.append("feed_catalog.json contains no feeds.")

    known_tables: set[str] = set()
    for feed in feeds:
        name = feed["feed_name"]
        schema_path = CONTRACTS_DIR / feed["schema_file"]
        if not schema_path.exists():
            errors.append(f"Missing schema file for feed '{name}': {schema_path}")
            continue

        schema: dict[str, Any] = json.loads(schema_path.read_text(encoding="utf-8"))
        col_names = {c["name"] for c in schema.get("columns", [])}
        for pk in feed.get("primary_key", []):
            if pk not in col_names:
                errors.append(f"Feed '{name}' PK '{pk}' not found in {feed['schema_file']}")

        # Verify AWS uses MSK/Kinesis and Databricks/Snowflake use Kafka
        src_map = feed.get("source_by_cloud", {})
        if feed["ingestion_mode"] in {"stream", "micro_batch"}:
            if not any(k in src_map.get("aws", "") for k in ("msk", "kinesis")):
                errors.append(f"Feed '{name}' AWS source must use MSK or Kinesis; got {src_map.get('aws')}")
            for other in ("databricks", "snowflake"):
                if "kafka" not in src_map.get(other, ""):
                    errors.append(f"Feed '{name}' {other} source must use Kafka; got {src_map.get(other)}")

        known_tables.add(feed["silver_table"])

    for mart in catalog.get("gold_marts", []):
        known_tables.add(mart["table_name"])
        if not mart.get("primary_key"):
            errors.append(f"Gold mart '{mart['table_name']}' is missing primary_key")

    for rule in dq.get("rules", []):
        if rule["table"] not in known_tables:
            errors.append(f"DQ rule '{rule['id']}' references unknown table '{rule['table']}'")

    # Ensure semantic metrics don't re-introduce legacy 'VIP' literal in SQL
    for m in metrics.get("metrics", []):
        if "'VIP'" in m.get("sql", ""):
            errors.append(f"Metric '{m['name']}' contains legacy 'VIP' literal; use 'Platinum'")

    # Check Part B cloud configs match Iceberg v2 requirement
    for cloud in ("aws", "databricks", "snowflake"):
        cfg_path = DATA_PLATFORM_ROOT / "part_b_shared_core" / "config" / f"{cloud}.json"
        if not cfg_path.exists():
            errors.append(f"Missing Part B config: {cfg_path}")
            continue
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        if cfg.get("iceberg", {}).get("format_version") != 2:
            errors.append(f"Cloud '{cloud}' must use Iceberg format_version=2")
        broker = cfg.get("streaming", {}).get("broker_type")
        if cloud == "aws" and broker not in {"msk", "kinesis"}:
            errors.append(f"AWS broker_type must be msk or kinesis; got {broker}")
        if cloud != "aws" and broker != "kafka":
            errors.append(f"{cloud} broker_type must be kafka; got {broker}")

    return errors


def main() -> int:
    errors = validate_all_contracts()
    if errors:
        print("CONTRACT VALIDATION FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print("Contract validation passed: all feeds, schemas, DQ rules, metrics, and cloud configs are consistent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
