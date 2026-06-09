"""Ledger Observer entrypoint.

Lifecycle:
  1. Crash recovery: mark any 'running' pipeline_runs as 'failed'
  2. LISTEN on 'matrix_ledger_events' channel
  3. On notification: INSERT snapshot into tdd_ledger inside a transaction
  4. On connection loss: reconnect with exponential back-off (target: <10s)
"""

import asyncio
import os
from typing import Any

import asyncpg
import structlog
from dotenv import load_dotenv

from matrix_core.db.connection import get_ledger_pool

load_dotenv()

logger = structlog.get_logger(__name__)

NOTIFY_CHANNEL = "matrix_ledger_events"
RECONNECT_INITIAL_DELAY = 1.0  # seconds
RECONNECT_MAX_DELAY = 5.0  # seconds — keeps re-establish window <10s
RECONNECT_BACKOFF_FACTOR = 2.0

# Tracks in-flight notification tasks so they are not silently GC'd on shutdown.
_active_tasks: set[asyncio.Task[None]] = set()


async def crash_recovery(app_url: str) -> None:
    """On startup: mark any 'running' builds as 'failed'.

    These builds lost ledger coverage when the observer crashed.
    Uses matrix_app role because pipeline_runs is outside tdd_ledger.
    """
    conn = await asyncpg.connect(app_url)
    try:
        result = await conn.execute(
            "UPDATE pipeline.pipeline_runs "
            "SET status = 'failed', error = 'ledger_observer_crash' "
            "WHERE status = 'running'"
        )
        try:
            rows_affected = int(result.split()[-1])
        except (ValueError, AttributeError, IndexError):
            rows_affected = -1
            logger.warning("crash_recovery_parse_error", raw_result=str(result))
        if rows_affected != 0:
            logger.warning(
                "crash_recovery_complete",
                runs_failed=rows_affected,
                reason="ledger_observer_restarted_with_running_builds",
            )
        else:
            logger.info("crash_recovery_complete", runs_failed=0)
    finally:
        await conn.close()


async def handle_notification(run_id: str) -> None:
    """Insert a ledger snapshot for the notified run.

    Uses the shared ledger pool (INSERT-only role). Wrapped in a transaction:
    if the connection drops mid-INSERT the transaction rolls back automatically
    — no partial rows are written (AC 8).
    """
    pool = await get_ledger_pool()
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                # Stub snapshot: full implementation in Story 5.4
                await conn.execute(
                    "INSERT INTO pipeline.tdd_ledger (run_id, test_snapshot) VALUES ($1, $2)",
                    run_id,
                    "{}",
                )
                logger.info("ledger_entry_written", run_id=run_id)
    except Exception as exc:
        # AC 8: log missed cycle; structlog writes to stderr by default.
        logger.error("ledger_cycle_missed", run_id=run_id, error=str(exc))


async def listen_loop(app_url: str, ledger_url: str) -> None:
    """Main LISTEN loop with automatic reconnect on connection loss."""
    delay = RECONNECT_INITIAL_DELAY
    while True:
        listen_conn: asyncpg.Connection | None = None
        try:
            listen_conn = await asyncpg.connect(ledger_url)
            logger.info("observer_connected", channel=NOTIFY_CHANNEL)
            delay = RECONNECT_INITIAL_DELAY  # reset back-off on successful connect

            queue: asyncio.Queue[str] = asyncio.Queue()

            def _enqueue(connection: Any, pid: Any, channel: Any, payload: str) -> None:
                queue.put_nowait(payload)

            await listen_conn.add_listener(NOTIFY_CHANNEL, _enqueue)
            logger.info("observer_listening", channel=NOTIFY_CHANNEL)

            while True:
                run_id = await queue.get()
                task = asyncio.create_task(handle_notification(run_id))
                _active_tasks.add(task)
                task.add_done_callback(_active_tasks.discard)

        except (asyncpg.PostgresConnectionFailedError, OSError) as exc:
            logger.warning(
                "observer_connection_lost",
                error=str(exc),
                reconnect_in=delay,
            )
        except Exception as exc:
            logger.error("observer_unexpected_error", error=str(exc))
        finally:
            if listen_conn is not None and not listen_conn.is_closed():
                try:
                    await listen_conn.close()
                except Exception:
                    pass

        await asyncio.sleep(delay)
        delay = min(delay * RECONNECT_BACKOFF_FACTOR, RECONNECT_MAX_DELAY)


async def main() -> None:
    app_url = os.environ["MATRIX_DB_URL"]
    ledger_url = os.environ["MATRIX_LEDGER_DB_URL"]

    logger.info("ledger_observer_starting")
    await crash_recovery(app_url)
    await listen_loop(app_url, ledger_url)


if __name__ == "__main__":
    asyncio.run(main())
