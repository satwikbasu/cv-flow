"""Settings: what to look for, where, the AI service, the daily search, looks and your data."""

from __future__ import annotations

import dataclasses
import re
import shutil
from typing import Any

import flet as ft

import cvflow
from cvflow.settings import PRESETS, preference_changes, provider_changes
from cvflow.ui import kit, theme
from cvflow.ui.app import App
from cvflow.ui.pages import common
from cvflow.ui.theme import C, F, S

__all__ = ["build"]

_SITES = [
    ("feeds", "Company sites and open boards", False),
    ("linkedin", "LinkedIn", True),
    ("indeed", "Indeed", True),
    ("naukri", "Naukri", True),
]
_RISK = (
    "This site does not allow automated searches in its terms. It may block you for a while. "
    "Searches run from your own connection."
)
_TIME = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")


def _card(title: str, *controls: ft.Control, sub: str | None = None) -> ft.Control:
    head: list[ft.Control] = [kit.heading(title, F.CARD_TITLE)]
    if sub:
        head.append(kit.small(sub))
    return kit.card(ft.Column([ft.Column(head, spacing=2, tight=True), *controls], spacing=S.LG,
                              tight=True), padding=S.XL)


def _look_for(app: App) -> ft.Control:
    cfg = app.engine.config
    terms = kit.chips_input("Jobs to look for", list(cfg.discovery.search_terms),
                            hint="For example Data analyst")
    places = kit.chips_input("Where", list(cfg.discovery.locations), hint="A city or Remote")
    years = kit.field("Years of experience", str(cfg.preferences.yoe_have), width=200,
                      keyboard=ft.KeyboardType.NUMBER)
    low = kit.field("Minimum pay (₹ lakh a year)", str(cfg.preferences.min_ctc_lpa or ""),
                    hint="Optional", width=230, keyboard=ft.KeyboardType.NUMBER)
    high = kit.field("Pay you are hoping for", str(cfg.preferences.top_ctc_lpa or ""),
                     hint="Optional", width=230, keyboard=ft.KeyboardType.NUMBER)

    def save(_e: Any) -> None:
        from cvflow.ui import words

        ans, errs = words.validate_answers(
            file_name="x", terms=terms.values, locations=places.values, years=years.value,
            min_pay=low.value, target_pay=high.value)
        terms.set_error(errs.get("terms"))
        places.set_error(errs.get("locations"))
        years.set_error(errs.get("years"))
        low.set_error(errs.get("min_pay"))
        high.set_error(errs.get("target_pay"))
        if ans is None:
            return
        app.state.change_config(preference_changes(
            years=ans.years, min_lpa=ans.min_lpa, target_lpa=ans.target_lpa,
            locations=ans.locations, search_terms=ans.terms))
        app.toast("Saved. The next search uses these.")

    return _card(
        "What to look for", terms.control, places.control,
        ft.Row([years.control, low.control, high.control], spacing=S.LG, run_spacing=S.LG,
               wrap=True, vertical_alignment=ft.CrossAxisAlignment.START),
        ft.Row([kit.primary_button("Save", save)]),
    )


def _where(app: App) -> ft.Control:
    on = set(app.engine.config.discovery.sites)
    rows: list[ft.Control] = []

    def toggle(site: str, risky: bool, sw: ft.Switch) -> None:
        def commit() -> None:
            now = set(app.engine.config.discovery.sites)
            now = now | {site} if sw.value else now - {site}
            order = [s for s, _, _ in _SITES if s in now]
            app.state.change_config({"discovery.sites": order})
            app.toast("Saved.")

        if sw.value and risky and not app.state.prefs.get(f"warned_{site}", False):
            def yes(_e: Any) -> None:
                app.page.pop_dialog()
                app.state.prefs.set(**{f"warned_{site}": True})
                commit()

            def no(_e: Any) -> None:
                app.page.pop_dialog()
                sw.value = False
                sw.update()

            dlg = ft.AlertDialog(
                modal=True, title=kit.heading("Before you turn this on", F.CARD_TITLE),
                content=kit.body(_RISK, width=420),
                actions=[kit.quiet_button("Cancel", no, color=C.MUTED),
                         kit.primary_button("Turn on", yes)])
            app.page.show_dialog(dlg)
        else:
            commit()

    for site, label, risky in _SITES:
        sw = ft.Switch(value=site in on, active_color=C.ON_TEAL, active_track_color=C.TEAL,
                       inactive_track_color=C.SUNKEN, tooltip=label)
        sw.on_change = lambda _e, s=site, r=risky, w=sw: toggle(s, r, w)
        rows.append(ft.Row([kit.body(label, expand=True), sw], height=44,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER))
    return _card("Where to look", *rows,
                 sub="Company sites and open boards are the safe default.")


def _ai(app: App) -> ft.Control:
    cfg = app.engine.config.llm.tailoring
    current = next((p.label.replace(" (recommended)", "") for p in PRESETS
                    if p.id == cfg.provider), cfg.provider)
    form = ft.Column(visible=False, spacing=S.MD, tight=True)
    state = {"id": cfg.provider if cfg.provider in {p.id for p in PRESETS} else "groq"}
    key = kit.field("Your key", password=True, hint="Paste a new key")
    base = kit.field("Web address", hint="https://example.com/v1")
    model = kit.field("Model name")
    msg = kit.text("", F.SMALL + 1, color=C.DANGER, visible=False)
    drop = ft.Dropdown(
        value=state["id"], options=[ft.DropdownOption(p.id, p.label.replace(" (recommended)", ""))
                                    for p in PRESETS],
        border_radius=10, border_color=C.LINE_STRONG, bgcolor=C.SURFACE, filled=True,
        text_style=ft.TextStyle(font_family=F.BODY, size=F.TEXT, color=C.INK), dense=False,
        content_padding=ft.Padding.symmetric(horizontal=S.LG, vertical=S.MD), tooltip="Service",
    )

    def shape(_e: Any = None) -> None:
        state["id"] = str(drop.value)
        p = next(x for x in PRESETS if x.id == state["id"])
        key.control.visible = p.needs_key
        base.control.visible = model.control.visible = p.id == "custom"
        if p.id == "ollama":
            model.control.visible = True
            model.value = p.model
        form.update()

    drop.on_select = shape

    def save(_e: Any) -> None:
        p = next(x for x in PRESETS if x.id == state["id"])
        if p.id == "custom":
            p = dataclasses.replace(p, base_url=base.value, model=model.value)
        elif p.id == "ollama" and model.value:
            p = dataclasses.replace(p, model=model.value)
        if p.needs_key and not key.value:
            key.set_error("Paste your key first.")
            return
        btn.disabled = True
        msg.visible = False
        app.page.update()

        def work() -> str | None:
            problem = app.state.test_key(p, key.value)
            if problem is None:
                app.state.change_config(provider_changes(p, key.value))
            return problem

        def done(problem: str | None) -> None:
            btn.disabled = False
            if problem:
                msg.value, msg.visible = problem, True
            else:
                app.toast("AI service saved.")
                app.refresh()

        app.run_bg(work, done)

    btn = kit.primary_button("Test and save", save)
    form.controls = [drop, key.control, base.control, model.control, msg, ft.Row([btn])]
    base.control.visible = model.control.visible = False

    def open_form(_e: Any) -> None:
        form.visible = True
        shape()
        form.update()

    return _card(
        "AI service",
        ft.Row([kit.body(f"Now using {current}", expand=True),
                kit.secondary_button("Change", open_form)]), form,
        sub="Your key stays in a private file on this " + ("server." if app.web else "computer."),
    )


def _daily(app: App) -> ft.Control:
    prefs = app.state.prefs
    time_ = kit.field("Time", app.engine.config.schedule.daily_discovery_time, width=140,
                      hint="08:00")
    sw = ft.Switch(value=bool(prefs.get("daily", False)), active_color=C.ON_TEAL,
                   active_track_color=C.TEAL, inactive_track_color=C.SUNKEN,
                   tooltip="Search every day")

    def save(_e: Any = None) -> None:
        if not _TIME.match(time_.value):
            time_.set_error("Use hours and minutes, like 08:00.")
            return
        hh, mm = time_.value.split(":")
        prefs.set(daily=bool(sw.value))
        app.state.change_config({"schedule.daily_discovery_time": f"{int(hh):02d}:{mm}"})
        app.toast("Saved.")

    sw.on_change = save
    return _card(
        "Daily search",
        ft.Row([kit.body("Search every day", expand=True), sw], height=44,
               vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Row([time_.control, ft.Container(kit.secondary_button("Save time", save),
                                            margin=ft.Margin.only(top=22))], spacing=S.MD,
               vertical_alignment=ft.CrossAxisAlignment.START),
        sub="Off by default. It runs while cv-flow is open, and once on start if it missed "
            "the time.",
    )


def _looks(app: App) -> ft.Control:
    current = str(app.state.prefs.get("theme", "system"))

    def pick(e: Any) -> None:
        choice = next(iter(e.control.selected), "system")
        app.state.prefs.set(theme=choice)
        app.page.theme_mode = theme.mode(choice)
        app.page.update()

    seg = ft.SegmentedButton(
        selected=[current], allow_multiple_selection=False, on_change=pick,
        segments=[ft.Segment(value=v, label=kit.text(label), ) for v, label in (
            ("light", "Light"), ("dark", "Dark"), ("system", "System"))],
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=theme.R.CONTROL),
            side=ft.BorderSide(1, C.LINE_STRONG), color=C.INK, bgcolor={
                ft.ControlState.SELECTED: C.TEAL_SOFT, ft.ControlState.DEFAULT: C.SURFACE}),
    )
    return _card("Appearance", ft.Row([seg]))


def _plan(app: App) -> ft.Control:
    return _card("Plan", kit.body(app.plan_text()),
                 ft.Row([kit.secondary_button("See Pro" if app.ext is None else "Your plan",
                                              lambda _e: app.go("pro"))]))


def _start_over(app: App) -> None:
    box = kit.field("Type start over to confirm")

    def go(_e: Any) -> None:
        if box.value.lower() != "start over":
            box.set_error("Type start over exactly, or press Cancel.")
            return
        app.page.pop_dialog()
        if not app.state.begin_work():
            app.toast(app.state.BUSY)
            return
        try:
            app.engine.store.close()
            for name in ("data", "profile", "resume"):
                shutil.rmtree(app.home / name, ignore_errors=True)
            (app.home / "last_run.json").unlink(missing_ok=True)
            left = [n for n in ("data", "profile", "resume") if (app.home / n).exists()]
            app.state.reload()
        finally:
            app.state.end_work()
        if left:
            app.toast(f"Not everything was deleted. Close anything that uses {', '.join(left)} "
                      f"in {app.home} and delete it yourself.")
            app.refresh()
            return
        app.wizard = None
        app.go("setup")

    dlg = ft.AlertDialog(
        modal=True, title=kit.heading("Start over?", F.CARD_TITLE),
        content=ft.Column([kit.body("This deletes your profile, your résumés, your jobs and "
                                    "your history. Your AI key, licence, search settings and logs are kept; "
                                    "delete the folder to remove everything."),
                           box.control], tight=True, width=420, spacing=S.MD),
        actions=[kit.quiet_button("Cancel", lambda _e: app.page.pop_dialog(), color=C.MUTED),
                 kit.primary_button("Delete and start over", go)])
    app.page.show_dialog(dlg)


def _data(app: App) -> ft.Control:
    rows: list[ft.Control] = [
        kit.small("Everything cv-flow keeps is in this folder:"),
        kit.body(str(app.home), selectable=True, weight="medium"),
    ]
    buttons: list[ft.Control] = []
    if not app.web:
        buttons.append(kit.secondary_button(
            "Open folder", lambda _e: app.launch(app.home.as_uri())))
    buttons.append(kit.secondary_button("Start over", lambda _e: _start_over(app)))
    if app.web:
        buttons.append(kit.secondary_button(
            "Log out", lambda _e: app.page.run_task(app.log_out)))
    return _card("Your data", *rows, ft.Row(buttons, spacing=S.MD, wrap=True, run_spacing=S.SM))


def _about(app: App) -> ft.Control:
    return _card(
        "About",
        kit.body(f"cv-flow {cvflow.__version__}"),
        kit.small("Free software under the AGPL-3.0 licence. Never applies for you. It "
                  "rewords what you wrote and blocks new numbers, tools and seniority claims, "
                  "but read every résumé before you send it."),
        ft.Row([kit.quiet_button("GitHub", url="https://github.com/satwikbasu/cv-flow",
                                 icon_=ft.Icons.OPEN_IN_NEW, compact=True)]),
    )


def build(app: App) -> ft.Control:
    """The Settings page."""
    parts = [_look_for(app), _where(app), _ai(app), _daily(app), _looks(app), _plan(app),
             _data(app), _about(app)]
    return ft.Column([kit.page_title("Settings"), *parts], spacing=S.LG, tight=True,
                     horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


_ = common
