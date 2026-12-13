"""First-run setup: one thing per screen, and every answer kept when you go back."""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import flet as ft

from cvflow.settings import PRESETS, Preset, preference_changes, provider_changes
from cvflow.ui import kit, words
from cvflow.ui.app import App
from cvflow.ui.theme import C, F, R, S

__all__ = ["build"]

STEPS = 4
MAX_BYTES = 5 * 1024 * 1024
EXTENSIONS = ["pdf", "docx", "txt"]
STAGES = ["Reading your résumé", "Writing your profile", "Building your résumé PDF"]
_TERMS = ["Software engineer", "Data analyst", "Product manager", "Designer", "Marketing"]
_PLACES = ["India", "Remote", "Bengaluru", "Mumbai", "Delhi", "Kolkata", "Hyderabad", "Pune"]


@dataclass
class Data:
    step: int = 1
    provider: str = "groq"
    key: str = ""
    base_url: str = ""
    model: str = ""
    ai_ok: bool = False
    replacing: bool = False  # came from Résumés, so Back returns there
    file_name: str = ""
    file_bytes: bytes = b""
    terms: list[str] = field(default_factory=list)
    places: list[str] = field(default_factory=list)
    years: str = ""
    min_pay: str = ""
    target_pay: str = ""
    # step 4
    running: bool = False
    stage: int = 0
    error: str | None = None
    pdf: bytes | None = None
    notes: list[str] = field(default_factory=list)


def _preset(d: Data) -> Preset:
    base = next(p for p in PRESETS if p.id == d.provider)
    if d.provider == "custom":
        return dataclasses.replace(base, base_url=d.base_url.strip(), model=d.model.strip())
    if d.provider == "ollama" and d.model.strip():
        return dataclasses.replace(base, model=d.model.strip())
    return base


def _shell(app: App, d: Data, content: list[ft.Control], buttons: list[ft.Control]) -> ft.Control:
    brand = ft.Row(
        [ft.Image(src="icon.png", width=28, height=28, border_radius=7, semantics_label="cv-flow"),
         kit.heading("cv-flow", 20)], spacing=S.MD)
    head: list[ft.Control] = [brand]
    if d.step > 1:
        head += [
            ft.Container(height=S.LG),
            kit.small(f"Step {d.step} of {STEPS}", weight="medium"),
            ft.ProgressBar(value=d.step / STEPS, height=3, color=C.TEAL, bgcolor=C.LINE,
                           border_radius=2, semantics_label="Setup progress"),
        ]
    foot = ft.Row(buttons, spacing=S.MD, wrap=True, run_spacing=S.SM,
                  alignment=ft.MainAxisAlignment.START)
    column = ft.Column(
        [*head, ft.Container(height=S.XL), *content, ft.Container(height=S.SM), foot],
        spacing=S.LG, tight=True,
    )
    side = S.LG if not app.wide else S.XXL
    box = app.fit(ft.Container(column), 580, side)
    return ft.Column(
        [ft.Container(ft.Row([box], alignment=ft.MainAxisAlignment.CENTER,
                             vertical_alignment=ft.CrossAxisAlignment.START),
                      padding=ft.Padding(left=0, top=S.XXL, right=0, bottom=S.XXXL))],
        scroll=ft.ScrollMode.AUTO, expand=True,
    )


def _go(app: App, d: Data, step: int) -> None:
    d.step = step
    app.refresh()


# step 1

def _welcome(app: App, d: Data) -> ft.Control:
    where = "this server" if app.web else "this computer"
    points = [
        (ft.Icons.SHIELD_OUTLINED, "Finds jobs and filters out scams."),
        (ft.Icons.DESCRIPTION_OUTLINED, "Tailors your résumé for each one."),
        (ft.Icons.TOUCH_APP_OUTLINED, "You always apply yourself."),
    ]
    rows: list[ft.Control] = [
        ft.Row([kit.icon(i, 22, C.TEAL), kit.body(t)], spacing=S.MD) for i, t in points]
    privacy = kit.small(
        f"Everything stays on {where}. Only your résumé text and job posts go to the AI service "
        "you choose."
    )
    content: list[ft.Control] = [
        kit.heading("Find jobs worth applying to.", F.TITLE),
        ft.Column(rows, spacing=S.MD), privacy,
    ]
    return _shell(app, d, content,
                  [kit.primary_button("Get started", lambda _e: _go(app, d, 2))])


# step 2

def _ai(app: App, d: Data) -> ft.Control:
    preset = _preset(d)
    status = kit.text("", F.SMALL + 1, color=C.DANGER, visible=False)
    busy = ft.Row([kit.spinner(), kit.small("Testing your key")], spacing=S.SM, visible=False)
    fields: dict[str, kit.Field] = {}

    def pick(pid: str) -> None:
        d.provider = pid
        d.model = d.base_url = ""
        app.refresh()

    cards: list[ft.Control] = []
    for p in PRESETS:
        on = p.id == d.provider
        title: list[ft.Control] = [kit.text(p.label.replace(" (recommended)", ""), weight="semi")]
        if p.id == "groq":
            title.append(ft.Container(
                kit.text("Recommended", 12, weight="medium", color=C.TEAL),
                bgcolor=C.TEAL_SOFT, border_radius=6,
                padding=ft.Padding.symmetric(horizontal=S.SM, vertical=2)))
        cards.append(ft.Container(
            ft.Row([
                ft.Icon(ft.Icons.RADIO_BUTTON_CHECKED if on else ft.Icons.RADIO_BUTTON_UNCHECKED,
                        size=20, color=C.TEAL if on else C.MUTED),
                ft.Column([ft.Row(title, spacing=S.SM, wrap=True), kit.small(p.note)],
                          spacing=2, expand=True, tight=True)], spacing=S.MD,
                vertical_alignment=ft.CrossAxisAlignment.START),
            padding=S.LG, border_radius=R.CARD, bgcolor=C.TEAL_SOFT if on else C.SURFACE,
            border=ft.Border.all(2 if on else 1, C.TEAL if on else C.LINE),
            on_click=lambda _e, pid=p.id: pick(pid), ink=True, key=f"ai-{p.id}",
        ))

    detail: list[ft.Control] = []
    if preset.id == "custom":
        fields["base_url"] = kit.field("Web address", d.base_url,
                                       hint="https://example.com/v1",
                                       on_change=lambda v: setattr(d, "base_url", v))
        fields["model"] = kit.field("Model name", d.model,
                                    on_change=lambda v: setattr(d, "model", v))
        detail += [fields["base_url"].control, fields["model"].control]
    if preset.id == "ollama":
        fields["model"] = kit.field("Model", d.model or preset.model,
                                    help_="Install it first with: ollama pull " + preset.model,
                                    on_change=lambda v: setattr(d, "model", v))
        detail.append(fields["model"].control)
    if preset.needs_key:
        if preset.key_url:
            detail.append(ft.Column([
                _numbered(1, "Open the page where keys are made."),
                kit.secondary_button("Open the key page", url=preset.key_url,
                                     icon_=ft.Icons.OPEN_IN_NEW),
                _numbered(2, "Create a key and copy it."),
                _numbered(3, "Paste it here."),
            ], spacing=S.SM))
        fields["key"] = kit.field("Your key", d.key, password=True,
                                  on_change=lambda v: setattr(d, "key", v),
                                  on_submit=lambda _e: test())
        detail.append(fields["key"].control)

    def test() -> None:
        if preset.needs_key and not d.key.strip():
            fields["key"].set_error("Paste your key first.")
            return
        if preset.id == "custom" and not (d.base_url.strip() and d.model.strip()):
            status.value, status.visible = "Fill in the web address and the model name.", True
            status.update()
            return
        busy.visible, status.visible = True, False
        go_btn.disabled = True
        app.page.update()

        def work() -> str | None:
            problem = app.state.test_key(preset, d.key.strip())
            if problem is None:
                app.state.change_config(provider_changes(preset, d.key))
            return problem

        def done(problem: str | None) -> None:
            if problem:
                busy.visible, go_btn.disabled = False, False
                status.value, status.visible = problem, True
            else:
                d.ai_ok = True
                d.step = 3
                app.refresh()

        app.run_bg(work, done, lambda exc: done(f"Something went wrong: {str(exc)[:160]}"))

    go_btn = kit.primary_button("Test and continue", lambda _e: test())
    content: list[ft.Control] = [
        kit.heading("Connect an AI service", F.TITLE),
        kit.body("cv-flow uses an AI service to read job posts and tailor your résumé. "
                 "You use your own account, so there is no extra cost from us.", color=C.MUTED),
        ft.Column(cards, spacing=S.SM), ft.Column(detail, spacing=S.MD), busy, status,
    ]
    return _shell(app, d, content, [kit.quiet_button("Back", lambda _e: _go(app, d, 1),
                                                     color=C.MUTED), go_btn])


def _numbered(n: int, value: str) -> ft.Control:
    dot = ft.Container(kit.text(str(n), 12, weight="semi", color=C.TEAL), width=22, height=22,
                       bgcolor=C.TEAL_SOFT, border_radius=11, alignment=ft.Alignment.CENTER)
    return ft.Row([dot, kit.body(value)], spacing=S.MD)


# step 3

def _about_you(app: App, d: Data) -> ft.Control:
    file_err = kit.text("", F.SMALL, color=C.DANGER, visible=False)
    drop = ft.Container()

    def show_drop() -> None:
        if d.file_name:
            drop.content = ft.Row([
                kit.icon(ft.Icons.DESCRIPTION_OUTLINED, 22, C.TEAL),
                kit.body(d.file_name, weight="medium", expand=True, no_wrap=True,
                         overflow=ft.TextOverflow.ELLIPSIS),
                kit.quiet_button("Remove", remove, color=C.MUTED)], spacing=S.MD)
            drop.on_click = None
        else:
            drop.content = ft.Column([
                kit.icon(ft.Icons.UPLOAD_FILE, 28, C.TEAL),
                kit.text("Choose your résumé", weight="semi"),
                kit.small("PDF, DOCX or TXT, up to 5 MB")], spacing=S.XS,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER)
            drop.on_click = lambda _e: app.page.run_task(choose)
        drop.padding = S.LG if d.file_name else S.XL
        drop.border_radius = R.CARD
        drop.bgcolor = C.SURFACE if d.file_name else C.SUNKEN
        drop.border = ft.Border.all(1, C.LINE)
        drop.alignment = ft.Alignment.CENTER
        drop.ink = not d.file_name
        drop.key = "drop"

    def remove(_e: Any) -> None:
        d.file_name, d.file_bytes = "", b""
        show_drop()
        drop.update()

    async def choose() -> None:
        files = await ft.FilePicker().pick_files(
            dialog_title="Choose your résumé", allowed_extensions=EXTENSIONS, with_data=True)
        if not files:
            return
        f = files[0]
        data = f.bytes or b""
        if not data and f.path:
            data = Path(f.path).read_bytes()
        suffix = Path(f.name).suffix.lower().lstrip(".")
        problem = None
        if suffix not in EXTENSIONS:
            problem = "That file type is not supported. Use a PDF, DOCX or TXT file."
        elif len(data) > MAX_BYTES:
            problem = "That file is bigger than 5 MB. Use a smaller one."
        elif not data:
            problem = "That file is empty."
        file_err.value, file_err.visible = problem or "", bool(problem)
        if not problem:
            d.file_name, d.file_bytes = f.name, data
            show_drop()
        app.page.update()

    show_drop()

    terms = kit.chips_input("Jobs to look for", d.terms, suggestions=_TERMS,
                            hint="For example Data analyst",
                            on_change=lambda v: setattr(d, "terms", v))
    places = kit.chips_input("Where", d.places, suggestions=_PLACES, hint="A city or Remote",
                             on_change=lambda v: setattr(d, "places", v))
    years = kit.field("Years of experience", d.years, hint="0", width=140,
                      keyboard=ft.KeyboardType.NUMBER,
                      on_change=lambda v: setattr(d, "years", v))
    low = kit.field("Minimum pay (₹ lakh a year)", d.min_pay, hint="Optional", width=200,
                    keyboard=ft.KeyboardType.NUMBER,
                    on_change=lambda v: setattr(d, "min_pay", v))
    high = kit.field("Pay you are hoping for", d.target_pay, hint="Optional", width=200,
                     keyboard=ft.KeyboardType.NUMBER,
                     on_change=lambda v: setattr(d, "target_pay", v))

    def go_on(_e: Any) -> None:
        d.terms, d.places = terms.values, places.values
        d.years, d.min_pay, d.target_pay = years.value, low.value, high.value
        _answers, errs = words.validate_answers(
            file_name=d.file_name, terms=d.terms, locations=d.places, years=d.years,
            min_pay=d.min_pay, target_pay=d.target_pay)
        file_err.value, file_err.visible = errs.get("file", ""), "file" in errs
        terms.set_error(errs.get("terms"))
        places.set_error(errs.get("locations"))
        years.set_error(errs.get("years"))
        low.set_error(errs.get("min_pay"))
        high.set_error(errs.get("target_pay"))
        if errs:
            app.page.update()
            return
        d.error = None
        d.step = 4
        app.refresh()

    def back3(_e: Any) -> None:
        if d.replacing:
            app.wizard = None
            app.go("resumes")
        else:
            _go(app, d, 2)

    content: list[ft.Control] = [
        kit.heading("Your résumé", F.TITLE),
        kit.body("Add your current résumé and tell cv-flow what you are looking for.",
                 color=C.MUTED),
        ft.Column([drop, file_err], spacing=S.XS),
        terms.control, places.control,
        ft.Row([years.control, low.control, high.control], spacing=S.LG, run_spacing=S.LG,
               wrap=True, vertical_alignment=ft.CrossAxisAlignment.START),
    ]
    return _shell(app, d, content, [
        kit.quiet_button("Back", back3, color=C.MUTED),
        kit.primary_button("Continue", go_on)])


# step 4

def _stage_row(label_: str, state: str) -> ft.Control:
    mark: ft.Control = (
        kit.spinner(20) if state == "now"
        else kit.icon(ft.Icons.CHECK_CIRCLE, 22, C.TEAL) if state == "done"
        else kit.icon(ft.Icons.RADIO_BUTTON_UNCHECKED, 22, C.LINE_STRONG))
    return ft.Row([ft.Container(mark, width=24, alignment=ft.Alignment.CENTER),
                   kit.body(label_, color=C.INK if state != "wait" else C.MUTED,
                            weight="semi" if state == "now" else "regular")],
                  spacing=S.MD)


def _slug(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(name).stem)[:40] or "resume"
    return stem + Path(name).suffix.lower()


def _start(app: App, d: Data) -> None:
    answers, _ = words.validate_answers(
        file_name=d.file_name, terms=d.terms, locations=d.places, years=d.years,
        min_pay=d.min_pay, target_pay=d.target_pay)
    if answers is None:
        _go(app, d, 3)
        return
    if not app.state.begin_work():
        app.toast(app.state.BUSY)
        return
    d.running, d.stage, d.error, d.pdf, d.notes = True, 0, None, None, []

    def note(line: str) -> None:
        if (i := words.onboard_stage(line)) is not None and i != d.stage:
            d.stage = i
            app.refresh()

    def work() -> Any:
        upload = app.home / "data" / "upload" / _slug(d.file_name)
        upload.parent.mkdir(parents=True, exist_ok=True)
        upload.write_bytes(d.file_bytes)
        facts = {"locations": ", ".join(answers.locations), "yoe_have": str(answers.years)}
        if answers.min_lpa:
            facts["min_ctc_lpa"] = str(answers.min_lpa)
        if answers.target_lpa:
            facts["top_ctc_lpa"] = str(answers.target_lpa)
        outcome = app.engine.onboard.run_auto([upload], facts, True, note)
        if outcome.pdf_path is not None:
            # The person's own answers win over what the profile step guessed.
            app.state.change_config(preference_changes(
                years=answers.years, min_lpa=answers.min_lpa, target_lpa=answers.target_lpa,
                locations=answers.locations, search_terms=answers.terms))
            return outcome, Path(outcome.pdf_path).read_bytes()
        return outcome, None

    def done(result: Any) -> None:
        outcome, pdf = result
        app.state.end_work()
        d.running = False
        if pdf is None:
            lines = words.review_items(outcome.report)
            d.error = (lines[0] if lines else "The résumé step did not finish.")
        else:
            d.pdf, d.notes = pdf, words.review_items(outcome.report)
        app.refresh()

    def failed(exc: Exception) -> None:
        app.state.end_work()
        d.running = False
        d.error = f"Something went wrong: {str(exc)[:200]}"
        app.refresh()

    app.run_bg(work, done, failed)


def _building(app: App, d: Data) -> ft.Control:
    if not d.running and d.pdf is None and d.error is None:
        _start(app, d)
    if d.error is not None:
        content: list[ft.Control] = [
            kit.heading("Setup stopped", F.TITLE),
            kit.notice(d.error, "danger"),
            kit.body("Nothing is lost. You can try again, or go back and change your answers.",
                     color=C.MUTED),
        ]
        return _shell(app, d, content, [
            kit.quiet_button("Back", lambda _e: _go(app, d, 3), color=C.MUTED),
            kit.primary_button("Try again", lambda _e: _retry(app, d))])
    if d.pdf is not None:
        return _review(app, d)
    rows = [_stage_row(s, "done" if i < d.stage else "now" if i == d.stage else "wait")
            for i, s in enumerate(STAGES)]
    content = [
        kit.heading("Building your profile", F.TITLE),
        kit.body("This can take a few minutes. You can leave this window open.", color=C.MUTED),
        ft.Column(rows, spacing=S.LG),
    ]
    return _shell(app, d, content, [kit.quiet_button("Back", None, color=C.MUTED,
                                                     disabled=True)])


def _retry(app: App, d: Data) -> None:
    d.error = None
    app.refresh()


def _review(app: App, d: Data) -> ft.Control:
    notes: list[ft.Control] = [
        ft.Row([kit.icon(ft.Icons.CHECK_BOX_OUTLINE_BLANK, 20, C.MUTED),
                kit.body(n, expand=True)], spacing=S.MD,
               vertical_alignment=ft.CrossAxisAlignment.START)
        for n in d.notes
    ] or [kit.body("Nothing needs your attention.", color=C.MUTED)]
    pdf = d.pdf or b""

    async def save(_e: Any) -> None:
        await app.save_file("Resume.pdf", pdf)

    def finish(_e: Any) -> None:
        app.wizard = None
        app.reload_engine()
        app.go("jobs")

    content: list[ft.Control] = [
        kit.heading("Check your résumé", F.TITLE),
        kit.body("This is the résumé cv-flow built from your file. Read it before you search. "
                 "Every tailored résumé starts from this one.", color=C.MUTED),
        kit.secondary_button("Save PDF", save, icon_=ft.Icons.DOWNLOAD),
        kit.card(ft.Column([kit.heading("Worth a look", F.CARD_TITLE), *notes], spacing=S.MD,
                           tight=True)),
    ]
    return _shell(app, d, content, [kit.primary_button("Find jobs", finish)])


def build(app: App) -> ft.Control:
    """The setup wizard, at the step the person is on."""
    d: Data = app.wizard or Data()
    app.wizard = d
    page = {1: _welcome, 2: _ai, 3: _about_you, 4: _building}[d.step]
    return page(app, d)
