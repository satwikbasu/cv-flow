"""The desktop start: one private address, a second start, and when to stop."""

from __future__ import annotations

import stat
import sys
import threading
import time
from urllib.request import urlopen

import pytest
from tests.ui.demo import make_build

from cvflow import home
from cvflow.ui import window
from cvflow.ui.state import State


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    home.prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    st = State(tmp_path, web=False, build=make_build(0, True))
    yield st
    st.stop()


def _wait(check):
    for _ in range(200):
        if check():
            return
        time.sleep(0.05)
    raise AssertionError("it never happened")


def test_it_opens_a_page_that_a_second_start_finds_again(state, monkeypatch):
    shown = []
    monkeypatch.setattr(window, "_native", lambda _url: False)
    monkeypatch.setattr(window, "_show", lambda url, _home: shown.append(url))
    t = threading.Thread(target=window.run, args=(state,), daemon=True)
    t.start()
    _wait(lambda: shown)
    assert shown[0].startswith("http://127.0.0.1:") and "?key=" in shown[0]
    note = state.home / "app.url"
    if sys.platform != "win32":
        assert stat.S_IMODE(note.stat().st_mode) == 0o600
    assert urlopen(shown[0]).status == 200  # noqa: S310
    assert window.open_running(state.home) and shown[1] == shown[0]
    assert state.in_browser
    state.quit.set()
    t.join(10)
    assert not t.is_alive() and not note.exists()
    assert not window.open_running(state.home)


def test_a_stale_address_is_not_opened(tmp_path, monkeypatch):
    monkeypatch.setattr(window, "_show", lambda *_a: pytest.fail("nothing is running"))
    assert not window.open_running(tmp_path)
    (tmp_path / "app.url").write_text("http://127.0.0.1:9/?key=x", encoding="utf-8")
    assert not window.open_running(tmp_path)


def test_it_stops_only_when_no_page_is_open_and_no_work_is_left(state):
    done = threading.Event()

    def wait():
        window._wait_for_pages(state, idle=0.3, tick=0.02)
        done.set()

    page = lambda: None  # noqa: E731
    state.listen(page)
    state.tailoring.add("job")
    threading.Thread(target=wait, daemon=True).start()
    assert not done.wait(0.6)
    state.unlisten(page)
    assert not done.wait(0.6)  # a résumé is still being made
    state.tailoring.clear()
    assert done.wait(3)
