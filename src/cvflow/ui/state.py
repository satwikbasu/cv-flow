"""State shared by every browser tab and window: one engine, one running search, the schedule.

Nothing here touches Flet. A session registers a listener and is told when something changed.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from cvflow import extensions, licence, settings
from cvflow.config import load_config
from cvflow.engine import Busy, Engine, NotOnboardedError, build_engine
from cvflow.plan import FREE, LimitReached
from cvflow.ui import words
from cvflow.ui.auth import ServerAuth

__all__ = ["LastRun", "Prefs", "SearchRun", "State"]

log = logging.getLogger("cvflow.ui")


class Prefs:
    """Small app settings kept in ``<home>/app.json`` (theme, daily search, last daily run)."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()

    def _read(self) -> dict[str, Any]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def get(self, key: str, default: Any = None) -> Any:
        return self._read().get(key, default)

    def set(self, **values: Any) -> None:
        with self._lock:
            data = self._read()
            data.update(values)
            _write_json(self._path, data)


def _write_json(path: Path, data: Any) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


@dataclass
class LastRun:
    """The most recent finished search, kept on disk so it survives a restart."""

    at: str = ""
    checked: int | None = None
    filtered: int = 0
    notices: list[str] = field(default_factory=list)
    dropped: list[list[str]] = field(default_factory=list)
    error: str | None = None


@dataclass
class SearchRun:
    running: bool = False
    stage: str = words.SEARCH_START
    started: float = 0.0
    checked: int | None = None


class State:
    """One per process. ``build`` and ``test_key`` can be swapped (the tests do)."""

    def __init__(
        self, home: Path, *, web: bool, build: Callable[..., Engine] = build_engine,
        test_key: Callable[..., str | None] = settings.test_key,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self.home = Path(home)
        self.web = web
        self.config_path = str(self.home / "config.yaml")
        self._build = build
        self.test_key = test_key
        self._now = now
        self.prefs = Prefs(self.home / "app.json")
        self.auth = ServerAuth(self.home) if web else None
        self.ext: Any = None
        self.secrets: list[str] = []  # every key used so far; the log hides them
        self.engine: Engine
        self.search = SearchRun()
        self.tailoring: set[str] = set()
        self._listeners: set[Callable[[], None]] = set()
        self._lock = threading.RLock()
        self._work = threading.Lock()  # onboarding, tailoring and start over: one at a time
        self._config_lock = threading.RLock()  # created once, so reload() keeps them
        self._stop = threading.Event()
        self.reload()

    # engine and extension

    def reload(self) -> None:
        """Re-read config.yaml, re-load the add-on and rebuild the engine with its limits."""
        config = load_config(self.config_path)
        for key in (config.llm.distillation.api_key, config.llm.tailoring.api_key):
            if len(key) >= 8 and key not in self.secrets:
                self.secrets.append(key)
        old = getattr(self, "engine", None)
        self.ext = extensions.load(self.home)
        self._licence_ok = self._saved_licence_ok()
        limits = self.ext.limits if self.ext else FREE
        self.engine = self._build(config, self.config_path, limits=limits)
        if old is not None and not self.search.running and not self.tailoring:
            old.store.close()
        self.changed()

    BUSY = "Something else is still running. Wait for it to finish, then try again."

    def begin_work(self) -> bool:
        """Take the one lock for onboarding, tailoring and start over. False if it is taken."""
        return self._work.acquire(blocking=False)

    def end_work(self) -> None:
        self._work.release()

    # listeners

    def listen(self, fn: Callable[[], None]) -> None:
        self._listeners.add(fn)

    def unlisten(self, fn: Callable[[], None]) -> None:
        self._listeners.discard(fn)

    def changed(self) -> None:
        for fn in list(self._listeners):
            try:
                fn()
            except Exception:  # noqa: BLE001 (one closed tab must not stop the others)
                self._listeners.discard(fn)

    # last run

    @property
    def _last_path(self) -> Path:
        return self.home / "last_run.json"

    def last_run(self) -> LastRun | None:
        try:
            data = json.loads(self._last_path.read_text(encoding="utf-8"))
            return LastRun(**data)
        except (OSError, ValueError, TypeError):
            return None

    def _save_last(self, run: LastRun) -> None:
        _write_json(self._last_path, asdict(run))

    # searching

    def start_search(self, *, auto: bool = False) -> bool:
        """Start a search in the background. False when one is already running."""
        with self._lock:
            if self.search.running or not self.engine.ready:
                return False
            self.search = SearchRun(running=True, started=time.monotonic())
        threading.Thread(target=self._search, args=(auto,), daemon=True, name="search").start()
        self.changed()
        return True

    def _progress(self, line: str) -> None:
        self.search.stage = words.search_stage(line)
        if (n := words.scraped_count(line)) is not None:
            self.search.checked = n
        self.changed()

    def _search(self, auto: bool) -> None:
        prev = self.last_run()
        run = LastRun(at=self._now().isoformat(timespec="seconds"))
        try:
            outcome = self.engine.discover(self._progress)
            run.checked = self.search.checked
            run.filtered = len(outcome.dropped)
            run.notices = [words.notice_text(n)[0] for n in outcome.notices]
            run.dropped = [list(map(str, d)) for d in outcome.dropped]
        except (LimitReached, Busy, NotOnboardedError) as exc:
            run = prev or LastRun()
            run.error = str(exc)
        except Exception as exc:  # noqa: BLE001 (a failed search must reach the user)
            log.exception("search failed")
            run = prev or LastRun()
            run.error = f"The search stopped: {str(exc)[:200] or type(exc).__name__}"
        self._save_last(run)
        self.search = SearchRun()
        self.changed()

    # tailored résumé notes

    def _diff_path(self, job_id: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_." else "-" for c in job_id)
        return self.home / "data" / "diffs" / f"{safe}.txt"

    def save_diff(self, job_id: str, diff: str) -> None:
        path = self._diff_path(job_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(diff, encoding="utf-8")

    def load_diff(self, job_id: str) -> str:
        try:
            return self._diff_path(job_id).read_text(encoding="utf-8")
        except OSError:
            return ""

    # background ticker: daily search and the add-on's hourly tick

    def start_background(self) -> None:
        threading.Thread(target=self._loop, daemon=True, name="ticker").start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        last_tick = 0.0
        while not self._stop.wait(30):
            self.tick_once(last_tick_age=time.monotonic() - last_tick)
            if time.monotonic() - last_tick >= 3600:
                last_tick = time.monotonic()

    def tick_once(self, *, last_tick_age: float = 0.0) -> None:
        """One pass of the background work. Separate from the loop so it can be tested."""
        try:
            if self.prefs.get("daily", False) and self.engine.ready:
                last = words.day_of(self.prefs.get("last_auto"))
                hhmm = self.engine.config.schedule.daily_discovery_time
                if words.due(self._now(), hhmm, last):
                    self.prefs.set(last_auto=self._now().date().isoformat())
                    self.start_search(auto=True)
            if last_tick_age >= 3600:
                self._recheck_licence()
                if self.ext is not None:
                    self.ext.tick(self)
        except Exception:  # noqa: BLE001 (the ticker must never die)
            log.exception("background tick failed")

    def _saved_licence_ok(self) -> bool:
        token = licence.load_saved(self.home)
        try:
            return bool(token and licence.verify(token))
        except licence.LicenceError:
            return False

    def _recheck_licence(self) -> None:
        """Reload when the saved licence stopped (or started) being valid. Never mid-work."""
        busy = self.search.running or self.tailoring
        if self._saved_licence_ok() != self._licence_ok and not busy:
            self.reload()

    # settings edits

    def change_config(self, changes: dict[str, Any]) -> None:
        with self._config_lock:
            settings.update_config(self.config_path, changes)
            self.reload()


