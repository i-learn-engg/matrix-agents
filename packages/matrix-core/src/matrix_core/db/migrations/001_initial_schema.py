"""001_initial_schema: pipeline + index schemas, roles, tables, NOTIFY trigger.

Revision: 001
Create Date: 2026-06-09
"""

import os

from alembic import op

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Schemas ──────────────────────────────────────────────────────────────
    op.execute("CREATE SCHEMA IF NOT EXISTS pipeline")
    op.execute("CREATE SCHEMA IF NOT EXISTS index_store")  # 'index' is a reserved word

    # ── Extensions ───────────────────────────────────────────────────────────
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")  # gen_random_uuid()
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")  # pgvector (Phase 1.6)

    # ── DB Roles ─────────────────────────────────────────────────────────────
    # Use DO blocks to make role creation idempotent.
    app_pw = os.environ.get("MATRIX_APP_PASSWORD", "app_password")
    ledger_pw = os.environ.get("MATRIX_LEDGER_PASSWORD", "ledger_password")
    indexer_pw = os.environ.get("MATRIX_INDEXER_PASSWORD", "indexer_password")

    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'matrix_app') THEN
                CREATE ROLE matrix_app WITH LOGIN PASSWORD '{app_pw}';
            END IF;
        END $$
    """)
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'matrix_ledger') THEN
                CREATE ROLE matrix_ledger WITH LOGIN PASSWORD '{ledger_pw}';
            END IF;
        END $$
    """)
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'matrix_indexer') THEN
                CREATE ROLE matrix_indexer WITH LOGIN PASSWORD '{indexer_pw}';
            END IF;
        END $$
    """)

    # ── pipeline.pipeline_runs ────────────────────────────────────────────────
    op.execute("""
        CREATE TABLE IF NOT EXISTS pipeline.pipeline_runs (
            run_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            status      VARCHAR(50)  NOT NULL DEFAULT 'pending',
            build_mode  VARCHAR(20)  NOT NULL DEFAULT 'greenfield',
            stack_name  VARCHAR(100),
            requirements_hash VARCHAR(64),
            error       TEXT
        )
    """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_pipeline_runs_status ON pipeline.pipeline_runs(status)"
    )

    # ── pipeline.tdd_ledger ───────────────────────────────────────────────────
    op.execute("""
        CREATE TABLE IF NOT EXISTS pipeline.tdd_ledger (
            ledger_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            run_id              UUID NOT NULL
                REFERENCES pipeline.pipeline_runs(run_id),
            coding_agent_id     VARCHAR(255),
            recorded_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            test_snapshot       JSONB,
            mutation_kill_count INTEGER,
            coverage_percent    DECIMAL(5,2)
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS idx_tdd_ledger_run_id ON pipeline.tdd_ledger(run_id)")

    # ── pipeline.agent_audit_logs ─────────────────────────────────────────────
    op.execute("""
        CREATE TABLE IF NOT EXISTS pipeline.agent_audit_logs (
            log_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            run_id          UUID NOT NULL
                REFERENCES pipeline.pipeline_runs(run_id),
            agent_id        VARCHAR(255) NOT NULL,
            agent_version   VARCHAR(50),
            prompt_hash     VARCHAR(64),
            skill_hashes    JSONB,
            recorded_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            verdict         VARCHAR(50),
            reasoning       TEXT
        )
    """)

    # ── pipeline.hitl_checkpoints ─────────────────────────────────────────────
    op.execute("""
        CREATE TABLE IF NOT EXISTS pipeline.hitl_checkpoints (
            checkpoint_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            run_id          UUID NOT NULL
                REFERENCES pipeline.pipeline_runs(run_id),
            status          VARCHAR(50) NOT NULL DEFAULT 'pending',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            resolved_at     TIMESTAMPTZ,
            decision        TEXT
        )
    """)

    # ── pipeline.intent_registry ──────────────────────────────────────────────
    op.execute("""
        CREATE TABLE IF NOT EXISTS pipeline.intent_registry (
            intent_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            run_id          UUID NOT NULL
                REFERENCES pipeline.pipeline_runs(run_id),
            lock_held_until TIMESTAMPTZ
        )
    """)

    # ── NOTIFY trigger on tdd_ledger ─────────────────────────────────────────
    # Fires pg_notify('matrix_ledger_events', run_id) after every INSERT.
    # The ledger-observer process LISTENs on this channel.
    op.execute("""
        CREATE OR REPLACE FUNCTION pipeline.notify_ledger_insert()
        RETURNS trigger AS $$
        BEGIN
            PERFORM pg_notify('matrix_ledger_events', NEW.run_id::text);
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        DROP TRIGGER IF EXISTS tdd_ledger_notify ON pipeline.tdd_ledger;
        CREATE TRIGGER tdd_ledger_notify
        AFTER INSERT ON pipeline.tdd_ledger
        FOR EACH ROW EXECUTE FUNCTION pipeline.notify_ledger_insert()
    """)

    # ── index_store schema (Phase 1.6 placeholder) ────────────────────────────
    op.execute("""
        CREATE TABLE IF NOT EXISTS index_store.code_index (
            index_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            repo_identifier VARCHAR(255),
            commit_sha      VARCHAR(64),
            structural_json JSONB,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS index_store.estate_catalog (
            catalog_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            project_name    VARCHAR(255),
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)

    # ── Grant / Revoke: role separation ──────────────────────────────────────
    # matrix_app: full pipeline.* access EXCEPT tdd_ledger
    op.execute("GRANT USAGE ON SCHEMA pipeline TO matrix_app")
    op.execute("GRANT ALL ON ALL TABLES IN SCHEMA pipeline TO matrix_app")
    op.execute("REVOKE ALL ON pipeline.tdd_ledger FROM matrix_app")

    # matrix_ledger: INSERT-only on tdd_ledger; nothing else
    op.execute("GRANT USAGE ON SCHEMA pipeline TO matrix_ledger")
    op.execute("GRANT INSERT ON pipeline.tdd_ledger TO matrix_ledger")
    op.execute("REVOKE UPDATE, DELETE ON pipeline.tdd_ledger FROM matrix_ledger")

    # matrix_indexer: index_store schema only; no pipeline access
    op.execute("GRANT USAGE ON SCHEMA index_store TO matrix_indexer")
    op.execute("GRANT ALL ON ALL TABLES IN SCHEMA index_store TO matrix_indexer")
    op.execute("REVOKE USAGE ON SCHEMA pipeline FROM matrix_indexer")


def downgrade() -> None:
    # Drop in reverse dependency order
    op.execute("DROP TRIGGER IF EXISTS tdd_ledger_notify ON pipeline.tdd_ledger")
    op.execute("DROP FUNCTION IF EXISTS pipeline.notify_ledger_insert()")

    for table in [
        "pipeline.intent_registry",
        "pipeline.hitl_checkpoints",
        "pipeline.agent_audit_logs",
        "pipeline.tdd_ledger",
        "pipeline.pipeline_runs",
        "index_store.code_index",
        "index_store.estate_catalog",
    ]:
        op.execute(f"DROP TABLE IF EXISTS {table}")

    op.execute("DROP SCHEMA IF EXISTS pipeline CASCADE")
    op.execute("DROP SCHEMA IF EXISTS index_store CASCADE")

    for role in ("matrix_app", "matrix_ledger", "matrix_indexer"):
        op.execute(f"DROP ROLE IF EXISTS {role}")
