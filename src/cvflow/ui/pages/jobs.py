"""The Jobs page: search, progress, the list of matches and what was filtered out."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

import flet as ft

from cvflow.plan import LimitReached
from cvflow.ui import kit, words
from cvflow.ui.app import App
from cvflow.ui.pages import common
from cvflow.ui.theme import C, F, R, S

log = logging.getLogger("cvflow.ui")
__all__ = ["build"]


def _find(app: App) -> None:
    try:
        app.engine.usage.check("run")
    except LimitReached as exc:
        app.toast(str(exc))
        return
    app.state.start_search()


def _title(app: App, job: Any) -> ft.Control:
    return ft.Container(
        kit.heading(job.role, F.CARD_TITLE, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
        on_click=lambda _e: app.go("job", job_id=job.job_id), ink=True, border_radius=6,
        tooltip="Open details", key=f"title-{job.job_id}",
    )


def _card(app: App, job: Any) -> ft.Control:
    head = ft.Row(
        [ft.Column([_title(app, job), kit.small(common.job_meta(job))], spacing=2, expand=True),
         kit.fit_meter(job.fit_score)],
        vertical_alignment=ft.CrossAxisAlignment.START, spacing=S.LG,
    )
    pay = words.pay_text(job.ctc_lpa)
    lines: list[ft.Control] = [
        head,
        kit.text(pay, F.SMALL + 1, weight="medium" if job.ctc_lpa else "regular",
                 color=C.INK if job.ctc_lpa else C.MUTED),
    ]
    if job.fit_reason:
        lines.append(kit.body(words.clean(job.fit_reason), color=C.INK))
    flags = common.flags_block(job)
    if flags:
        lines.append(ft.Column(flags, spacing=S.XS))
    lines.append(ft.Container(common.job_actions(app, job), margin=ft.Margin.only(top=S.XS)))
    return kit.card(ft.Column(lines, spacing=S.SM + 2, tight=True),
                    padding=S.XL - 4 if app.wide else S.LG)


def _groups(app: App, jobs: list[Any]) -> list[tuple[str, list[Any]]]:
    if not app.engine.limits.grouped:
        return [("", jobs)]
    if app.ext is not None and hasattr(app.ext, "group"):
        try:
            return list(app.ext.group(jobs, app.engine.store.cruxes(
                [j.job_id for j in jobs])))
        except Exception:  # noqa: BLE001 (fall back to the plain split)
            log.exception("add-on grouping failed")
    paid = [j for j in jobs if j.ctc_lpa]
    unpaid = [j for j in jobs if not j.ctc_lpa]
    return [g for g in (("Pay stated", paid), ("Pay not stated", unpaid)) if g[1]]


def _running_panel(app: App, gen: int) -> ft.Control:
    run = app.state.search
    stage = kit.text(run.stage, weight="semi", color=C.INK)
    clock = kit.small("")

    def tick() -> None:
        import time

        clock.value = (
            f"{words.elapsed(time.monotonic() - run.started)} so far. "
            "You can keep using cv-flow."
        )

    tick()

    async def poll() -> None:
        while app.gen == gen and app.state.search.running:
            await asyncio.sleep(1)
            tick()
            stage.value = app.state.search.stage
            try:
                clock.update()
                stage.update()
            except Exception:  # noqa: BLE001 (the tab closed)
                return

    app.page.run_task(poll)
    return ft.Container(
        ft.Row([kit.spinner(22), ft.Column([stage, clock], spacing=2, tight=True, expand=True)],
               spacing=S.LG, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=C.TEAL_SOFT, border_radius=R.CARD, padding=ft.Padding.symmetric(
            horizontal=S.XL - 4, vertical=S.LG),
    )


def _notices(app: App, last: Any) -> list[ft.Control]:
    out: list[ft.Control] = []
    if last is not None and last.error:
        key_problem = "key" in last.error.lower() and "accept" in last.error.lower()
        out.append(kit.notice(
            last.error, "warn", action="Change AI service" if key_problem else None,
            on_action=lambda _e: app.go("settings")))
    if last is not None:
        for text in last.notices:
            action = "Open settings" if "did not accept the key" in text else None
            out.append(kit.notice(text, "warn", action=action,
                                  on_action=lambda _e: app.go("settings")))
    return out


def _filtered(last: Any) -> ft.Control | None:
    groups = words.filter_groups(last.dropped) if last is not None else []
    total = sum(len(g[2]) for g in groups)
    if not total:
        return None
    body = ft.Column(spacing=S.LG, tight=True)
    box = ft.Container(body, visible=False, padding=ft.Padding.symmetric(horizontal=S.XS))
    for reason, scam, lines in groups:
        color = C.DANGER if scam else C.INK
        head = ft.Row([kit.text(reason, weight="semi", color=color),
                       kit.small(str(len(lines)))], spacing=S.SM)
        shown = [kit.small(x, selectable=True) for x in lines[:25]]
        if len(lines) > 25:
            shown.append(kit.small(f"and {len(lines) - 25} more"))
        body.controls.append(ft.Column([head, *shown], spacing=S.XS, tight=True))
    chevron = ft.Icon(ft.Icons.EXPAND_MORE, size=20, color=C.MUTED)

    def toggle(_e: Any) -> None:
        box.visible = not box.visible
        chevron.icon = ft.Icons.EXPAND_LESS if box.visible else ft.Icons.EXPAND_MORE
        box.update()
        chevron.update()

    head_row = ft.Container(
        ft.Row([kit.heading(f"Filtered out ({total})", F.CARD_TITLE), chevron],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        on_click=toggle, ink=True, border_radius=R.CONTROL, height=44, key="filtered-toggle",
        padding=ft.Padding.symmetric(horizontal=S.XS),
    )
    return kit.card(ft.Column([head_row, box], spacing=S.SM, tight=True), padding=S.LG)


def _why_empty(last: Any) -> str:
    groups = words.filter_groups(last.dropped) if last is not None else []
    if not groups:
        return "No new posts matched what you look for. Try again tomorrow or widen your search."
    top = ", ".join(f"{g[0].lower()} ({len(g[2])})" for g in groups[:3])
    return f"Most posts were filtered out: {top}."


def build(app: App) -> ft.Control:
    """The Jobs page."""
    state, engine = app.state, app.engine
    last = state.last_run()
    running = state.search.running
    jobs = [j for j in engine.store.last_search_jobs() if j.job_id not in app.hidden]
    left = engine.usage.left("run")
    cap = engine.limits.runs_per_day
    actions: list[ft.Control] = []
    if left is not None and cap is not None:
        actions.append(kit.small(f"{left} of {cap} searches left today"))
    actions.append(kit.primary_button("Find jobs", lambda _e: _find(app), disabled=running,
                                      icon_=ft.Icons.SEARCH))
    sub = words.run_line(last.at, last.checked, last.filtered, datetime.now()) if (
        last and last.at) else None
    blocks: list[ft.Control] = [
        kit.page_title("Jobs", sub=sub, actions=actions, stacked=not app.wide)]
    blocks += _notices(app, last)
    if running:
        blocks.append(_running_panel(app, app.gen))
    if not jobs and not running:
        if last is None or not last.at:
            blocks.append(kit.empty_state(
                "Ready when you are",
                "Press Find jobs and cv-flow will look for roles that match your résumé.",
                kit.primary_button("Find jobs", lambda _e: _find(app))))
        else:
            blocks.append(kit.empty_state(
                "Nothing new this time", _why_empty(last),
                kit.secondary_button("Change what I look for", lambda _e: app.go("settings"))))
    for title, group in _groups(app, jobs):
        if title:
            blocks.append(kit.heading(title, F.SECTION))
        blocks += [_card(app, j) for j in group]
    if filtered := _filtered(last):
        blocks.append(filtered)
    return ft.Column(blocks, spacing=S.LG, tight=True)
