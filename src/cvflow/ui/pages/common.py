"""Pieces the Jobs page and the job detail page share."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import flet as ft

from cvflow.llm import explain
from cvflow.plan import LimitReached
from cvflow.statemachine import Status
from cvflow.ui import kit, words
from cvflow.ui.app import App
from cvflow.ui.theme import C, F, R, S

log = logging.getLogger("cvflow.ui")
__all__ = [
    "dialog", "flags_block", "job_actions", "job_meta", "open_notes", "save_job_pdf", "skip_job",
    "tailor_job",
]


def job_meta(job: Any) -> str:
    """'Company · Location · 2 days ago · from Himalayas'. Open boards ask to be named."""
    bits = [job.company, job.location,
            words.age_text(job.date_posted, job.discovered_at, datetime.now()),
            words.source_text(job.job_id)]
    return " · ".join(b for b in bits if b)


def dialog(app: App, title: str, content: ft.Control, close: str = "Close") -> None:
    """A plain dialog with one close button."""
    dlg = ft.AlertDialog(
        title=kit.heading(title, F.CARD_TITLE), content=content, bgcolor=C.SURFACE,
        shape=ft.RoundedRectangleBorder(radius=R.CARD),
        actions=[kit.quiet_button(close, lambda _e: app.page.pop_dialog())],
    )
    app.page.show_dialog(dlg)


def open_notes(app: App, job: Any) -> None:
    """Show 'What changed' for a tailored résumé."""
    raw = app.state.load_diff(job.job_id)
    lines = [words.clean(x) for x in raw.splitlines() if x.strip()] or [
        "No notes were saved for this résumé."]
    body = ft.Column(
        [kit.body(x) for x in lines], spacing=S.SM, scroll=ft.ScrollMode.AUTO, tight=True,
        width=480, height=min(360, 40 + 28 * len(lines)),
    )
    dialog(app, "What changed", body)


async def save_job_pdf(app: App, job: Any) -> None:
    """Save the tailored PDF."""
    path = Path(job.tailored_pdf_path or "")
    if not path.is_file():
        app.toast("That PDF is no longer on this computer. Tailor the résumé again.")
        return
    await app.save_file(words.pdf_name(job.company, job.role), path.read_bytes())


def skip_job(app: App, job: Any, after: Any = None) -> None:
    """Hide the job now. It is marked skipped only when the Undo toast has closed."""
    key = job.job_id
    app.hidden.add(key)

    def commit() -> None:
        try:
            app.engine.store.set_status(key, Status.SKIPPED)
        except Exception as exc:  # noqa: BLE001 (it must not fail silently)
            app.toast(f"Could not remove that job: {str(exc)[:120]}")
        finally:
            app.hidden.discard(key)

    def undo() -> None:
        app.undo(key)
        app.hidden.discard(key)
        app.refresh()

    app.defer(key, commit)
    app.toast("Job removed.", undo=undo)
    if after:
        after()
    else:
        app.refresh()


def tailor_job(app: App, job: Any) -> None:
    """Tailor the résumé in the background, then show it as ready."""
    state = app.state
    try:
        app.engine.usage.check("tailor")
    except LimitReached as exc:
        app.toast(str(exc))
        return
    if job.job_id in state.tailoring:
        return
    if not state.begin_work():
        app.toast(state.BUSY)
        return
    state.tailoring.add(job.job_id)
    state.changed()

    def work() -> dict[str, str]:
        return app.engine.tailor(job.job_id)  # type: ignore[no-any-return]

    def done(result: dict[str, str]) -> None:
        state.save_diff(job.job_id, result.get("diff", ""))
        state.tailoring.discard(job.job_id)
        state.end_work()
        app.toast("Your résumé is ready.")
        state.changed()
        app.refresh()

    def failed(exc: Exception) -> None:
        state.tailoring.discard(job.job_id)
        state.end_work()
        reason = str(exc) if isinstance(exc, LimitReached) else (
            f"The résumé could not be made: {explain(exc)[:200]}")
        app.toast(reason)
        state.changed()

    app.run_bg(work, done, failed)


def flags_block(job: Any) -> list[ft.Control]:
    """The job's flags as small labelled lines."""
    return [kit.flag_label(f.level if f.level in ("danger", "warn") else "info", f.text)  # type: ignore[arg-type]
            for f in words.flags_of(job)]


def job_actions(app: App, job: Any, *, detail: bool = False) -> ft.Control:
    """Tailor / Résumé ready, Open post and the overflow menu for one job."""
    busy = job.job_id in app.state.tailoring
    ready = job.status is Status.TAILORED and bool(job.tailored_pdf_path)
    items: list[ft.Control] = []
    if ready:
        items += [
            ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE, size=18, color=C.TEAL),
                    kit.text("Résumé ready", weight="semi", color=C.TEAL)], spacing=S.SM),
            kit.primary_button("Save PDF", lambda _e: app.page.run_task(save_job_pdf, app, job)),
            kit.secondary_button("What changed", lambda _e: open_notes(app, job)),
        ]
    else:
        items.append(ft.Container(
            ft.Row([kit.spinner(), kit.text("Tailoring your résumé", color=C.MUTED)], spacing=S.SM),
            padding=ft.Padding.symmetric(horizontal=S.LG), height=44,
        ) if busy else kit.primary_button("Tailor résumé", lambda _e: tailor_job(app, job)))
    items.append(kit.secondary_button("Open post", url=job.jd_url))
    items.append(_menu(app, job, detail))
    if app.ext is not None:
        try:
            items += list(app.ext.job_actions(app, job))
        except Exception:  # noqa: BLE001 (a broken add-on must not break the page)
            log.exception("add-on job actions failed")
    return ft.Row(items, spacing=S.MD if app.wide else S.SM, run_spacing=S.SM, wrap=True,
                  vertical_alignment=ft.CrossAxisAlignment.CENTER)


def _menu(app: App, job: Any, detail: bool) -> ft.Control:
    def share(_e: Any) -> None:
        app.launch(words.whatsapp_url(job.role, job.company, job.jd_url))

    items = [
        ft.PopupMenuItem(content="Share on WhatsApp", icon=ft.Icons.IOS_SHARE, on_click=share),
        ft.PopupMenuItem(content="Copy link", icon=ft.Icons.LINK,
                         on_click=lambda _e: app.copy(job.jd_url)),
    ]
    if job.status is Status.DISCOVERED:  # a tailored job stays in the history
        items.insert(0, ft.PopupMenuItem(
            content="Not for me", icon=ft.Icons.NOT_INTERESTED,
            on_click=lambda _e: skip_job(app, job, (lambda: app.go("jobs")) if detail else None)))
    menu = ft.PopupMenuButton(
        icon=ft.Icons.MORE_VERT, icon_color=C.MUTED, tooltip="More actions", items=items,
        bgcolor=C.SURFACE, shape=ft.RoundedRectangleBorder(radius=R.CONTROL),
        size_constraints=ft.BoxConstraints(min_width=44, min_height=44),
    )
    return ft.Semantics(label="More actions", button=True, content=menu)

