"""State shared by every browser tab and window: one engine, one running search, the schedule.

Nothing here knows about web pages. A listener is told when something changed.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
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
from cvflow.llm import explain
from cvflow.plan import FREE, LimitReached
from cvflow.ui import words
from cvflow.ui.auth import ServerAuth

__all__ = ["LastRun", "Prefs", "SearchRun", "SetupRun", "State"]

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


FEED_LENGTH = 40


@dataclass
class SearchRun:
    """A search while it runs. ``stage`` is gather, read or rank."""

    running: bool = False
    stage: str = "gather"
    started: float = 0.0
    checked: int | None = None
    total: int = 0  # posts that will be read
    read: int = 0
    passed: int = 0
    trays: dict[str, int] = field(default_factory=dict)
    feed: list[dict[str, Any]] = field(default_factory=list)  # newest last
    seq: int = 0

    def hear(self, event: dict[str, Any]) -> None:
        """Take in one event from the engine."""
        kind = event["kind"]
        if kind == "in":
            self.checked = event["n"]
        elif kind == "total":
            self.stage, self.total = "read", event["n"]
        elif kind == "rank":
            self.stage = "rank"
        elif kind == "read":
            self.read += 1
        elif kind == "pass":
            self.passed += 1
            self._say(event["title"], event["company"], "pass", "")
        elif kind == "out":
            bucket = event["bucket"]
            if bucket == "distill failed":
                self.read += 1
                return
            tray = words.tray_of(bucket, event["detail"])
            if tray is None:
                return
            self.trays[tray] = self.trays.get(tray, 0) + 1
            title, _, company = event["label"].rpartition(" @ ")
            self._say(title, company, tray, words.why_text(bucket, event["detail"]))

    def _say(self, title: str, company: str, verdict: str, why: str) -> None:
        self.seq += 1
        self.feed.append({"n": self.seq, "title": title, "company": company,
                          "verdict": verdict, "why": why})
        del self.feed[:-FEED_LENGTH]


@dataclass
class SetupRun:
    """The setup while it goes on. Kept here so a reload or a second tab picks it up."""

    file_name: str = ""
    path: str = ""
    found: dict[str, Any] | None = None
    running: bool = False
    stage: int = 0  # 0 reading, 1 writing, 2 making the PDF
    error: str = ""
    notes: list[str] = field(default_factory=list)
    done: bool = False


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
        self.now = now
        self.prefs = Prefs(self.home / "app.json")
        self.auth = ServerAuth(self.home) if web else None
        self.ext: Any = None
        self.secrets: list[str] = []  # every key used so far; the log hides them
        self.engine: Engine
        self.search = SearchRun()
        self.setup = SetupRun()
        self.tailoring: set[str] = set()
        self.tailor_errors: dict[str, str] = {}
        self._listeners: set[Callable[[], None]] = set()
        self._lock = threading.RLock()
        self._work = threading.Lock()  # onboarding, tailoring and start over: one at a time
        self._config_lock = threading.RLock()  # created once, so reload() keeps them
        self._stop = threading.Event()
        self.quit = threading.Event()  # set by the Quit button when there is no own window
        self.in_browser = False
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
        self.ai_waiting = False
        for client in getattr(self.engine, "clients", ()):
            client.on_wait = self._ai_waits
        if old is not None and not self.search.running and not self.tailoring:
            old.store.close()
        self.changed()

    def _ai_waits(self, waiting: bool) -> None:
        self.ai_waiting = waiting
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

    def has_listeners(self) -> bool:
        """True while at least one page is open."""
        return bool(self._listeners)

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

    def _event(self, event: dict[str, Any]) -> None:
        self.search.hear(event)
        self.changed()

    def _search(self, auto: bool) -> None:
        prev = self.last_run()
        run = LastRun(at=self.now().isoformat(timespec="seconds"))
        try:
            outcome = self.engine.discover(on_event=self._event)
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

    # tailoring

    def start_tailor(self, job_id: str) -> None:
        """Tailor one résumé in the background. Raises LimitReached or Busy right away."""
        self.engine.usage.check("tailor")
        if job_id in self.tailoring:
            return
        if not self.begin_work():
            raise Busy(self.BUSY)
        self.tailoring.add(job_id)
        self.tailor_errors.pop(job_id, None)
        threading.Thread(target=self._tailor, args=(job_id,), daemon=True, name="tailor").start()
        self.changed()

    def _tailor(self, job_id: str) -> None:
        try:
            result = self.engine.tailor(job_id)
            self.save_diff(job_id, result.get("diff", ""), result.get("reworded", ""))
        except LimitReached as exc:
            self.tailor_errors[job_id] = str(exc)
        except Exception as exc:  # noqa: BLE001 (a failed résumé must reach the user)
            log.exception("tailoring failed")
            self.tailor_errors[job_id] = f"The résumé could not be made: {explain(exc)[:200]}"
        finally:
            self.tailoring.discard(job_id)
            self.end_work()
            self.changed()

    # setup

    def start_setup(self, answers: words.Answers) -> None:
        """Build the profile and the master résumé from ``setup.path``. Raises Busy."""
        if not self.setup.path:
            raise ValueError("Choose your résumé file first.")
        if not self.begin_work():
            raise Busy(self.BUSY)
        run = self.setup
        run.running, run.stage, run.error, run.notes, run.done = True, 0, "", [], False
        threading.Thread(target=self._setup, args=(run, answers), daemon=True,
                         name="setup").start()
        self.changed()

    def _setup(self, run: SetupRun, answers: words.Answers) -> None:
        def note(line: str) -> None:
            if (i := words.onboard_stage(line)) is not None:
                run.stage = i
                self.changed()

        places = words.engine_places(answers.locations)
        facts = {"locations": ", ".join(places), "yoe_have": str(answers.years)}
        if answers.min_lpa:
            facts["min_ctc_lpa"] = str(answers.min_lpa)
        if answers.target_lpa:
            facts["top_ctc_lpa"] = str(answers.target_lpa)
        try:
            outcome = self.engine.onboard.run_auto([Path(run.path)], facts, True, note)
            lines = words.review_items(outcome.report)
            if outcome.pdf_path is None:
                run.error = lines[0] if lines else "The résumé step did not finish."
            else:
                # The person's own answers win over what the profile step guessed.
                self.change_config(settings.preference_changes(
                    years=answers.years, min_lpa=answers.min_lpa, target_lpa=answers.target_lpa,
                    locations=places, search_terms=answers.terms))
                run.notes, run.done = lines, True
        except Exception as exc:  # noqa: BLE001 (a failed setup must reach the user)
            log.exception("setup failed")
            run.error = f"Something went wrong: {explain(exc)[:200]}"
        finally:
            run.running = False
            self.end_work()
            self.changed()

    def start_over(self) -> list[str]:
        """Delete the profile, résumés, jobs and history. Returns what could not be deleted."""
        if self.search.running or not self.begin_work():
            raise Busy(self.BUSY)
        try:
            self.engine.store.close()
            for name in self._OWN:
                shutil.rmtree(self.home / name, ignore_errors=True)
            self._last_path.unlink(missing_ok=True)
            left = [n for n in self._OWN if (self.home / n).exists()]
            self.setup = SetupRun()
            self.prefs.set(kept=[])
            self.reload()
            return left
        finally:
            self.end_work()

    _OWN = ("data", "profile", "resume")

    # tailored résumé notes

    def _diff_path(self, job_id: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_." else "-" for c in job_id)
        return self.home / "data" / "diffs" / f"{safe}.txt"

    def save_diff(self, job_id: str, diff: str, reworded: str = "") -> None:
        path = self._diff_path(job_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(diff, encoding="utf-8")
        path.with_suffix(".json").write_text(reworded or "{}", encoding="utf-8")

    def load_reworded(self, job_id: str) -> dict[str, str]:
        """The bullets that were reworded for this job: original LaTeX to new LaTeX."""
        try:
            data = json.loads(self._diff_path(job_id).with_suffix(".json").read_text("utf-8"))
        except (OSError, ValueError):
            return {}
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}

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
                if words.due(self.now(), hhmm, last):
                    self.prefs.set(last_auto=self.now().date().isoformat())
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


