"""Logging setup: INFO for cv-flow's own stage lines, quiet HTTP clients, no secrets in output."""

import logging
from collections.abc import Iterator

import pytest

from cvflow.app.logs import configure_logging


@pytest.fixture(autouse=True)
def _restore_root() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


def test_info_is_on_and_http_clients_are_quiet() -> None:
    configure_logging(secrets=[])
    assert logging.getLogger().level == logging.INFO
    # httpx logs every request URL at INFO, and a Telegram bot URL carries the token.
    for name in ("httpx", "httpcore", "apscheduler"):
        assert logging.getLogger(name).level >= logging.WARNING


def test_secrets_are_redacted_from_every_line() -> None:
    configure_logging(secrets=["123456:SECRET-token", ""])
    handler = logging.getLogger().handlers[-1]
    record = logging.LogRecord(
        "x", logging.WARNING, __file__, 1,
        "GET https://api.telegram.org/bot%s/getMe failed", ("123456:SECRET-token",), None,
    )
    out = handler.format(record)
    assert "SECRET" not in out
    assert "[redacted]" in out
