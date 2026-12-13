"""What a plan allows, and how much of today's allowance has been used.

The numbers live here in plain sight. Limits are a courtesy, not a lock: they count by local
calendar day and reset at midnight.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

__all__ = ["FREE", "UNLIMITED", "LimitReached", "Limits", "Usage"]

Kind = Literal["run", "tailor"]


@dataclass(frozen=True)
class Limits:
    jobs_per_run: int | None  # None = no cap
    runs_per_day: int | None
    tailors_per_day: int | None
    remember_seen: bool
    grouped: bool


FREE = Limits(5, 2, 5, remember_seen=False, grouped=False)
# What the Telegram bot and the command line use: nothing is capped.
UNLIMITED = Limits(None, None, None, remember_seen=True, grouped=True)


class LimitReached(Exception):
    """``str(exc)`` is a sentence that is ready to show."""


def _used_up(n: int, thing: str, plural: str) -> str:
    if n == 1:
        what = f"your {thing} for today"
    elif n == 2:
        what = f"both {plural} for today"
    else:
        what = f"all {n} {plural} for today"
    return f"You have used {what}. They reset at midnight." if n != 1 else (
        f"You have used {what}. It resets at midnight."
    )


class Usage:
    """Per-day counters kept in the app database (table ``usage_log``)."""

    def __init__(self, store: Any, limits: Limits, today: Callable[[], date] = date.today) -> None:
        self._store = store
        self._limits = limits
        self._today = today

    def _cap(self, kind: Kind) -> int | None:
        return self._limits.runs_per_day if kind == "run" else self._limits.tailors_per_day

    def left(self, kind: Kind) -> int | None:
        cap = self._cap(kind)
        if cap is None:
            return None
        used: int = self._store.usage_count(kind, self._today().isoformat())
        return max(0, cap - used)

    def check(self, kind: Kind) -> None:
        if self.left(kind) == 0:
            cap = self._cap(kind)
            assert cap is not None  # noqa: S101 (left() is only 0 when there is a cap)
            raise LimitReached(
                _used_up(cap, "search", "searches")
                if kind == "run"
                else _used_up(cap, "tailored résumé", "tailored résumés")
            )

    def record(self, kind: Kind) -> None:
        """Call only after the run worked."""
        self._store.usage_add(kind, self._today().isoformat())
