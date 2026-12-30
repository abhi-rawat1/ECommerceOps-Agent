import os
import re
from pathlib import Path

from sqlalchemy import text

from services.db import engine

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SQL_SCHEMA_PATH = PROJECT_ROOT / "sql" / "ecommerce_schema.sql"
SQL_PATH = PROJECT_ROOT / "sql" / "seed_ecommerce_large.sql"
MIGRATIONS_DIR = PROJECT_ROOT / "migrations"


def schema_ddl_only(schema_script: str) -> str:
    """Keep table definitions here; the generated large seed owns the dataset rows."""
    return re.split(r"(?im)^\s*INSERT\s+INTO\b", schema_script, maxsplit=1)[0].rstrip()


def ensure_schema_and_seed():
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS ecommerce;"))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS ecommerce.schema_migrations (
                version VARCHAR(255) PRIMARY KEY,
                applied_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        has_history = conn.execute(text("""
            SELECT EXISTS (SELECT 1 FROM ecommerce.schema_migrations)
        """)).scalar()
        if not has_history:
            baseline_checks = {
                "001_create_user_and_approval_tables.sql": (
                    "ecommerce.support_users",
                    "ecommerce.approval_requests",
                ),
                "002_create_agent_memory_tables.sql": (
                    "ecommerce.agent_sessions",
                    "ecommerce.agent_conversation_turns",
                    "ecommerce.agent_workflow_state",
                    "ecommerce.agent_memories",
                ),
                "003_create_feedback_loop_tables.sql": (
                    "ecommerce.agent_feedback",
                    "ecommerce.agent_evaluator_jobs",
                    "ecommerce.agent_embedding_cache",
                    "ecommerce.agent_golden_examples",
                ),
                "004_feedback_stages_and_evidence.sql": (
                    "ecommerce.agent_request_evidence",
                ),
            }
            for version, relations in baseline_checks.items():
                relations_exist = all(
                    conn.execute(
                        text("SELECT to_regclass(:relation) IS NOT NULL"),
                        {"relation": relation},
                    ).scalar()
                    for relation in relations
                )
                if relations_exist:
                    conn.execute(text("""
                        INSERT INTO ecommerce.schema_migrations (version) VALUES (:version)
                        ON CONFLICT (version) DO NOTHING
                    """), {"version": version})

    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    for migration in migration_files:
        with engine.begin() as conn:
            already_applied = conn.execute(text("""
                SELECT 1 FROM ecommerce.schema_migrations WHERE version = :version
            """), {"version": migration.name}).first()
            if already_applied:
                continue
            conn.execute(text(migration.read_text(encoding="utf-8")))
            conn.execute(text("""
                INSERT INTO ecommerce.schema_migrations (version) VALUES (:version)
            """), {"version": migration.name})
    
    schema_script = schema_ddl_only(SQL_SCHEMA_PATH.read_text(encoding="utf-8"))
    with engine.begin() as conn:
        conn.execute(text(schema_script))
    
    seed_script = SQL_PATH.read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.execute(text(seed_script))
    print("E-commerce schema, migrations, and seed data loaded successfully.")


if __name__ == "__main__":
    ensure_schema_and_seed()
