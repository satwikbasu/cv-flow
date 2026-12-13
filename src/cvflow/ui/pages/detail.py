"""One job in full: why it fits, what to watch for, the whole post and the actions."""

from __future__ import annotations

import importlib
import json
from typing import Any
from urllib.parse import urlparse

import flet as ft

from cvflow.ui import kit, words
from cvflow.ui.app import App
from cvflow.ui.pages import common
from cvflow.ui.theme import C, F, R, S

__all__ = ["build"]

_COMPANY_SITES = (
    "boards.greenhouse.io", "job-boards.greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com",
    "jobs.smartrecruiters.com", "apply.workable.com", ".recruitee.com",
)


def _check_open(app: App, job: Any, out: ft.Text) -> None:
    def work() -> bool | None:
        feeds = importlib.import_module("cvflow.discovery.feeds")
        return feeds.still_open(job.jd_url)  # type: ignore[no-any-return]

    def done(result: bool | None) -> None:
        out.value = (
            "Still open." if result else
            "This post is gone. The company has closed it." if result is False else
            "Could not tell. Open the post to check."
        )
        out.update()

    out.value = "Checking..."
    out.update()
    app.run_bg(work, done, lambda _e: done(None))


def _company_site(job: Any) -> bool:
    host = (urlparse(job.jd_url).hostname or "").lower()
    if not any(host == h or host.endswith(h) for h in _COMPANY_SITES):
        return False
    try:
        feeds = importlib.import_module("cvflow.discovery.feeds")  # not in every build

        return hasattr(feeds, "still_open")
    except ImportError:
        return False


def _para(line: str, style: ft.TextStyle) -> ft.Control:
    """A heading when the line is short and has no full stop, else a paragraph."""
    if len(line) <= 48 and not line.endswith((".", ",", ";", ":")):
        return ft.Container(kit.text(line, weight="semi", selectable=True),
                            margin=ft.Margin.only(top=S.SM))
    return kit.body(line, selectable=True, style=style)


def build(app: App, job_id: str = "") -> Any:
    """The job detail page. Returns the page and a sticky action bar."""
    job = app.engine.store.get(job_id)
    if job is None:
        return kit.empty_state("That job is no longer here", "It may have been removed.",
                               kit.secondary_button("Back to jobs", lambda _e: app.go("jobs")))
    back = ft.Container(
        kit.quiet_button("Jobs", lambda _e: app.go("jobs"), icon_=ft.Icons.ARROW_BACK,
                         color=C.MUTED, compact=True),
        margin=ft.Margin.only(left=-S.SM))
    head = ft.Row(
        [ft.Column([kit.heading(job.role, F.TITLE), kit.body(common.job_meta(job), color=C.MUTED),
                    ft.Container(kit.text(words.pay_text(job.ctc_lpa),
                                          weight="medium" if job.ctc_lpa else "regular",
                                          color=C.INK if job.ctc_lpa else C.MUTED),
                                 margin=ft.Margin.only(top=S.XS))],
                   spacing=S.XS, expand=True),
         kit.fit_meter(job.fit_score)],
        vertical_alignment=ft.CrossAxisAlignment.START, spacing=S.LG,
    )
    blocks: list[ft.Control] = [back, head]
    if flags := common.flags_block(job):
        blocks.append(ft.Column(flags, spacing=S.SM))
    if job.fit_reason:
        blocks.append(kit.section("Why it fits", kit.body(words.clean(job.fit_reason))))
    try:
        codes = json.loads(job.concerns or "[]")
    except ValueError:
        codes = []
    if codes:
        blocks.append(kit.section("Worth knowing", *[
            ft.Row([kit.icon(ft.Icons.CIRCLE, 6, C.MUTED), kit.body(words.concern_text(c),
                                                                     expand=True)],
                   spacing=S.MD, vertical_alignment=ft.CrossAxisAlignment.CENTER)
            for c in codes]))
    if _company_site(job):
        out = kit.small("")
        blocks.append(ft.Row([kit.secondary_button(
            "Check if it's still open", lambda _e: _check_open(app, job, out)), out],
            spacing=S.MD, vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True))
    post = app.engine.store.get_jd_text(job.job_id) or ""
    paras = [p.strip() for p in post.replace("\r", "").split("\n") if p.strip()]
    lh = ft.TextStyle(height=1.55)
    blocks.append(kit.section(
        "The job post",
        *[_para(p, lh) for p in paras]
        if paras else [kit.body("The text of this post was not saved. Open the post to read it.",
                                color=C.MUTED)],
    ))
    bar = ft.Container(
        ft.Row([ft.Container(common.job_actions(app, job, detail=True), max_width=860,
                             expand=True)],
               alignment=ft.MainAxisAlignment.START),
        bgcolor=C.SURFACE, border=ft.Border(top=ft.BorderSide(1, C.LINE)),
        padding=ft.Padding.symmetric(horizontal=S.XXXL if app.wide else S.LG, vertical=S.MD),
    )
    return ft.Column(blocks, spacing=S.XL - 4, tight=True), bar


_ = R
