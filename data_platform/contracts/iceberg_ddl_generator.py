"""Generate Iceberg v2 DDL statements from shared JSON contracts.

Works with stdlib only so CI and local checks can run without cloud SDKs.
Supports three cloud-specific catalog dialects:
  - aws:        Spark/Glue Data Catalog Iceberg v2 DDL
  - databricks: Unity Catalog External/Managed Iceberg v2 DDL
  - snowflake:  Snowflake-Managed Iceberg v2 DDL (External Volume on S3)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

CONTRACTS_DIR = Path(__file__).resolve().parent

_TYPE_MAP = {
    "aws": {
        "int": "INT",
        "long": "BIGINT",
        "string": "STRING",
        "decimal(12,2)": "DECIMAL(12,2)",
        "timestamp": "TIMESTAMP",
        "date": "DATE",
        "boolean": "BOOLEAN",
    },
    "databricks": {
        "int": "INT",
        "long": "BIGINT",
        "string": "STRING",
        "decimal(12,2)": "DECIMAL(12,2)",
        "timestamp": "TIMESTAMP",
        "date": "DATE",
        "boolean": "BOOLEAN",
    },
    "snowflake": {
        "int": "INT",
        "long": "BIGINT",
        "string": "STRING",
        "decimal(12,2)": "NUMBER(12,2)",
        "timestamp": "TIMESTAMP_NTZ",
        "date": "DATE",
        "boolean": "BOOLEAN",
    },
}


def load_feed_catalog() -> dict[str, Any]:
    return json.loads((CONTRACTS_DIR / "feed_catalog.json").read_text(encoding="utf-8"))


def load_schema(schema_rel_path: str) -> dict[str, Any]:
    return json.loads((CONTRACTS_DIR / schema_rel_path).read_text(encoding="utf-8"))


def _format_column(col: dict[str, Any], cloud: str) -> str:
    col_type = _TYPE_MAP[cloud][col["type"]]
    null_clause = "" if col.get("nullable", True) else " NOT NULL"
    return f"  {col['name']} {col_type}{null_clause}"


def generate_silver_iceberg_ddl(
    feed: dict[str, Any],
    cloud: str,
    s3_warehouse_uri: str,
    catalog_prefix: str = "",
    external_volume: str = "ecommerce_iceberg_vol",
) -> str:
    if cloud not in _TYPE_MAP:
        raise ValueError(f"Unsupported cloud dialect: {cloud}")

    schema = load_schema(feed["schema_file"])
    table_name = f"{catalog_prefix}.{feed['silver_table']}" if catalog_prefix else feed["silver_table"]
    columns_sql = [_format_column(col, cloud) for col in schema["columns"]]

    if "SCD Type 2" in feed["scd_pattern"]:
        columns_sql.extend([
            f"  valid_from_ts {_TYPE_MAP[cloud]['timestamp']} NOT NULL",
            f"  valid_to_ts {_TYPE_MAP[cloud]['timestamp']}",
            f"  is_current {_TYPE_MAP[cloud]['boolean']} NOT NULL",
            f"  row_hash {_TYPE_MAP[cloud]['string']} NOT NULL",
        ])

    columns_sql.extend([
        f"  _ingest_id {_TYPE_MAP[cloud]['string']} NOT NULL",
        f"  _source_system {_TYPE_MAP[cloud]['string']} NOT NULL",
        f"  _event_ts {_TYPE_MAP[cloud]['timestamp']}",
        f"  _ingested_at {_TYPE_MAP[cloud]['timestamp']} NOT NULL",
        f"  _dq_warning_flags {_TYPE_MAP[cloud]['string']}",
    ])

    partitions = feed.get("silver_partition_keys", [])
    write_mode = feed.get("silver_write_mode", "copy-on-write")
    target_bytes = 134217728 if write_mode == "merge-on-read" else 268435456
    layer, bare_table = feed["silver_table"].split(".", 1)
    base_location = f"{s3_warehouse_uri.rstrip('/')}/{layer}/{bare_table}"

    cols_block = ",\n".join(columns_sql)

    if cloud == "snowflake":
        return (
            f"CREATE ICEBERG TABLE IF NOT EXISTS {table_name} (\n"
            f"{cols_block}\n"
            f")\n"
            f"  CATALOG = 'SNOWFLAKE'\n"
            f"  EXTERNAL_VOLUME = '{external_volume}'\n"
            f"  BASE_LOCATION = '{layer}/{bare_table}/';\n"
        )

    partition_clause = f"\nPARTITIONED BY ({', '.join(partitions)})" if partitions else ""
    props = [
        "'format-version'='2'",
        "'write.format.default'='parquet'",
        f"'write.target-file-size-bytes'='{target_bytes}'",
        f"'write.merge.mode'='{write_mode}'",
        f"'write.update.mode'='{write_mode}'",
        f"'write.delete.mode'='{write_mode}'",
        "'history.expire.max-snapshot-age-ms'='604800000'",
    ]
    if cloud == "databricks":
        props.append("'write.parquet.compression-codec'='zstd'")
        props_block = ",\n  ".join(props)
        return (
            f"CREATE TABLE IF NOT EXISTS {table_name} (\n"
            f"{cols_block}\n"
            f")\n"
            f"USING ICEBERG{partition_clause}\n"
            f"LOCATION '{base_location}'\n"
            f"TBLPROPERTIES (\n  {props_block}\n);\n"
        )

    props_block = ",\n  ".join(props)
    return (
        f"CREATE TABLE IF NOT EXISTS {table_name} (\n"
        f"{cols_block}\n"
        f")\n"
        f"USING iceberg{partition_clause}\n"
        f"LOCATION '{base_location}'\n"
        f"TBLPROPERTIES (\n  {props_block}\n);\n"
    )


def generate_all_ddl(cloud: str, s3_warehouse_uri: str, catalog_prefix: str = "") -> str:
    catalog = load_feed_catalog()
    statements = [
        f"-- Generated Iceberg v2 Silver DDL for cloud={cloud}",
        f"-- Warehouse: {s3_warehouse_uri}",
        "",
    ]
    for feed in catalog["feeds"]:
        statements.append(generate_silver_iceberg_ddl(feed, cloud, s3_warehouse_uri, catalog_prefix))
    return "\n".join(statements)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Iceberg v2 DDL from contracts")
    parser.add_argument("--cloud", choices=["aws", "databricks", "snowflake"], required=True)
    parser.add_argument("--warehouse", required=True, help="s3://<bucket>/warehouse")
    parser.add_argument("--catalog-prefix", default="", help="Optional catalog prefix (e.g. glue_catalog)")
    args = parser.parse_args()
    print(generate_all_ddl(args.cloud, args.warehouse, args.catalog_prefix))


if __name__ == "__main__":
    main()
