"""Cloud adapters package for Part B shared core."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ecommerce_shared.ports import CloudConfig


def load_cloud_config(cloud: str) -> CloudConfig:
    cfg_path = Path(__file__).resolve().parents[3] / "config" / f"{cloud}.json"
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    return CloudConfig(
        cloud=raw["cloud"],
        env=raw["env"],
        catalog_name=raw["catalog_name"],
        catalog_type=raw["catalog_type"],
        s3_bucket=raw["s3_bucket"],
        s3_warehouse_uri=raw["s3_warehouse_uri"],
        s3_landing_uri=raw["s3_landing_uri"],
        s3_checkpoint_uri=raw["s3_checkpoint_uri"],
        s3_quarantine_uri=raw["s3_quarantine_uri"],
        raw=raw,
    )


def build_adapters(cloud: str) -> tuple[CloudConfig, Any, Any, Any, Any]:
    """Factory returning (config, session_provider, catalog_adapter, source_adapter, telemetry_adapter)."""
    config = load_cloud_config(cloud)
    if cloud == "aws":
        from ecommerce_shared.adapters.aws_adapter import AwsGlueIcebergAdapter

        adapter = AwsGlueIcebergAdapter(config)
    elif cloud == "databricks":
        from ecommerce_shared.adapters.databricks_adapter import DatabricksUcIcebergAdapter

        adapter = DatabricksUcIcebergAdapter(config)
    elif cloud == "snowflake":
        from ecommerce_shared.adapters.snowflake_adapter import SnowflakeIcebergAdapter

        adapter = SnowflakeIcebergAdapter(config)
    else:
        raise ValueError(f"Unsupported cloud: {cloud}")
    return config, adapter, adapter, adapter, adapter
