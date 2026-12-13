"""Start cv-flow as a desktop window or as a password-protected web page."""

from __future__ import annotations

import hashlib
import logging
import socket
import sys
from collections.abc import Callable
from importlib import resources
from pathlib import Path
from typing import Any

import flet as ft

from cvflow import home as home_mod
from cvflow.app.logs import configure_logging
from cvflow.ui.app import App
from cvflow.ui.auth import ServerAuth
from cvflow.ui.state import State

__all__ = ["asgi_app", "desktop", "make_state", "serve", "set_password"]

log = logging.getLogger("cvflow.ui")
ASSETS = str(resources.files("cvflow") / "ui" / "assets")


class AlreadyRunning(SystemExit):
    """Another cv-flow is using this folder."""


def hold_home(home: Path) -> socket.socket:
    """Claim the data folder for this process. A second start gets a clear message instead of
    two programs writing the same database. The claim ends with the process, even a crash."""
    digest = hashlib.sha256(str(home.resolve()).encode()).digest()
    port = 49152 + int.from_bytes(digest[:2], "big") % 16000
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", port))
    except OSError:
        sock.close()
        raise AlreadyRunning(
            "cv-flow is already open for this folder. Close the other window first, or look "
            "for it in your taskbar."
        ) from None
    return sock


def _secrets(state: State) -> list[str]:
    llm = state.engine.config.llm
    return [llm.distillation.api_key, llm.tailoring.api_key]


def make_state(*, web: bool, build: Callable[..., Any] | None = None, **kw: Any) -> State:
    """Prepare the data folder, start logging and build the shared state."""
    home = home_mod.prepare(home_mod.data_home())
    extra: dict[str, Any] = {"build": build} if build else {}
    state = State(home, web=web, **extra, **kw)
    configure_logging(_secrets(state), file=home / "logs" / "app.log")
    state.start_background()
    return state


def _page_main(state: State) -> Callable[[ft.Page], Any]:
    async def main(page: ft.Page) -> None:
        await App(page, state).start()

    return main


def desktop() -> None:
    """Open cv-flow in its own window."""
    home = home_mod.prepare(home_mod.data_home())
    _guard = hold_home(home)
    state = make_state(web=False)
    ft.run(
        _page_main(state), assets_dir=ASSETS, view=ft.AppView.FLET_APP,
    )
    del _guard


def asgi_app(state: State, upload_dir: str | None = None) -> Any:
    """The web app as an ASGI application (uvicorn serves it)."""
    import flet_web.fastapi as flet_fastapi

    updir = upload_dir or str(state.home / "data" / "web-upload")
    Path(updir).mkdir(parents=True, exist_ok=True)
    return flet_fastapi.app(
        _page_main(state), no_cdn=True, assets_dir=ASSETS, upload_dir=updir,
        secret_key=_secret_key(state), app_name="cv-flow",
        session_timeout_seconds=7 * 86400,
    )


def _secret_key(state: State) -> str:
    return hashlib.sha256(b"cvflow-upload|" + str(state.home).encode()).hexdigest()


def _is_loopback(host: str) -> bool:
    return host in ("127.0.0.1", "localhost", "::1")


def serve(host: str = "127.0.0.1", port: int = 8420, *, state: State | None = None) -> None:
    """Serve cv-flow as a web page. The password is made on the first start and shown once."""
    import uvicorn

    if state is None:
        home = home_mod.prepare(home_mod.data_home())
        _guard = hold_home(home)
        state = make_state(web=True)
    assert state.auth is not None  # noqa: S101
    first = state.auth.create_first_password()
    print(f"cv-flow is at http://{host}:{port}")
    if first:
        print(f"Your password (shown once, write it down): {first}")
        print("To change it later run: cvflow serve --set-password")
    if not _is_loopback(host):
        print(
            "Warning: this address can be reached by other computers. Put the page behind an "
            "SSH tunnel or HTTPS, and do not expose the port to the internet."
        )
    uvicorn.run(asgi_app(state), host=host, port=port, log_level="warning")


def set_password(password: str | None = None) -> None:
    """Change the server password (asks for it when not given). Everyone is signed out."""
    import getpass

    home = home_mod.prepare(home_mod.data_home())
    auth = ServerAuth(home)
    new = password or getpass.getpass("New password: ")
    if len(new) < 8:
        raise SystemExit("Use at least 8 characters.")
    if not password and getpass.getpass("Repeat it: ") != new:
        raise SystemExit("The two passwords do not match.")
    auth.set_password(new)
    print("Password changed. Everyone was signed out.")


if __name__ == "__main__":
    desktop()
