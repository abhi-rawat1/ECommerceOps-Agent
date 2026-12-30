"""Iceberg v2 table maintenance routines (small file compaction, manifests, snapshot expiry, orphan cleanup).

Run on schedule to keep streaming Merge-on-Read Silver tables and Gold OBTs fast and cost-efficient.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def run_iceberg_maintenance(
    spark: Any,
    catalog_name: str,
    table_fqn: str,
    strategy: str = "binpack",
    sort_order: str | None = None,
    target_file_size_bytes: int = 134217728,
    snapshot_retention_days: int = 7,
    orphan_min_age_days: int = 3,
) -> None:
    """Execute standard Iceberg v2 maintenance procedures idempotently."""
    if strategy == "sort" and sort_order:
        spark.sql(
            f"CALL {catalog_name}.system.rewrite_data_files("
            f"table => '{table_fqn}', "
            f"strategy => 'sort', "
            f"sort_order => '{sort_order}', "
            f"options => map('target-file-size-bytes', '{target_file_size_bytes}', "
            f"'min-input-files', '5'))"
        )
    else:
        spark.sql(
            f"CALL {catalog_name}.system.rewrite_data_files("
            f"table => '{table_fqn}', "
            f"strategy => 'binpack', "
            f"options => map('target-file-size-bytes', '{target_file_size_bytes}', "
            f"'min-input-files', '5'))"
        )

    # Compact tiny manifest lists so query planning stays sub-second
    spark.sql(f"CALL {catalog_name}.system.rewrite_manifests(table => '{table_fqn}')")

    # Expire snapshots older than retention window (keep minimum 5 snapshots for safe rollback)
    expire_ts = (datetime.now(timezone.utc) - timedelta(days=snapshot_retention_days)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    spark.sql(
        f"CALL {catalog_name}.system.expire_snapshots("
        f"table => '{table_fqn}', "
        f"older_than => TIMESTAMP '{expire_ts}', "
        f"retain_last => 5)"
    )

    # Safely remove orphan files older than >= 3 days so active streaming writers are never deleted
    orphan_ts = (datetime.now(timezone.utc) - timedelta(days=max(orphan_min_age_days, 3))).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    spark.sql(
        f"CALL {catalog_name}.system.remove_orphan_files("
        f"table => '{table_fqn}', "
        f"older_than => TIMESTAMP '{orphan_ts}')"
    )
