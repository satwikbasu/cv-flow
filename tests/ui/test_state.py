"""The shared state: the daily search schedule, one running search for every tab, and edits."""

from __future__ import annotations

import time
from datetime import date, datetime
from types import SimpleNamespace

import pytest
from tests.ui.demo import DemoEngine, make_build

from cvflow.plan import FREE, LimitReached
from cvflow.runs import DiscoverOutcome
from cvflow.ui import words
from cvflow.ui.state import State


@pytest.fixture
def state(tmp_path, monkeypatch):
    from cvflow import home

    monkeypatch.chdir(tmp_path)
    home.prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    st = State(tmp_path, web=False, build=make_build(0, True))
    yield st
    st.stop()


def test_due_runs_once_after_the_set_time_and_catches_up(state):
    at = datetime(2026, 3, 4, 8, 0)
    assert not words.due(datetime(2026, 3, 4, 7, 59), "08:00", None)
    assert words.due(at, "08:00", None)
    assert words.due(datetime(2026, 3, 4, 17, 30), "08:00", date(2026, 3, 3))  # catch-up
    assert not words.due(datetime(2026, 3, 4, 17, 30), "08:00", date(2026, 3, 4))  # done today
    assert not words.due(at, "nonsense", None)


def test_the_ticker_starts_one_daily_search_only_when_enabled(state):
    clock = {"now": datetime(2026, 3, 4, 9, 0)}
    state._now = lambda: clock["now"]
    calls: list[bool] = []
    state.start_search = lambda auto=False: calls.append(auto) or True  # type: ignore[assignment]
    state.tick_once()
    assert calls == []  # off by default
    state.prefs.set(daily=True)
    state.tick_once()
    state.tick_once()
    assert calls == [True]  # once, then remembered for the day
    clock["now"] = datetime(2026, 3, 5, 9, 0)
    state.tick_once()
    assert calls == [True, True]


def test_the_extension_is_ticked_hourly(state):
    seen = []
    state.ext = SimpleNamespace(tick=lambda s: seen.append(s))
    state.tick_once(last_tick_age=10)
    assert seen == []
    state.tick_once(last_tick_age=3601)
    assert seen == [state]


def _wait(state):
    for _ in range(100):
        if not state.search.running:
            return
        time.sleep(0.05)
    raise AssertionError("the search never finished")


def test_one_search_for_everyone_and_the_result_is_kept(state):
    changes = []
    state.listen(lambda: changes.append(1))
    assert state.start_search() is True
    assert state.search.running and state.start_search() is False  # a second tab joins in
    _wait(state)
    last = state.last_run()
    assert last and last.checked == 46 and last.filtered == 5 and not last.error
    assert "Ranking" not in last.at and len(changes) >= 3
    assert state.engine.usage.left("run") == FREE.runs_per_day - 1


def test_a_failed_search_is_remembered_as_a_plain_sentence(state, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("the network is down")

    monkeypatch.setattr(state.engine, "discover", boom)
    state.start_search()
    _wait(state)
    assert state.last_run().error == "The search stopped: the network is down"


def test_using_up_the_allowance_shows_the_limit_sentence(state):
    state.engine.usage.record("run")
    state.engine.usage.record("run")
    with pytest.raises(LimitReached):
        state.engine.usage.check("run")
    state.start_search()
    _wait(state)
    assert "both searches" in (state.last_run().error or "")


def test_changing_the_config_reloads_the_engine(state):
    before = state.engine
    state.change_config({"discovery.search_terms": ["Reporting analyst"]})
    assert state.engine is not before
    assert state.engine.config.discovery.search_terms == ["Reporting analyst"]


def test_the_diff_for_a_tailored_resume_is_kept(state):
    state.save_diff("demo-x/1", "Moved your projects up.")
    assert state.load_diff("demo-x/1") == "Moved your projects up."
    assert state.load_diff("missing") == ""


_ = (DemoEngine, DiscoverOutcome)


def test_one_job_at_a_time_and_the_lock_survives_reload(state):
    assert state.begin_work()
    assert not state.begin_work()  # a second attempt is refused
    state.reload()
    assert not state.begin_work()
    state.end_work()
    assert state.begin_work()
    state.end_work()


def test_reload_closes_the_old_store_only_when_idle(state):
    closed: list[int] = []
    state.engine = SimpleNamespace(store=SimpleNamespace(close=lambda: closed.append(1)))
    state.tailoring.add("j")
    state.reload()
    assert closed == []
    state.engine = SimpleNamespace(store=SimpleNamespace(close=lambda: closed.append(1)))
    state.tailoring.clear()
    state.reload()
    assert closed == [1]


def test_a_logged_out_tab_shows_only_the_login(tmp_path, monkeypatch):
    from cvflow import home
    from cvflow.ui.app import App

    monkeypatch.chdir(tmp_path)
    home.prepare(tmp_path)
    st = State(tmp_path, web=True, build=make_build(0, True))
    try:
        token = st.auth.new_session() if st.auth.create_first_password() or True else ""
        page = SimpleNamespace(controls=[], width=1200, update=lambda: None)
        app = App(page, st)
        shown: list[int] = []
        app.show_login = lambda: shown.append(1)  # type: ignore[method-assign]
        app._token = token
        assert app._allowed()
        st.auth.end_session(token)  # logged out in another tab
        app._checked = (0.0, False)
        app._render()
        assert shown == [1] and page.controls == []
        app._resized()  # a resize after logout must not bring the app back
        assert page.controls == []
    finally:
        st.stop()
