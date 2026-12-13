"""The desktop window around the local server.

Windows shows the app in its own WebView2 window. Linux uses an app window of an installed
Chromium browser, or a tab of the default browser when there is none.
"""

from __future__ import annotations

import contextlib
import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import uvicorn

from cvflow.ui.server import make_app, new_key
from cvflow.ui.state import State

__all__ = ["open_running", "run", "self_test"]

log = logging.getLogger("cvflow.ui")

_BROWSERS = ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser",
             "microsoft-edge", "brave-browser", "vivaldi")
# Without a window of our own we cannot see it close. The app stops this long after the last
# page went away, unless it still has something to do.
IDLE_SECONDS = 90


def _address_file(home: Path) -> Path:
    return home / "app.url"


def open_running(home: Path) -> bool:
    """Show the cv-flow that is already open for this folder. False when it does not answer."""
    try:
        url = _address_file(home).read_text(encoding="utf-8").strip()
        with urlopen(url.split("?")[0] + "api/hello", timeout=2) as resp:  # noqa: S310 (our own)
            if resp.status != 200:
                return False
    except (OSError, ValueError):
        return False
    _show(url, home)
    return True


def _show(url: str, home: Path) -> None:
    """Open the address in an app window, or in the default browser."""
    env = dict(os.environ)
    if getattr(sys, "frozen", False):  # the bundle's own libraries would break the browser
        for name in ("LD_LIBRARY_PATH", "LD_PRELOAD"):
            original = env.pop(name + "_ORIG", None)
            env.pop(name, None)
            if original:
                env[name] = original
    for name in _BROWSERS if sys.platform != "win32" else ():
        if exe := shutil.which(name):
            with contextlib.suppress(OSError):
                subprocess.Popen(  # noqa: S603 (a browser from the list above)
                    [exe, f"--app={url}", "--class=cv-flow",
                     f"--user-data-dir={home / 'window'}", "--no-first-run",
                     "--no-default-browser-check", "--window-size=1280,860"],
                    env=env, start_new_session=True,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
    if sys.platform.startswith("linux") and (opener := shutil.which("xdg-open")):
        subprocess.Popen([opener, url], env=env, start_new_session=True,  # noqa: S603
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    webbrowser.open(url)


class _Server(uvicorn.Server):
    def install_signal_handlers(self) -> None:  # the window decides when to stop
        pass


def _start(state: State, key: str) -> tuple[_Server, str]:
    """Serve on a free port of this computer. Returns once it answers."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    config = uvicorn.Config(make_app(state, key), log_level="warning", log_config=None,
                            timeout_graceful_shutdown=2)
    server = _Server(config)
    threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True,
                     name="server").start()
    for _ in range(200):
        if server.started:
            return server, f"http://127.0.0.1:{port}/"
        time.sleep(0.05)
    raise RuntimeError("cv-flow could not start its local page.")


def _busy(state: State) -> bool:
    return bool(state.search.running or state.tailoring or state.setup.running
                or state.prefs.get("daily", False))


def _wait_for_pages(state: State, idle: float = IDLE_SECONDS, tick: float = 1.0) -> None:
    """Return when no page has been open for ``idle`` seconds and no work is left."""
    last = time.monotonic()
    while time.monotonic() - last < idle and not state.quit.is_set():
        if state.has_listeners() or _busy(state):
            last = time.monotonic()
        time.sleep(tick)


def _native(url: str, then: Callable[[Any], None] | None = None) -> bool:
    """Show a window of our own and wait until it closes. False when that is not possible.

    ``then`` gets the window once it is open; the packaged app's self-test uses it.
    """
    if sys.platform != "win32":
        return False
    try:
        import webview

        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        window = webview.create_window(
            "cv-flow", url, width=1280, height=860, min_size=(380, 600),
            background_color="#E9EEF1", text_select=True)
        webview.start(then, window, gui="edgechromium") if then else webview.start(
            gui="edgechromium")
        return True
    except Exception:  # noqa: BLE001 (no WebView2 on this computer: use the browser instead)
        log.exception("the app window could not be opened")
        return False


def self_test(state: State) -> str:
    """Open the real window, read the first heading from the page and close it again."""
    key, seen = new_key(), [""]
    server, base = _start(state, key)

    def look(window: Any) -> None:
        for _ in range(60):
            with contextlib.suppress(Exception):
                seen[0] = window.evaluate_js("(document.querySelector('h1')||{}).innerText") or ""
            if seen[0]:
                break
            time.sleep(0.5)
        window.destroy()

    opened = _native(f"{base}?key={key}", look)
    state.stop()
    server.should_exit = True
    return " ".join(seen[0].split()) if opened else "no window"


def run(state: State) -> None:
    """Serve, show the window, and come back when the person is done."""
    # shortcut: the key is visible in the process list, fine while one person uses the computer
    key = new_key()
    server, base = _start(state, key)
    url, address = f"{base}?key={key}", _address_file(state.home)
    address.touch(mode=0o600)
    with contextlib.suppress(OSError):
        address.chmod(0o600)
    address.write_text(url, encoding="utf-8")
    try:
        if not _native(url):
            state.in_browser = True
            _show(url, state.home)
            print(f"cv-flow is open in your browser. If it is not, go to {url}", flush=True)
            _wait_for_pages(state)
    except KeyboardInterrupt:
        pass
    finally:
        address.unlink(missing_ok=True)
        state.stop()
        server.should_exit = True
        time.sleep(0.3)

