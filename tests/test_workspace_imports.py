"""RED: Workspace import smoke tests — fail until packages are installed."""


def test_matrix_core_importable():
    import matrix_core  # noqa: F401


def test_matrix_cli_importable():
    import matrix_cli  # noqa: F401


def test_matrix_core_has_structlog():
    import matrix_core  # noqa: F401
    import structlog

    logger = structlog.get_logger()
    assert logger is not None
