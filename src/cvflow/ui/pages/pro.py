"""The Pro page: what it adds, how to get it, and the state of a licence."""

from __future__ import annotations

import shutil
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import flet as ft

from cvflow import extensions, licence
from cvflow.ui import kit
from cvflow.ui.app import App
from cvflow.ui.theme import C, F, S

__all__ = ["build"]

_PERKS = [
    "Every ranked job in each search, grouped, with no daily cap on searches or résumés",
    "Remembers the jobs you have already seen, so each search shows new ones",
    "A note to send to the company, a tracker with reminders, and a watchlist",
    "A list of companies that recently raised funding, and Word (DOCX) résumés",
]


def _fetch(path: str, token: str) -> bytes:
    req = Request(  # noqa: S310 (the address is set by the app, not the user)
        licence.SERVER_URL.rstrip("/") + path, headers={"Authorization": f"Bearer {token}"})
    try:
        with urlopen(req, timeout=60) as resp:  # noqa: S310
            return bytes(resp.read())
    except (URLError, HTTPError, OSError) as exc:
        raise licence.LicenceError(
            "Could not download Pro. Check your internet connection and try again."
        ) from exc


def _activate(
    app: App, payment: kit.Field, email: kit.Field, msg: ft.Text, btn: ft.Control
) -> None:
    if not payment.value or not email.value:
        msg.value, msg.visible = "Enter your payment ID and the email you paid with.", True
        msg.update()
        return
    btn.disabled, msg.visible = True, False
    app.page.update()

    def work() -> None:
        token = licence.activate(payment.value, email.value, licence.device_id(app.home))
        licence.verify(token)
        licence.save(app.home, token)
        archive = _fetch("/bundle", token)
        signature = _fetch("/bundle.sig", token)
        extensions.install_bundle(archive, signature, app.home)
        app.reload_engine()

    def done(_r: Any) -> None:
        app.toast("Pro is on.")
        app.go("pro")

    def failed(exc: Exception) -> None:
        btn.disabled = False
        msg.value, msg.visible = (
            str(exc) if isinstance(exc, (licence.LicenceError, extensions.BundleError))
            else f"Something went wrong: {str(exc)[:160]}"), True

    app.run_bg(work, done, failed)


def _remove(app: App) -> None:
    def go(_e: Any) -> None:
        app.page.pop_dialog()
        (app.home / "licence.token").unlink(missing_ok=True)
        shutil.rmtree(app.home / "pro", ignore_errors=True)
        app.reload_engine()
        app.go("pro")

    app.page.show_dialog(ft.AlertDialog(
        title=kit.heading("Remove Pro?", F.CARD_TITLE),
        content=kit.body("Pro is taken off this computer. Your licence still works on another "
                         "one.", width=420),
        actions=[kit.quiet_button("Cancel", lambda _e: app.page.pop_dialog(), color=C.MUTED),
                 kit.primary_button("Remove", go)]))


def _active(app: App) -> list[ft.Control]:
    until = "no end date"
    token = licence.load_saved(app.home)
    if token:
        try:
            lic = licence.verify(token)
            until = lic.expires.strftime("%d %b %Y") if lic.expires else until
        except licence.LicenceError as exc:
            until = str(exc)
    return [kit.card(ft.Column([
        ft.Row([kit.icon(ft.Icons.CHECK_CIRCLE, 22, C.TEAL),
                kit.heading("Pro is on", F.CARD_TITLE)], spacing=S.SM),
        kit.body(f"Plan: {app.ext.name}. Valid until: {until}.", color=C.MUTED),
        ft.Row([kit.secondary_button("Remove from this computer", lambda _e: _remove(app))]),
    ], spacing=S.MD, tight=True))]


def _buy(app: App) -> list[ft.Control]:
    if not (licence.BUY_URL and licence.SERVER_URL):
        return [kit.card(ft.Column([
            kit.heading("Coming soon", F.CARD_TITLE),
            kit.body("Pro is not on sale yet. Everything in the free version keeps working.",
                     color=C.MUTED)], spacing=S.XS, tight=True))]
    payment = kit.field("Payment ID")
    email = kit.field("Email you paid with", keyboard=ft.KeyboardType.EMAIL)
    msg = kit.text("", F.SMALL + 1, color=C.DANGER, visible=False)
    btn = kit.primary_button("Activate", lambda _e: _activate(app, payment, email, msg, btn))
    return [
        ft.Row([kit.primary_button("Buy Pro", lambda _e: app.launch(licence.BUY_URL))]),
        kit.card(ft.Column([
            kit.heading("I have paid", F.CARD_TITLE),
            kit.small("Paste the payment ID from your receipt and the email you used."),
            payment.control, email.control, msg, ft.Row([btn])], spacing=S.MD, tight=True)),
    ]


def build(app: App) -> ft.Control:
    """The Pro page."""
    blocks: list[ft.Control] = [kit.page_title("cv-flow Pro")]
    if extensions.load_error:
        blocks.append(kit.notice(extensions.load_error, "warn"))
    if app.ext is not None:
        return ft.Column([*blocks, *_active(app)], spacing=S.LG, tight=True)
    prices = ft.Row([
        kit.card(ft.Column([kit.heading("₹999", F.SECTION), kit.small("Once, yours to keep")],
                           spacing=2, tight=True), padding=S.LG),
        kit.card(ft.Column([kit.heading("₹499", F.SECTION), kit.small("For 3 months")],
                           spacing=2, tight=True), padding=S.LG),
    ], spacing=S.MD, wrap=True)
    perks: list[ft.Control] = [
        ft.Row([kit.icon(ft.Icons.CHECK, 20, C.TEAL), kit.body(p, expand=True)],
                    spacing=S.MD, vertical_alignment=ft.CrossAxisAlignment.START) for p in _PERKS]
    blocks += [
        kit.body("The free version is complete. Pro lifts its daily limits and adds tools for "
                 "a longer search.", color=C.MUTED),
        ft.Column(perks, spacing=S.MD), prices,
        kit.small("Still your own AI key. Pro never changes who pays for the AI service."),
        *_buy(app),
    ]
    return ft.Column(blocks, spacing=S.LG, tight=True)
