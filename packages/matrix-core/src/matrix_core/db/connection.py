"""Role-separated asyncpg connection pools.

Three roles enforce the ledger-isolation security model at the DB layer:
  matrix_app    — pipeline read/write; CANNOT touch tdd_ledger
  matrix_ledger — INSERT-only on tdd_ledger (ledger-observer process)
  matrix_indexer — index_store schema only (Phase 1.6)
"""

import asyncio
import os

import asyncpg
import structlog

logger = structlog.get_logger(__name__)

_app_pool: asyncpg.Pool | None = None
_ledger_pool: asyncpg.Pool | None = None
_indexer_pool: asyncpg.Pool | None = None

# Per-pool locks prevent duplicate creation under concurrent async callers.
_app_pool_lock = asyncio.Lock()
_ledger_pool_lock = asyncio.Lock()
_indexer_pool_lock = asyncio.Lock()


async def get_app_pool() -> asyncpg.Pool:
    """Return (or lazily create) the matrix_app connection pool."""
    global _app_pool
    async with _app_pool_lock:
        if _app_pool is None:
            url = os.environ["MATRIX_DB_URL"]
            _app_pool = await asyncpg.create_pool(url, min_size=2, max_size=10)
            logger.info("db_pool_created", role="matrix_app")
    return _app_pool


async def get_ledger_pool() -> asyncpg.Pool:
    """Return (or lazily create) the matrix_ledger connection pool.

    This pool has INSERT-only access on pipeline.tdd_ledger.
    Used exclusively by the ledger-observer process.
    """
    global _ledger_pool
    async with _ledger_pool_lock:
        if _ledger_pool is None:
            url = os.environ["MATRIX_LEDGER_DB_URL"]
            _ledger_pool = await asyncpg.create_pool(url, min_size=1, max_size=5)
            logger.info("db_pool_created", role="matrix_ledger")
    return _ledger_pool


async def get_indexer_pool() -> asyncpg.Pool:
    """Return (or lazily create) the matrix_indexer connection pool.

    Access is restricted to the index_store schema (Phase 1.6).
    """
    global _indexer_pool
    async with _indexer_pool_lock:
        if _indexer_pool is None:
            url = os.environ["MATRIX_INDEXER_DB_URL"]
            _indexer_pool = await asyncpg.create_pool(url, min_size=1, max_size=5)
            logger.info("db_pool_created", role="matrix_indexer")
    return _indexer_pool


async def close_all_pools() -> None:
    """Close all open pools on shutdown."""
    global _app_pool, _ledger_pool, _indexer_pool
    for pool, name in (
        (_app_pool, "matrix_app"),
        (_ledger_pool, "matrix_ledger"),
        (_indexer_pool, "matrix_indexer"),
    ):
        if pool is not None:
            await pool.close()
            logger.info("db_pool_closed", role=name)
    _app_pool = _ledger_pool = _indexer_pool = None
