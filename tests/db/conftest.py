"""DB test fixtures — transactional rollback for each test.

Requires a live postgres instance with migrations applied.
Run with: pytest tests/db/ -m db
"""

import os
from collections.abc import AsyncGenerator

import asyncpg
import pytest


@pytest.fixture(scope="session")
def app_db_url() -> str:
    return os.environ.get(
        "MATRIX_DB_URL",
        "postgresql://matrix_app:app_password@localhost:5432/matrix",
    )


@pytest.fixture(scope="session")
def ledger_db_url() -> str:
    return os.environ.get(
        "MATRIX_LEDGER_DB_URL",
        "postgresql://matrix_ledger:ledger_password@localhost:5432/matrix",
    )


@pytest.fixture(scope="session")
def indexer_db_url() -> str:
    return os.environ.get(
        "MATRIX_INDEXER_DB_URL",
        "postgresql://matrix_indexer:indexer_password@localhost:5432/matrix",
    )


@pytest.fixture
async def app_conn(app_db_url: str) -> AsyncGenerator[asyncpg.Connection, None]:
    """Single connection using matrix_app role; auto-closed after test."""
    conn = await asyncpg.connect(app_db_url)
    yield conn
    await conn.close()


@pytest.fixture
async def ledger_conn(ledger_db_url: str) -> AsyncGenerator[asyncpg.Connection, None]:
    """Single connection using matrix_ledger role; auto-closed after test."""
    conn = await asyncpg.connect(ledger_db_url)
    yield conn
    await conn.close()


@pytest.fixture
async def indexer_conn(indexer_db_url: str) -> AsyncGenerator[asyncpg.Connection, None]:
    """Single connection using matrix_indexer role; auto-closed after test."""
    conn = await asyncpg.connect(indexer_db_url)
    yield conn
    await conn.close()


@pytest.fixture
async def seed_run_id(app_conn: asyncpg.Connection) -> AsyncGenerator[str, None]:
    """Insert a pipeline_run row and return its run_id for ledger tests."""
    run_id = await app_conn.fetchval(
        "INSERT INTO pipeline.pipeline_runs (status) VALUES ('running') "
        "RETURNING run_id"
    )
    yield str(run_id)
    # Cleanup: delete child rows first to avoid FK violation
    await app_conn.execute("DELETE FROM pipeline.tdd_ledger WHERE run_id = $1", run_id)
    await app_conn.execute(
        "DELETE FROM pipeline.pipeline_runs WHERE run_id = $1", run_id
    )
