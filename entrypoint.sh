#!/bin/bash
set -e

echo "[entrypoint] Running Alembic migrations..."
cd /app/packages/matrix-core
uv run alembic upgrade head

echo "[entrypoint] Migrations complete. matrix-core idling (pipeline_api added in Story 1.7)..."
exec sleep infinity
