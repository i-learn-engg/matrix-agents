"""Root test conftest — shared fixtures for all test suites."""

import os

import pytest


@pytest.fixture(scope="session")
def matrix_db_url() -> str:
    return os.environ.get(
        "MATRIX_DB_URL",
        "postgresql://matrix_app:app_password@localhost:5432/matrix",
    )


@pytest.fixture(scope="session")
def matrix_ledger_url() -> str:
    return os.environ.get(
        "MATRIX_LEDGER_DB_URL",
        "postgresql://matrix_ledger:ledger_password@localhost:5432/matrix",
    )


@pytest.fixture(scope="session")
def matrix_indexer_url() -> str:
    return os.environ.get(
        "MATRIX_INDEXER_DB_URL",
        "postgresql://matrix_indexer:indexer_password@localhost:5432/matrix",
    )
