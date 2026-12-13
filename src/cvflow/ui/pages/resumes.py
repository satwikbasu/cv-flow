"""The master résumé and every tailored résumé, newest first."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import flet as ft

from cvflow.ui import kit, words
from cvflow.ui.app import App
from cvflow.ui.pages import common
from cvflow.ui.pages.wizard import Data
from cvflow.ui.theme import F, S

log = logging.getLogger("cvflow.ui")
__all__ = ["build"]


def _master_pdf(app: App) -> Path:
    return Path(app.engine.config.resume.output_dir) / "onboarding.pdf"


def _replace(app: App) -> None:
    def go(_e: Any) -> None:
        app.page.pop_dialog()
        app.wizard = Data(step=3, ai_ok=True, replacing=True)
        app.go("setup")

    dlg = ft.AlertDialog(
        title=kit.heading("Replace your résumé?", F.CARD_TITLE),
        content=kit.body("cv-flow will read your new file and write your profile and master "
                         "résumé again. Résumés you already tailored are kept.", width=420),
        actions=[kit.quiet_button("Cancel", lambda _e: app.page.pop_dialog(), color="muted"),
                 kit.primary_button("Replace résumé", go)],
    )
    app.page.show_dialog(dlg)


def _when(iso: str | None) -> str:
    day = words.day_of(iso)
    return f"{day.day} {day:%b %Y}" if day else ""


def build(app: App) -> ft.Control:
    """The Résumés page."""
    master = _master_pdf(app)

    async def save_master(_e: Any) -> None:
        await app.save_file("Resume.pdf", master.read_bytes())

    actions: list[ft.Control] = []
    if master.is_file():
        actions.append(kit.primary_button("Save PDF", save_master, icon_=ft.Icons.DOWNLOAD))
    actions.append(kit.secondary_button("Replace résumé", lambda _e: _replace(app)))
    if app.ext is not None and hasattr(app.ext, "resume_actions"):
        try:
            actions += list(app.ext.resume_actions(app))
        except Exception:  # noqa: BLE001 (a broken add-on must not break the page)
            log.exception("add-on résumé actions failed")
    blocks: list[ft.Control] = [
        kit.page_title("Résumés"),
        kit.card(ft.Column([
            kit.heading("Your master résumé", F.CARD_TITLE),
            kit.small("Every tailored résumé starts from this one."),
            ft.Container(ft.Row(actions, spacing=S.MD, wrap=True, run_spacing=S.SM),
                         margin=ft.Margin.only(top=S.SM)),
        ], spacing=S.XS, tight=True)),
    ]
    tailored = app.engine.store.list_tailored()
    blocks.append(kit.heading("Tailored for a job", F.SECTION))
    if not tailored:
        blocks.append(kit.empty_state(
            "None yet", "When you tailor a résumé for a job, it is kept here.",
            kit.secondary_button("Go to jobs", lambda _e: app.go("jobs"))))
    for job in tailored:
        blocks.append(kit.card(ft.Column([
            ft.Row([kit.heading(job.role, F.CARD_TITLE, expand=True),
                    kit.small(_when(job.tailored_at))]),
            kit.small(job.company),
            ft.Container(ft.Row([
                kit.primary_button(
                    "Save PDF", lambda _e, j=job: app.page.run_task(common.save_job_pdf, app, j)),
                kit.secondary_button("What changed", lambda _e, j=job: common.open_notes(app, j)),
            ], spacing=S.MD, wrap=True, run_spacing=S.SM), margin=ft.Margin.only(top=S.SM)),
        ], spacing=S.XS, tight=True)))
    return ft.Column(blocks, spacing=S.LG, tight=True,
                     horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


_ = datetime
