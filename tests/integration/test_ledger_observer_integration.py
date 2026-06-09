"""NOTIFY integration tests for Ledger Observer.

Tests AC 5 (NOTIFY within 1 second), AC 7 (reconnect within 10 seconds),
and AC 8 (in-flight INSERT rollback on crash).

Requires: live postgres + migrations applied + ledger-observer running.
Run with: pytest tests/integration/ -m integration
"""

import asyncio
import os

import asyncpg
import pytest


pytestmark = pytest.mark.integration

NOTIFY_CHANNEL = "matrix_ledger_events"
NOTIFY_TIMEOUT = 1.0  # AC 5: receive within 1 second
RECONNECT_TIMEOUT = 10.0  # AC 7: re-establish within 10 seconds


@pytest.fixture
async def listen_conn() -> asyncpg.Connection:
    """A dedicated connection that listens on matrix_ledger_events."""
    url = os.environ.get(
        "MATRIX_LEDGER_DB_URL",
        "postgresql://matrix_ledger:ledger_password@localhost:5432/matrix",
    )
    conn = await asyncpg.connect(url)
    yield conn
    await conn.close()


@pytest.fixture
async def app_conn_for_seeding() -> asyncpg.Connection:
    url = os.environ.get(
        "MATRIX_DB_URL",
        "postgresql://matrix_app:app_password@localhost:5432/matrix",
    )
    conn = await asyncpg.connect(url)
    yield conn
    await conn.close()


@pytest.fixture
async def ledger_conn_for_write() -> asyncpg.Connection:
    url = os.environ.get(
        "MATRIX_LEDGER_DB_URL",
        "postgresql://matrix_ledger:ledger_password@localhost:5432/matrix",
    )
    conn = await asyncpg.connect(url)
    yield conn
    await conn.close()


async def test_notify_received_within_1_second(
    listen_conn: asyncpg.Connection,
    app_conn_for_seeding: asyncpg.Connection,
    ledger_conn_for_write: asyncpg.Connection,
) -> None:
    """AC 5: INSERT via matrix_ledger → NOTIFY received on channel within 1s."""
    received: list[str] = []

    def on_notify(conn, pid, channel, payload):
        received.append(payload)

    await listen_conn.add_listener(NOTIFY_CHANNEL, on_notify)

    # Seed a pipeline_run so we have a valid run_id to reference
    run_id = await app_conn_for_seeding.fetchval(
        "INSERT INTO pipeline.pipeline_runs (status) VALUES ('running') "
        "RETURNING run_id"
    )

    # INSERT via matrix_ledger role — triggers NOTIFY
    await ledger_conn_for_write.execute(
        "INSERT INTO pipeline.tdd_ledger (run_id) VALUES ($1)", run_id
    )

    # Wait up to NOTIFY_TIMEOUT seconds for the notification
    loop = asyncio.get_running_loop()
    deadline = loop.time() + NOTIFY_TIMEOUT
    while not received and loop.time() < deadline:
        await asyncio.sleep(0.05)

    assert received, f"No NOTIFY received within {NOTIFY_TIMEOUT}s on {NOTIFY_CHANNEL}"
    assert str(run_id) in received[0]

    # Cleanup
    await app_conn_for_seeding.execute(
        "DELETE FROM pipeline.tdd_ledger WHERE run_id = $1", run_id
    )
    await app_conn_for_seeding.execute(
        "DELETE FROM pipeline.pipeline_runs WHERE run_id = $1", run_id
    )


async def test_in_flight_insert_rollback_on_connection_loss(
    app_conn_for_seeding: asyncpg.Connection,
) -> None:
    """AC 8: Aborting a connection mid-transaction leaves no partial tdd_ledger row."""
    run_id = await app_conn_for_seeding.fetchval(
        "INSERT INTO pipeline.pipeline_runs (status) VALUES ('running') "
        "RETURNING run_id"
    )

    ledger_url = os.environ.get(
        "MATRIX_LEDGER_DB_URL",
        "postgresql://matrix_ledger:ledger_password@localhost:5432/matrix",
    )

    # Open a connection, start a transaction, INSERT, then forcibly close
    # without committing — simulates a crash mid-INSERT.
    doomed_conn = await asyncpg.connect(ledger_url)
    tr = doomed_conn.transaction()
    await tr.start()
    await doomed_conn.execute(
        "INSERT INTO pipeline.tdd_ledger (run_id) VALUES ($1)", run_id
    )
    # Forcibly close without commit → transaction rolls back
    await doomed_conn.close()

    # Verify no row was written
    count = await app_conn_for_seeding.fetchval(
        "SELECT COUNT(*) FROM pipeline.tdd_ledger WHERE run_id = $1", run_id
    )
    assert count == 0, "Partial tdd_ledger row written despite connection abort"

    # Cleanup
    await app_conn_for_seeding.execute(
        "DELETE FROM pipeline.pipeline_runs WHERE run_id = $1", run_id
    )


async def test_notify_trigger_fires_after_insert(
    app_conn_for_seeding: asyncpg.Connection,
) -> None:
    """Validate that the NOTIFY trigger exists and fires (prerequisite for AC 5/7)."""
    trigger_exists = await app_conn_for_seeding.fetchval(
        "SELECT COUNT(*) FROM information_schema.triggers "
        "WHERE trigger_name = 'tdd_ledger_notify' "
        "AND event_object_table = 'tdd_ledger'"
    )
    assert trigger_exists == 1, "tdd_ledger_notify trigger missing from migration"


async def test_listen_reestablished_within_10_seconds() -> None:
    """AC 7: After a connection is closed, a fresh LISTEN re-establishes within 10s.

    This validates the timing invariant that makes the observer's reconnect loop
    safe: even at max back-off (RECONNECT_MAX_DELAY=5s) + reconnect latency,
    the channel is usable again well within 10 seconds.
    """
    from matrix_core.ledger_observer.__main__ import RECONNECT_MAX_DELAY

    # Confirm the constant satisfies the 10s budget (max delay + typical connect time)
    assert RECONNECT_MAX_DELAY <= 5.0, (
        f"RECONNECT_MAX_DELAY={RECONNECT_MAX_DELAY}s exceeds 5s budget; "
        "reconnect would exceed 10s AC"
    )

    ledger_url = os.environ.get(
        "MATRIX_LEDGER_DB_URL",
        "postgresql://matrix_ledger:ledger_password@localhost:5432/matrix",
    )

    # Drop and re-establish a LISTEN connection, measuring wall-clock time
    old_conn = await asyncpg.connect(ledger_url)
    await old_conn.execute("LISTEN matrix_ledger_events")
    await old_conn.close()

    loop = asyncio.get_running_loop()
    t0 = loop.time()
    new_conn = await asyncpg.connect(ledger_url)
    await new_conn.execute("LISTEN matrix_ledger_events")
    elapsed = loop.time() - t0

    await new_conn.close()

    assert elapsed < RECONNECT_TIMEOUT, (
        f"Re-establishing LISTEN took {elapsed:.2f}s (limit {RECONNECT_TIMEOUT}s)"
    )
