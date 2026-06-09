"""L4: matrix_ledger role can INSERT but NOT UPDATE or DELETE tdd_ledger.

These tests enforce the append-only invariant at the DB layer.
AC 3 from Story 1.1.
"""

import pytest
import asyncpg


pytestmark = pytest.mark.db


@pytest.mark.integration
async def test_matrix_ledger_can_insert_tdd_ledger(
    ledger_conn: asyncpg.Connection,
    app_conn: asyncpg.Connection,
    seed_run_id: str,
) -> None:
    """matrix_ledger CAN INSERT into tdd_ledger (its only permitted operation)."""
    await ledger_conn.execute(
        "INSERT INTO pipeline.tdd_ledger (run_id) VALUES ($1)",
        seed_run_id,
    )
    # Verify the row exists (using app_conn since ledger cannot SELECT)
    count = await app_conn.fetchval(
        "SELECT COUNT(*) FROM pipeline.tdd_ledger WHERE run_id = $1",
        seed_run_id,
    )
    assert count >= 1
    # Cleanup
    await app_conn.execute(
        "DELETE FROM pipeline.tdd_ledger WHERE run_id = $1", seed_run_id
    )


@pytest.mark.integration
async def test_matrix_ledger_cannot_update_tdd_ledger(
    ledger_conn: asyncpg.Connection, seed_run_id: str
) -> None:
    """matrix_ledger UPDATE on tdd_ledger raises InsufficientPrivilegeError (L4)."""
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await ledger_conn.execute(
            "UPDATE pipeline.tdd_ledger SET coverage_percent = 0 WHERE run_id = $1",
            seed_run_id,
        )


@pytest.mark.integration
async def test_matrix_ledger_cannot_delete_tdd_ledger(
    ledger_conn: asyncpg.Connection, seed_run_id: str
) -> None:
    """matrix_ledger DELETE on tdd_ledger raises InsufficientPrivilegeError (L4)."""
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await ledger_conn.execute(
            "DELETE FROM pipeline.tdd_ledger WHERE run_id = $1",
            seed_run_id,
        )


@pytest.mark.integration
async def test_matrix_indexer_can_access_index_store(
    indexer_conn: asyncpg.Connection,
) -> None:
    """matrix_indexer CAN access index_store schema tables (AC 4 — positive case)."""
    rows = await indexer_conn.fetch(
        "SELECT index_id FROM index_store.code_index LIMIT 1"
    )
    assert isinstance(rows, list)
