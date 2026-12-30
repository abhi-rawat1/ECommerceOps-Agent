"""Pure, cloud-agnostic PySpark transforms for the Medallion pipeline.

Zero cloud SDK imports: works identically on AWS Glue/EMR, Databricks Jobs,
and containerized Spark (e.g., Snowpark Container Services).
Enforces:
  - Standardized Bronze envelope metadata
  - Deterministic idempotency keys (no random UUIDs on merges)
  - Deduplication by latest (_event_ts, _ingested_at)
  - Tier normalization ('VIP' -> 'Platinum')
  - Critical vs warning DQ splitting (quarantine never silently drops rows)
  - Idempotent MERGE INTO for Silver SCD Type 1 and SCD Type 2
"""
from __future__ import annotations

from typing import Any


def add_bronze_envelope(
    df: Any,
    source_system: str,
    batch_id: str,
    pk_cols: list[str],
    event_ts_col: str = "updated_at",
) -> Any:
    """Attach canonical Bronze audit & idempotency envelope columns."""
    from pyspark.sql import functions as F

    key_exprs = [F.coalesce(F.col(c).cast("string"), F.lit("__NULL__")) for c in pk_cols]
    event_ts = F.coalesce(F.col(event_ts_col).cast("timestamp"), F.current_timestamp())

    return (
        df.withColumn("_source_system", F.lit(source_system))
        .withColumn("_batch_id", F.lit(batch_id))
        .withColumn("_event_ts", event_ts)
        .withColumn("_ingested_at", F.current_timestamp())
        .withColumn(
            "_ingest_id",
            F.sha2(F.concat_ws("||", F.lit(source_system), *key_exprs, event_ts.cast("string")), 256),
        )
        .withColumn("_ingest_date", F.to_date(F.col("_ingested_at")))
    )


def deduplicate_latest(df: Any, business_pk_cols: list[str]) -> Any:
    """Keep the newest record per business primary key for idempotent MERGE."""
    from pyspark.sql import Window
    from pyspark.sql import functions as F

    window = Window.partitionBy(*business_pk_cols).orderBy(
        F.col("_event_ts").desc_nulls_last(),
        F.col("_ingested_at").desc_nulls_last(),
    )
    return (
        df.withColumn("_rn", F.row_number().over(window))
        .filter(F.col("_rn") == 1)
        .drop("_rn")
    )


def normalize_customer_tier(df: Any) -> Any:
    """Standardize legacy 'VIP' alias to canonical 'Platinum' tier."""
    from pyspark.sql import functions as F

    return df.withColumn(
        "customer_tier",
        F.when(F.upper(F.trim(F.col("customer_tier"))) == "VIP", F.lit("Platinum"))
        .otherwise(F.initcap(F.trim(F.col("customer_tier")))),
    )


def compute_row_hash(df: Any, tracked_cols: list[str]) -> Any:
    """Compute deterministic SHA-256 hash over SCD2-tracked attribute columns."""
    from pyspark.sql import functions as F

    exprs = [F.coalesce(F.col(c).cast("string"), F.lit("__NULL__")) for c in tracked_cols]
    return df.withColumn("row_hash", F.sha2(F.concat_ws("||", *exprs), 256))


def split_dq_quarantine(
    df: Any,
    critical_exprs: list[str],
    warning_exprs: list[tuple[str, str]] | None = None,
) -> tuple[Any, Any]:
    """Split a DataFrame into (valid_df, quarantined_df) using SQL boolean expressions.

    Critical failures go to Silver DQ quarantine with reason codes.
    Warning failures stay in Silver tagged in `_dq_warning_flags`.
    """
    from pyspark.sql import functions as F

    if not critical_exprs:
        valid_mask = F.lit(True)
    else:
        valid_mask = F.expr(" AND ".join(f"COALESCE(({expr}), FALSE)" for expr in critical_exprs))

    valid_df = df.filter(valid_mask)
    quarantined_df = (
        df.filter(~valid_mask)
        .withColumn("_quarantined_at", F.current_timestamp())
        .withColumn("_dq_error_expr", F.lit(" AND ".join(critical_exprs)))
    )

    if warning_exprs:
        flags = [
            F.when(~F.expr(f"COALESCE(({expr}), FALSE)"), F.lit(rule_id))
            for rule_id, expr in warning_exprs
        ]
        valid_df = valid_df.withColumn("_dq_warning_flags", F.concat_ws(",", *flags))
    else:
        valid_df = valid_df.withColumn("_dq_warning_flags", F.lit(""))

    return valid_df, quarantined_df


def merge_scd1_iceberg(
    spark: Any,
    source_df: Any,
    target_table: str,
    pk_cols: list[str],
    watermark_col: str = "_event_ts",
) -> None:
    """Idempotent Iceberg v2 MERGE INTO for SCD Type 1 facts (orders, order_items, shipments, returns, refunds)."""
    source_df.createOrReplaceTempView("_incoming_scd1")
    on_clause = " AND ".join(f"t.{c} = s.{c}" for c in pk_cols)
    cols = source_df.columns
    update_set = ", ".join(f"t.{c} = s.{c}" for c in cols if c not in pk_cols)
    insert_cols = ", ".join(cols)
    insert_vals = ", ".join(f"s.{c}" for c in cols)

    spark.sql(f"""
        MERGE INTO {target_table} AS t
        USING _incoming_scd1 AS s
        ON {on_clause}
        WHEN MATCHED AND s.{watermark_col} >= t.{watermark_col} THEN
            UPDATE SET {update_set}
        WHEN NOT MATCHED THEN
            INSERT ({insert_cols}) VALUES ({insert_vals})
    """)


def merge_scd2_iceberg(
    spark: Any,
    source_df: Any,
    target_table: str,
    pk_col: str,
    tracked_cols: list[str],
) -> None:
    """Idempotent Iceberg v2 SCD Type 2 MERGE for batch dimensions (customers, products).

    Step 1: Expire currently active target rows whose `row_hash` changed.
    Step 2: Insert new version rows (for both changed and brand-new entities).
    """
    from pyspark.sql import functions as F

    hashed_src = compute_row_hash(source_df, tracked_cols).withColumn(
        "valid_from_ts", F.coalesce(F.col("_event_ts"), F.current_timestamp())
    )
    hashed_src.createOrReplaceTempView("_incoming_scd2")

    # Expire changed active rows
    spark.sql(f"""
        MERGE INTO {target_table} AS t
        USING _incoming_scd2 AS s
        ON t.{pk_col} = s.{pk_col} AND t.is_current = true
        WHEN MATCHED AND t.row_hash <> s.row_hash AND s.valid_from_ts >= t.valid_from_ts THEN
            UPDATE SET
                t.valid_to_ts = s.valid_from_ts,
                t.is_current = false
    """)

    # Insert new & changed current rows
    existing_cols = [c for c in hashed_src.columns]
    cols_list = ", ".join(existing_cols + ["valid_to_ts", "is_current"])
    vals_list = ", ".join([f"s.{c}" for c in existing_cols] + ["CAST(NULL AS TIMESTAMP)", "true"])

    spark.sql(f"""
        INSERT INTO {target_table} ({cols_list})
        SELECT {vals_list}
        FROM _incoming_scd2 s
        LEFT JOIN {target_table} t
          ON t.{pk_col} = s.{pk_col} AND t.is_current = true
        WHERE t.{pk_col} IS NULL OR t.row_hash <> s.row_hash
    """)


def build_inventory_snapshot_write(
    spark: Any,
    source_df: Any,
    target_table: str,
) -> None:
    """Upsert periodic inventory snapshot by (inventory_id, snapshot_date) keeping daily history."""
    from pyspark.sql import functions as F

    prepared = source_df.withColumn("snapshot_date", F.to_date(F.col("updated_at")))
    deduped = deduplicate_latest(prepared, ["inventory_id", "snapshot_date"])
    merge_scd1_iceberg(spark, deduped, target_table, pk_cols=["inventory_id", "snapshot_date"])
