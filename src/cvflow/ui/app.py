"""One browser tab or desktop window: the shell around the pages, and what pages and add-ons use.

``App`` is the object handed to every page and to the Pro add-on. It is per session. Everything
that must be the same in every tab lives in ``State``.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import flet as ft

from cvflow.ui import kit, theme
from cvflow.ui.state import State
from cvflow.ui.theme import C, R, S

__all__ = ["App", "PAGES"]

log = logging.getLogger("cvflow.ui")

SESSION_KEY = "cvflow_session"
_NAV = [
    ("jobs", "Jobs", ft.Icons.WORK_OUTLINE, ft.Icons.WORK),
    ("resumes", "Résumés", ft.Icons.DESCRIPTION_OUTLINED, ft.Icons.DESCRIPTION),
]
_SETTINGS = ("settings", "Settings", ft.Icons.SETTINGS_OUTLINED, ft.Icons.SETTINGS)


def _pages() -> dict[str, Callable[..., Any]]:
    from cvflow.ui.pages import detail, jobs, pro, resumes, settings, wizard

    return {
        "jobs": jobs.build, "job": detail.build, "resumes": resumes.build,
        "settings": settings.build, "pro": pro.build, "setup": wizard.build,
    }


PAGES = _pages


class App:
    """What a page can do: go somewhere, toast, run slow work, save a file, reload the engine."""

    def __init__(self, page: ft.Page, state: State) -> None:
        self.page = page
        self.state = state
        self.web: bool = state.web
        self.home: Path = state.home
        self.route: str = "jobs"
        self.params: dict[str, Any] = {}
        self.gen = 0  # bumps on every navigation, so a page's timer knows it is stale
        self._wide: bool | None = None
        self._fit: tuple[ft.Container, int, int, bool] | None = None
        self._pending: dict[str, Callable[[], None]] = {}
        self.wizard: Any = None  # the setup answers, kept while the person goes back and forth
        self.hidden: set[str] = set()  # jobs removed on screen, waiting for the Undo window
        self._timers: dict[str, threading.Timer] = {}
        self._host: ft.AnimatedSwitcher | None = None
        self._token: str | None = None  # the login this tab entered with (server mode)
        self._checked: tuple[float, bool] = (0.0, False)
        self._login_shown = False
        self._side: ft.Container | None = None
        self._bar: ft.Container | None = None

    # what pages and add-ons may use

    @property
    def engine(self) -> Any:
        return self.state.engine

    @property
    def ext(self) -> Any:
        return self.state.ext

    @property
    def wide(self) -> bool:
        return (self.page.width or 1200) >= theme.WIDE_FROM

    def _allowed(self) -> bool:
        """True on the desktop; on the server only while this tab's login is still valid.

        The check reads a file, so a result is reused for a second.
        """
        if not self.web:
            return True
        now = time.monotonic()
        if now - self._checked[0] < 1.0:
            return self._checked[1]
        auth = self.state.auth
        ok = auth is not None and auth.valid(self._token)
        self._checked = (now, ok)
        return ok

    def _lock_out(self) -> None:
        """Forget everything on screen and show only the login."""
        if self._login_shown:
            return
        self.state.unlisten(self._on_state)
        for key in list(self._pending):
            self.undo(key)
        self.hidden.clear()
        self.wizard = None
        self._wide = self._fit = self._host = self._side = self._bar = None
        self._checked = (0.0, False)
        self.show_login()

    def go(self, page_id: str, **params: Any) -> None:
        """Open a page by id. Extension pages use their own ids."""
        if not self._allowed():
            self._lock_out()
            return
        self.flush_pending()
        self.route, self.params = page_id, params
        self.gen += 1
        self._render()

    def refresh(self) -> None:
        """Draw the current page again."""
        if not self._allowed():
            self._lock_out()
            return
        self.gen += 1
        self._render()

    def toast(self, text: str, undo: Callable[[], Any] | None = None) -> None:
        """A short message. With ``undo`` it stays for 6 seconds with an Undo action."""
        if not self._allowed():
            return
        kit.toast(self.page, text, undo=undo)

    def run_bg(
        self, fn: Callable[[], Any], on_done: Callable[[Any], Any] | None = None,
        on_error: Callable[[Exception], Any] | None = None,
    ) -> None:
        """Run slow work off the screen thread, then call ``on_done(result)`` or ``on_error``."""
        def work() -> None:
            try:
                result = fn()
            except Exception as exc:  # noqa: BLE001 (every failure must reach the user)
                log.exception("background work failed")
                if on_error:
                    on_error(exc)
                else:
                    self.toast(f"Something went wrong: {str(exc)[:160]}")
            else:
                if on_done:
                    on_done(result)
            self._update()

        self.page.run_thread(work)

    def reload_engine(self) -> None:
        """Read config.yaml again, load the add-on again and rebuild the engine."""
        self.state.reload()

    async def save_file(self, name: str, data: bytes) -> None:
        """Let the person save a file: a download in the browser, a Save dialog on the desktop."""
        path = await ft.FilePicker().save_file(
            dialog_title="Save", file_name=name, src_bytes=data,
        )
        if self.web:
            self.toast("Your download has started.")
        elif path:
            Path(path).write_bytes(data)  # the desktop dialog only returns where to write
            self.toast(f"Saved to {path}")

    def launch(self, url: str) -> None:
        """Open a web address in the browser (http or https; file: only for the app's folder)."""
        if kit.safe_url(url) is None and url != self.home.as_uri():
            return
        self.page.run_task(ft.UrlLauncher().launch_url, url)

    def copy(self, value: str) -> None:
        """Put text on the clipboard."""
        self.page.run_task(ft.Clipboard().set, value)
        self.toast("Copied.")

    # pending actions (the Undo window)

    def defer(self, key: str, commit: Callable[[], None], seconds: float = 6.5) -> None:
        """Run ``commit`` after the Undo toast closes, or earlier if the person leaves."""
        self._pending[key] = commit

        def later() -> None:
            fn = self._pending.pop(key, None)
            if fn:
                fn()

        timer = threading.Timer(seconds, later)
        timer.daemon = True
        self._timers[key] = timer
        timer.start()

    def undo(self, key: str) -> None:
        """Cancel a deferred action."""
        self._pending.pop(key, None)
        if timer := self._timers.pop(key, None):
            timer.cancel()

    def flush_pending(self) -> None:
        """Commit every deferred action now."""
        for key in list(self._pending):
            fn = self._pending.pop(key)
            if timer := self._timers.pop(key, None):
                timer.cancel()
            fn()

    # start-up

    async def start(self) -> None:
        """Configure the window, then show the login (server) or the app."""
        page = self.page
        page.title = "cv-flow"
        if not self.web:
            win = page.window
            win.width, win.height, win.min_width, win.min_height = 1180, 800, 380, 600
            win.icon = "icon.png"
        page.padding = 0
        page.spacing = 0
        page.fonts = dict(theme.FONTS)
        page.theme, page.dark_theme = theme.build_themes()
        page.theme_mode = theme.mode(self.state.prefs.get("theme", "system"))
        page.on_resize = self._resized
        page.on_disconnect = self._closed
        page.on_close = self._closed
        page.on_connect = self._reconnected
        if self.state.web:
            token = await ft.SharedPreferences().get(SESSION_KEY)
            self._token = str(token) if token else None
            if not self._allowed():
                self.show_login()
                return
        self.enter()

    def _reconnected(self, _e: Any = None) -> None:
        """After a network drop: listen again (a set, so never twice) and draw again."""
        if self.page.controls and self.route:
            if self._allowed():
                self.state.listen(self._on_state)
                self.refresh()
            else:
                self._lock_out()

    def _closed(self, _e: Any = None) -> None:
        self.state.unlisten(self._on_state)
        self.flush_pending()

    def show_login(self) -> None:
        """Only the login is built until the password is right."""
        from cvflow.ui.pages import login

        self._login_shown = True
        self.page.controls = [login.build(self)]
        self._update()

    def enter(self) -> None:
        """Build the app. In server mode this runs only after a good login."""
        self._login_shown = False
        self.state.listen(self._on_state)
        self._wide = None
        self.route = "jobs" if self.engine.ready else "setup"
        self.params = {}
        self._render()

    async def log_out(self) -> None:
        """End this browser's login."""
        if self.state.auth is not None:
            self.state.auth.end_session(self._token)
        self._token = None
        await ft.SharedPreferences().remove(SESSION_KEY)
        self._lock_out()

    # drawing

    def _update(self) -> None:
        try:
            self.page.update()
        except Exception:  # noqa: BLE001 (the tab may have closed)
            log.debug("page update failed", exc_info=True)

    def fit(
        self, box: ft.Container, max_w: int, gutter: int, *, sidebar: bool = False
    ) -> ft.Container:
        """Give ``box`` the width of its column: at most ``max_w``, with ``gutter`` on each side.

        It follows the window while it is resized.
        """
        self._fit = (box, max_w, gutter, sidebar)
        self._apply_fit()
        return box

    def _apply_fit(self) -> None:
        if self._fit is None:
            return
        box, max_w, gutter, sidebar = self._fit
        avail = (self.page.width or 1280) - (theme.SIDEBAR_W if sidebar and self.wide else 0)
        box.width = max(260, min(max_w, avail - 2 * gutter))

    def _resized(self, _e: Any = None) -> None:
        if not self._allowed():
            self._lock_out()
            return
        if self._wide is None:
            return
        if self.wide != self._wide:
            self._render()
        elif self._fit is not None:
            self._apply_fit()
            try:
                self._fit[0].update()
            except Exception:  # noqa: BLE001 (the box may already be gone)
                log.debug("resize update failed", exc_info=True)

    def _on_state(self) -> None:
        self.page.run_thread(self._live)

    def _live(self) -> None:
        if not self._allowed():
            self._lock_out()
            return
        if self.route == "jobs":
            self.refresh()
        elif self.route not in ("setup",):
            self._draw_nav()
            self._update()

    def _nav_items(self) -> list[tuple[str, str, Any, Any]]:
        items = list(_NAV)
        for p in self._ext_pages():
            items.append((p.id, p.label, getattr(ft.Icons, p.icon.upper(), ft.Icons.EXTENSION),
                          getattr(ft.Icons, p.icon.upper(), ft.Icons.EXTENSION)))
        return [*items, _SETTINGS]

    def _ext_pages(self) -> list[Any]:
        if self.ext is None:
            return []
        try:
            return list(self.ext.pages(self))
        except Exception:  # noqa: BLE001 (a broken add-on must not break the app)
            log.exception("add-on pages failed")
            return []

    def _body(self) -> Any:
        pages = PAGES()
        if self.route in pages:
            return pages[self.route](self, **self.params)
        for p in self._ext_pages():
            if p.id == self.route:
                return p.build(self)
        return pages["jobs"](self)

    def _frame(self, built: Any) -> ft.Control:
        footer = None
        if isinstance(built, tuple):
            built, footer = built
        gutter = S.XXXL if self.wide else S.LG
        pad = ft.Padding(left=gutter, top=S.XXXL - 8 if self.wide else S.XL, right=gutter,
                         bottom=S.XXXL if self.wide else S.XL)
        box = self.fit(ft.Container(built), 860, gutter, sidebar=True)
        scroll = ft.Column(
            [ft.Container(ft.Row([box], vertical_alignment=ft.CrossAxisAlignment.START),
                          padding=pad)],
            scroll=ft.ScrollMode.AUTO, expand=True,
        )
        if footer is None:
            return scroll
        return ft.Column([scroll, footer], spacing=0, expand=True)

    def _render(self) -> None:
        if not self._allowed():
            self._lock_out()
            return
        if self.route == "setup":
            self._wide = self.wide
            self.page.controls = [PAGES()["setup"](self, **self.params)]
            self._host = None
            self._update()
            return
        key = f"{self.route}-{self.gen}"
        body = ft.Container(self._frame(self._body()), key=key, expand=True)
        if self._host is None or (self._wide != self.wide):
            self._wide = self.wide
            self._host = ft.AnimatedSwitcher(
                body, duration=ft.Duration(milliseconds=140),
                reverse_duration=ft.Duration(milliseconds=60), expand=True,
            )
            self._side = ft.Container(width=theme.SIDEBAR_W, bgcolor=C.GROUND, padding=S.LG,
                                      border=ft.Border(right=ft.BorderSide(1, C.LINE)))
            self._bar = ft.Container(bgcolor=C.SURFACE, border=ft.Border(
                top=ft.BorderSide(1, C.LINE)))
            self._draw_nav()
            self.page.controls = [
                ft.Row([self._side, self._host], spacing=0, expand=True)
                if self._wide else ft.Column([self._host, self._bar], spacing=0, expand=True)
            ]
        else:
            self._host.content = body
            self._draw_nav()
        self._update()

    def _draw_nav(self) -> None:
        items = self._nav_items()
        active = "job" if self.route == "job" else self.route
        active = "jobs" if active == "job" else active
        if self._side is not None and self._wide:
            self._side.content = self._sidebar(items, active)
        elif self._bar is not None:
            self._bar.content = self._bottom_bar(items, active)

    def _sidebar(self, items: list[Any], active: str) -> ft.Control:
        def item(i: tuple[str, str, Any, Any]) -> ft.Control:
            pid, label, ico, sel_ico = i
            on = pid == active
            return ft.Container(
                ft.Row([ft.Icon(sel_ico if on else ico, size=20,
                                color=C.TEAL if on else C.MUTED),
                        kit.text(label, weight="semi" if on else "medium")],
                       spacing=S.MD),
                height=theme.MIN_TARGET, padding=ft.Padding.symmetric(horizontal=S.MD),
                border_radius=R.CONTROL, bgcolor=C.TEAL_SOFT if on else None,
                on_click=lambda _e, p=pid: self.go(p), ink=True, key=f"nav-{pid}",
            )

        brand = ft.Row(
            [ft.Image(src="icon.png", width=28, height=28, border_radius=7,
                      semantics_label="cv-flow"),
             kit.heading("cv-flow", 20)],
            spacing=S.MD,
        )
        return ft.Column(
            [ft.Container(brand, padding=ft.Padding(left=S.SM, top=S.SM, right=0, bottom=S.XL)),
             *[item(i) for i in items], ft.Container(expand=True), self._plan_box()],
            spacing=S.XS, expand=True,
        )

    def _bottom_bar(self, items: list[Any], active: str) -> ft.Control:
        ids = [i[0] for i in items]
        return ft.NavigationBar(
            destinations=[
                ft.NavigationBarDestination(icon=i[2], selected_icon=i[3], label=i[1])
                for i in items
            ],
            selected_index=ids.index(active) if active in ids else 0,
            on_change=lambda e: self.go(ids[int(e.data if e.data is not None else e.control
                                                .selected_index)]),
            bgcolor=C.SURFACE, indicator_color=C.TEAL_SOFT, elevation=0, height=64,
            label_behavior=ft.NavigationBarLabelBehavior.ALWAYS_SHOW,
        )

    def plan_text(self) -> str:
        """One line about today's allowance, for the plan box."""
        usage, lim = self.engine.usage, self.engine.limits
        runs, tailors = usage.left("run"), usage.left("tailor")
        if runs is None and tailors is None:
            return f"{self.ext.name if self.ext else 'Pro'}: no daily limits"
        return (
            f"Free: {runs} of {lim.runs_per_day} searches and {tailors} of "
            f"{lim.tailors_per_day} résumés left today"
        )

    def _plan_box(self) -> ft.Control:
        link = kit.quiet_button("See Pro" if self.ext is None else "Your plan",
                                lambda _e: self.go("pro"), compact=True)
        return ft.Container(
            ft.Column([kit.small(self.plan_text()), link], spacing=0, tight=True,
                      horizontal_alignment=ft.CrossAxisAlignment.START),
            bgcolor=C.SUNKEN, border_radius=R.CARD, padding=S.MD + 2,
            width=theme.SIDEBAR_W - 2 * S.LG - 1,
        )

