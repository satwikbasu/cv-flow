"""The server login. Nothing else is built until the password is right."""

from __future__ import annotations

from typing import Any

import flet as ft

from cvflow.ui import kit
from cvflow.ui.app import SESSION_KEY, App
from cvflow.ui.theme import C, F, R, S

__all__ = ["build"]


def build(app: App) -> ft.Control:
    """The login screen."""
    pw = kit.field("Password", password=True)
    msg = kit.text("", F.SMALL + 1, color=C.DANGER, visible=False)

    async def enter(_e: Any = None) -> None:
        auth = app.state.auth
        ok, wait = auth.check(pw.value) if auth else (False, 0)
        if ok and auth:
            token = auth.new_session()
            await ft.SharedPreferences().set(SESSION_KEY, token)
            app._token = token
            app._checked = (0.0, False)
            app.page.controls = []
            app.enter()
            return
        pw.set_error(None)
        msg.value = (
            f"Too many tries. Wait {wait} seconds and try again." if wait
            else "That password is not right.")
        msg.visible = True
        msg.update()

    pw.tf.on_submit = enter
    card = ft.Container(
        ft.Column([
            ft.Row([ft.Image(src="icon.png", width=32, height=32, border_radius=8,
                             semantics_label="cv-flow"), kit.heading("cv-flow", 24)],
                   spacing=S.MD),
            kit.body("Enter the password for this server.", color=C.MUTED),
            pw.control, msg, ft.Row([kit.primary_button("Log in", enter, expand=True)]),
        ], spacing=S.LG, tight=True),
        width=400, padding=S.XXL, bgcolor=C.SURFACE, border_radius=R.CARD,
        border=ft.Border.all(1, C.LINE),
    )
    return ft.Container(
        ft.Column([ft.Container(card, margin=ft.Margin.symmetric(horizontal=S.LG))],
                  alignment=ft.MainAxisAlignment.CENTER,
                  horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True,
                  scroll=ft.ScrollMode.AUTO),
        expand=True, alignment=ft.Alignment.CENTER,
    )
