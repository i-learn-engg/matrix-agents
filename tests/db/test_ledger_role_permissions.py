"""L1: matrix_app role CANNOT INSERT, UPDATE, or DELETE on tdd_ledger.

These tests enforce the DB-layer ledger isolation boundary.
AC 2 from Story 1.1.
"""

import pytest
import asyncpg


pytestmark = pytest.mark.db


@pytest.mark.integration
async def test_matrix_app_cannot_insert_tdd_ledger(
    app_conn: asyncpg.Connection, seed_run_id: str
) -> None:
    """matrix_app INSERT on tdd_ledger raises InsufficientPrivilegeError (L1)."""
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app_conn.execute(
            "INSERT INTO pipeline.tdd_ledger (run_id) VALUES ($1)",
            seed_run_id,
        )


@pytest.mark.integration
async def test_matrix_app_cannot_update_tdd_ledger(
    app_conn: asyncpg.Connection, seed_run_id: str
) -> None:
    """matrix_app UPDATE on tdd_ledger raises InsufficientPrivilegeError."""
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app_conn.execute(
            "UPDATE pipeline.tdd_ledger SET coverage_percent = 100 WHERE run_id = $1",
            seed_run_id,
        )


@pytest.mark.integration
async def test_matrix_app_cannot_delete_tdd_ledger(
    app_conn: asyncpg.Connection, seed_run_id: str
) -> None:
    """matrix_app DELETE on tdd_ledger raises InsufficientPrivilegeError."""
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app_conn.execute(
            "DELETE FROM pipeline.tdd_ledger WHERE run_id = $1",
            seed_run_id,
        )


@pytest.mark.integration
async def test_matrix_app_can_read_pipeline_runs(
    app_conn: asyncpg.Connection,
) -> None:
    """Sanity: matrix_app CAN SELECT from pipeline_runs (not blocked)."""
    rows = await app_conn.fetch("SELECT run_id FROM pipeline.pipeline_runs LIMIT 1")
    assert isinstance(rows, list)


@pytest.mark.integration
async def test_matrix_ledger_cannot_access_other_tables(
    ledger_conn: asyncpg.Connection,
) -> None:
    """matrix_ledger cannot SELECT from pipeline_runs (AC 3 — no other table access)."""
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await ledger_conn.fetch("SELECT run_id FROM pipeline.pipeline_runs LIMIT 1")


@pytest.mark.integration
async def test_matrix_indexer_cannot_access_pipeline_schema(
    indexer_conn: asyncpg.Connection,
) -> None:
    """matrix_indexer cannot access any pipeline.* table (AC 4)."""
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await indexer_conn.fetch("SELECT run_id FROM pipeline.pipeline_runs LIMIT 1")


@pytest.mark.integration
async def test_matrix_ledger_cannot_select_tdd_ledger(
    ledger_conn: asyncpg.Connection,
) -> None:
    """matrix_ledger has INSERT-only on tdd_ledger — SELECT must be denied (AC 3)."""
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await ledger_conn.fetch("SELECT ledger_id FROM pipeline.tdd_ledger LIMIT 1")
