"""Logging for the bot process: cv-flow's own INFO lines on, chatty libraries quiet.

journald (or the terminal) gets the discovery stage lines that explain a run. The HTTP
clients stay at WARNING because httpx logs every request URL at INFO, and a Telegram bot
API URL contains the bot token. Configured secrets are also masked in every line, so a
library that logs a URL in an error message cannot leak them either.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from logging.handlers import RotatingFileHandler
from pathlib import Path

__all__ = ["configure_logging"]

_QUIET = ("httpx", "httpcore", "apscheduler", "telegram.ext")


class _RedactingFormatter(logging.Formatter):
    def __init__(self, fmt: str, secrets: Iterable[str]) -> None:
        super().__init__(fmt)
        self._secrets = secrets  # kept as given, so a key added later is hidden too

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        for secret in filter(None, tuple(self._secrets)):
            text = text.replace(secret, "[redacted]")
        return text


def configure_logging(secrets: Iterable[str], file: Path | None = None) -> None:
    """Log to the terminal, or to a rotating file (1 MB, 3 copies) when ``file`` is given."""
    handler: logging.Handler
    if file is not None:
        file.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    else:
        handler = logging.StreamHandler()
    handler.setFormatter(
        _RedactingFormatter(
            "%(levelname)s %(name)s: %(message)s", secrets
        )
    )
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    for name in _QUIET:
        logging.getLogger(name).setLevel(logging.WARNING)
