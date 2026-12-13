import subprocess
import sys
from datetime import date, timedelta
from typing import Any

import pytest

from cvflow import runs
from cvflow.discovery import LLM_KEY_NOTICE, DropRecord
from cvflow.engine import Busy, Engine, counts_as_run
from cvflow.plan import FREE, LimitReached, Usage
from cvflow.runs import DiscoverOutcome
from cvflow.storage import ApplicationStore


def test_usage_counts_per_local_day_and_explains() -> None:
    day = [date(2026, 12, 13)]
    u = Usage(ApplicationStore(":memory:"), FREE, today=lambda: day[0])
    assert u.left("run") == 2
    u.record("run")
    u.check("run")
    u.record("run")
    with pytest.raises(LimitReached) as exc:
        u.check("run")
    assert str(exc.value) == "You have used both searches for today. They reset at midnight."
    day[0] += timedelta(days=1)
    assert u.left("run") == 2 and u.left("tailor") == 5


def test_engine_has_no_telegram_in_its_import_chain() -> None:
    code = (
        "import sys, cvflow.engine\n"
        "sys.exit(any(m.split('.')[0] == 'telegram' for m in sys.modules))"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0  # noqa: S603


def test_failed_reads_and_rejected_keys_do_not_count() -> None:
    drop = DropRecord("distill failed", "a @ b", "boom")
    assert not counts_as_run(DiscoverOutcome("d", [], 0, dropped=[drop]))
    assert not counts_as_run(DiscoverOutcome("d", ["j"], 0, notices=[LLM_KEY_NOTICE]))
    assert counts_as_run(DiscoverOutcome("d", ["j"], 0, dropped=[drop]))
    assert not counts_as_run(DiscoverOutcome("d", [], 0))  # no post came in at all
    read = DropRecord("low fit", "a @ b", "fit 5 < 30")
    assert counts_as_run(DiscoverOutcome("d", [], 0, dropped=[read]))


def _engine(monkeypatch: pytest.MonkeyPatch, outcome: DiscoverOutcome, **kw: Any) -> Engine:
    store = ApplicationStore(":memory:")
    monkeypatch.setattr(runs, "run_discover", lambda **_k: outcome)
    cfg = type("C", (), {"discovery": type("D", (), {
        "retention_days": 1, "summarize_drops": False, "log_dir": "", "drop_summary_max_chars": 1,
        "drop_summary_samples_per_bucket": 1})()})()
    pipe = type("P", (), {"discovery": None, "summary_provider": None})()
    return Engine(cfg, store, FREE, Usage(store, FREE), True, None, _pipeline=pipe, **kw)  # type: ignore[arg-type]


def test_engine_records_only_real_runs_and_refuses_overlap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failed = DiscoverOutcome("d", [], 0, dropped=[DropRecord("distill failed", "x", "y")])
    eng = _engine(monkeypatch, failed)
    eng.discover()
    assert eng.usage.left("run") == 2
    ok = _engine(monkeypatch, DiscoverOutcome("d", ["j"], 0))
    ok.discover()
    assert ok.usage.left("run") == 1
    ok._discover_lock.acquire()
    with pytest.raises(Busy):
        ok.discover()
