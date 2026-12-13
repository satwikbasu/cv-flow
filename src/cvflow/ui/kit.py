"""The few shared controls every page is built from. The Pro add-on uses these too.

Every function returns a ready Flet control, takes colours and sizes from ``theme`` and keeps
touch targets at least 44 px high. Keep these signatures stable.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

import flet as ft

from cvflow.ui.theme import MIN_TARGET, C, F, R, S

__all__ = [
    "Chips", "Field", "body", "card", "chips_input", "divider", "empty_state", "field",
    "fit_meter", "flag_label", "heading", "icon", "icon_button", "label", "notice",
    "page_title", "primary_button", "quiet_button", "section", "secondary_button", "small",
    "spinner", "text", "toast",
]

Level = Literal["danger", "warn", "info"]
_LEVEL = {
    "danger": (C.DANGER, C.DANGER_BG, ft.Icons.ERROR_OUTLINE),
    "warn": (C.WARN, C.WARN_BG, ft.Icons.WARNING_AMBER_ROUNDED),
    "info": (C.INFO, C.INFO_BG, ft.Icons.INFO_OUTLINE),
}
_WEIGHT_FONT = {"regular": F.BODY, "medium": F.BODY_MEDIUM, "semi": F.BODY_SEMI}


def text(
    value: str, size: int = F.TEXT, *, weight: str = "regular", color: str = C.INK,
    head: bool = False, **kw: Any,
) -> ft.Text:
    """Text in the app fonts. ``weight``: regular, medium, semi (bold when ``head``)."""
    family = (F.HEAD_BOLD if weight == "bold" else F.HEAD) if head else _WEIGHT_FONT[weight]
    style = kw.pop("style", None) or ft.TextStyle()
    style.letter_spacing = -0.02 * size if head and size >= F.SECTION else 0  # not Material's
    return ft.Text(value, size=size, color=color, font_family=family, style=style, **kw)


def heading(value: str, size: int = F.SECTION, **kw: Any) -> ft.Text:
    """A Space Grotesk heading (32 page title, 22 section, 18 card title)."""
    return text(value, size, head=True, weight="bold" if size >= F.TITLE else "semi", **kw)


def body(value: str, **kw: Any) -> ft.Text:
    """15 px body text."""
    return text(value, **kw)


def small(value: str, **kw: Any) -> ft.Text:
    """13 px muted text."""
    kw.setdefault("color", C.MUTED)
    return text(value, F.SMALL, **kw)


def label(value: str, **kw: Any) -> ft.Text:
    """13 px medium label above a field."""
    return text(value, F.SMALL, weight="medium", **kw)


def icon(name: Any, size: int = 20, color: str = C.MUTED) -> ft.Icon:
    """A decorative icon."""
    return ft.Icon(name, size=size, color=color)


def divider() -> ft.Divider:
    """A hairline."""
    return ft.Divider(height=1, thickness=1, color=C.LINE)


def spinner(size: int = 18) -> ft.ProgressRing:
    """A small busy ring."""
    return ft.ProgressRing(width=size, height=size, stroke_width=2, color=C.TEAL)


def _shape() -> ft.RoundedRectangleBorder:
    return ft.RoundedRectangleBorder(radius=R.CONTROL)


def _button_style(
    bg: Any, fg: str, *, side: ft.BorderSide | None = None, hover: Any = None
) -> ft.ButtonStyle:
    return ft.ButtonStyle(
        bgcolor=bg, color=fg, icon_color=fg, elevation=0, shape=_shape(), side=side,
        overlay_color={ft.ControlState.HOVERED: hover or ft.Colors.with_opacity(0.06, fg),
                       ft.ControlState.FOCUSED: ft.Colors.with_opacity(0.12, fg),
                       ft.ControlState.PRESSED: ft.Colors.with_opacity(0.12, fg)},
        padding=ft.Padding.symmetric(horizontal=S.LG, vertical=S.MD),
        text_style=ft.TextStyle(font_family=F.BODY_SEMI, size=F.TEXT, letter_spacing=0),
    )


def safe_url(url: str | None) -> str | None:
    """The address if it is http or https, else None. Job data is never trusted further."""
    return url if url and url.lower().startswith(("http://", "https://")) else None


def primary_button(
    label_: str, on_click: Callable[..., Any] | None = None, *, icon_: Any = None,
    disabled: bool = False, expand: bool = False, tooltip: str | None = None,
) -> ft.FilledButton:
    """The one filled teal action on a screen."""
    return ft.FilledButton(
        content=label_, icon=icon_, on_click=on_click, disabled=disabled, expand=expand or None,
        height=MIN_TARGET, tooltip=tooltip,
        style=_button_style({ft.ControlState.DEFAULT: C.TEAL,
                             ft.ControlState.DISABLED: C.LINE_STRONG},
                            C.ON_TEAL, hover=ft.Colors.with_opacity(0.14, C.TEAL_DARK)),
    )


def secondary_button(
    label_: str, on_click: Callable[..., Any] | None = None, *, icon_: Any = None,
    disabled: bool = False, url: str | None = None, expand: bool = False,
) -> ft.OutlinedButton:
    """An outlined action."""
    return ft.OutlinedButton(
        content=label_, icon=icon_, on_click=on_click, disabled=disabled, url=safe_url(url),
        height=MIN_TARGET, expand=expand or None,
        style=_button_style(None, C.INK, side=ft.BorderSide(1, C.LINE_STRONG)),
    )


def quiet_button(
    label_: str, on_click: Callable[..., Any] | None = None, *, icon_: Any = None,
    color: str = C.TEAL, url: str | None = None, disabled: bool = False,
    compact: bool = False,
) -> ft.TextButton:
    """A text-only action. ``compact`` removes the side padding so the text lines up."""
    style = _button_style(None, color)
    if compact:
        style.padding = ft.Padding.symmetric(horizontal=S.XS, vertical=S.MD)
    return ft.TextButton(
        content=label_, icon=icon_, on_click=on_click, url=safe_url(url), height=MIN_TARGET,
        disabled=disabled, style=style,
    )


def icon_button(
    icon_: Any, tooltip: str, on_click: Callable[..., Any] | None = None, *,
    color: str = C.MUTED,
) -> ft.IconButton:
    """An icon-only button. The tooltip is also its screen reader label."""
    return ft.IconButton(
        icon=icon_, tooltip=tooltip, on_click=on_click, icon_color=color, icon_size=20,
        width=MIN_TARGET, height=MIN_TARGET, style=ft.ButtonStyle(shape=_shape()),
    )


def page_title(
    title: str, *, sub: str | None = None, actions: list[ft.Control] | None = None,
    stacked: bool = False,
) -> ft.Control:
    """The big heading of a page, an optional muted line, and buttons on the right.

    ``stacked`` puts the buttons under the heading, for narrow screens.
    """
    lines: list[ft.Control] = [heading(title, F.TITLE)]
    if sub:
        lines.append(body(sub, color=C.MUTED))
    left = ft.Column(lines, spacing=S.XS, tight=True, expand=None if stacked else True)
    if not actions:
        return left
    buttons = ft.Row(actions, spacing=S.MD, wrap=True, run_spacing=S.SM,
                     vertical_alignment=ft.CrossAxisAlignment.CENTER)
    if stacked:
        return ft.Column([left, buttons], spacing=S.LG, tight=True)
    return ft.Row([left, buttons], vertical_alignment=ft.CrossAxisAlignment.END,
                  spacing=S.LG)


def section(title: str, *controls: ft.Control, sub: str | None = None) -> ft.Control:
    """A 22 px section heading with its content below."""
    head: list[ft.Control] = [heading(title, F.SECTION)]
    if sub:
        head.append(body(sub, color=C.MUTED))
    return ft.Column([ft.Column(head, spacing=S.XS), *controls], spacing=S.MD)


def card(
    content: ft.Control, *, padding: int = S.XL - 4, on_click: Callable[..., Any] | None = None,
    bgcolor: str = C.SURFACE, border: bool = True,
) -> ft.Container:
    """A white panel with a hairline border and 12 px corners."""
    return ft.Container(
        content=content, padding=padding, bgcolor=bgcolor, border_radius=R.CARD,
        border=ft.Border.all(1, C.LINE) if border else None, on_click=on_click,
    )


def flag_label(level: Level, value: str) -> ft.Control:
    """A small icon and text label for a job flag (warn or info, danger for likely scams)."""
    fg, _bg, ic = _LEVEL[level]
    return ft.Row(
        [ft.Icon(ic, size=15, color=fg), text(value, F.SMALL, weight="medium", color=fg,
                                              expand=True)],
        spacing=S.SM, tight=True, vertical_alignment=ft.CrossAxisAlignment.START,
    )


def notice(
    value: str, level: Level = "warn", *, action: str | None = None,
    on_action: Callable[..., Any] | None = None,
) -> ft.Control:
    """A quiet coloured strip with a sentence and, if there is one, an action."""
    fg, bg, ic = _LEVEL[level]
    row: list[ft.Control] = [
        ft.Icon(ic, size=18, color=fg), text(value, F.SMALL + 1, color=fg, expand=True),
    ]
    if action:
        row.append(quiet_button(action, on_action, color=fg))
    return ft.Container(
        ft.Row(row, spacing=S.MD, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=bg, border_radius=R.CONTROL, padding=ft.Padding.symmetric(
            horizontal=S.LG, vertical=S.SM),
    )


def fit_meter(score: int | None) -> ft.Control:
    """The fit number with a 64 px bar and the word fit."""
    if score is None:
        return ft.Container()
    value = max(0, min(100, score))
    bar = ft.Container(
        ft.Container(bgcolor=C.TEAL, width=64 * value / 100, height=4, border_radius=2),
        width=64, height=4, bgcolor=C.SUNKEN, border_radius=2, alignment=ft.Alignment.CENTER_LEFT,
    )
    return ft.Column(
        [ft.Row([text(str(value), F.CARD_TITLE, head=True, weight="semi"),
                 small("fit")], spacing=S.XS, tight=True,
                vertical_alignment=ft.CrossAxisAlignment.END), bar],
        spacing=S.XS, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END,
    )


def empty_state(
    title: str, value: str, action: ft.Control | None = None,
) -> ft.Control:
    """A calm one-sentence empty state with an optional button."""
    items: list[ft.Control] = [heading(title, F.CARD_TITLE), body(value, color=C.MUTED)]
    if action:
        items.append(ft.Container(action, margin=ft.Margin.only(top=S.SM)))
    return card(ft.Column(items, spacing=S.SM, tight=True), padding=S.XL + S.SM)


class Field:
    """A labelled text field with an inline error line. ``control`` goes on the page."""

    def __init__(
        self, label_: str, value: str = "", *, hint: str = "", password: bool = False,
        multiline: bool = False, on_submit: Callable[..., Any] | None = None,
        on_change: Callable[[str], Any] | None = None, keyboard: ft.KeyboardType | None = None,
        width: int | None = None, help_: str | None = None,
    ) -> None:
        self._on_change = on_change
        self.tf = ft.TextField(
            value=value, hint_text=hint or None, password=password,
            can_reveal_password=password, multiline=multiline, min_lines=3 if multiline else None,
            max_lines=6 if multiline else 1, on_submit=on_submit, on_change=self._changed,
            keyboard_type=keyboard or ft.KeyboardType.TEXT, border_radius=R.CONTROL,
            border_color=C.LINE_STRONG,
            focused_border_color=C.TEAL, focused_border_width=2, bgcolor=C.SURFACE, filled=True,
            focused_bgcolor=C.SURFACE,
            text_style=ft.TextStyle(font_family=F.BODY, size=F.TEXT, color=C.INK,
                                    letter_spacing=0),
            hint_style=ft.TextStyle(font_family=F.BODY, size=F.TEXT, color=C.MUTED,
                                    letter_spacing=0),
            content_padding=ft.Padding.symmetric(horizontal=S.LG, vertical=S.MD),
            cursor_color=C.TEAL, tooltip=label_, expand=True if width is None else None,
        )
        self._err = text("", F.SMALL, color=C.DANGER, visible=False)
        parts: list[ft.Control] = [label(label_)]
        if help_:
            parts.append(small(help_))
        parts += [self.tf, self._err]
        self.control = ft.Column(parts, spacing=S.XS, tight=True, width=width)

    def _changed(self, _e: Any) -> None:
        if self._err.visible:
            self.set_error(None)
        if self._on_change:
            self._on_change(self.value)

    @property
    def value(self) -> str:
        return str(self.tf.value or "").strip()

    @value.setter
    def value(self, new: str) -> None:
        self.tf.value = new

    def set_error(self, message: str | None) -> None:
        """Show a plain sentence under the field, or clear it with None."""
        self._err.value = message or ""
        self._err.visible = bool(message)
        self.tf.border_color = C.DANGER if message else C.LINE_STRONG
        if self.control.page:
            self.control.update()


def field(label_: str, value: str = "", **kw: Any) -> Field:
    """A labelled text field with an inline error line."""
    return Field(label_, value, **kw)


class Chips:
    """A chips input: a list of short phrases, quick suggestions and a free-text box."""

    def __init__(
        self, label_: str, values: list[str], *, suggestions: list[str] | None = None,
        hint: str = "Type and press Enter", help_: str | None = None,
        on_change: Callable[[list[str]], Any] | None = None,
    ) -> None:
        self.values = list(values)
        self._suggest = suggestions or []
        self._on_change = on_change
        self._row = ft.Row(spacing=S.SM, run_spacing=S.SM, wrap=True)
        self._sug = ft.Row(spacing=S.SM, run_spacing=S.SM, wrap=True)
        self.entry = Field(label_, hint=hint, on_submit=self._submit, help_=help_)
        self.entry.tf.on_blur = self._submit
        self.control = ft.Column([self.entry.control, self._row, self._sug], spacing=S.SM,
                                 tight=True)
        self._draw()

    def _submit(self, _e: Any = None) -> None:
        for part in self.entry.value.split(","):
            self.add(part)
        self.entry.value = ""
        if self.control.page:
            self.entry.tf.update()

    def add(self, value: str) -> None:
        """Add one phrase (ignored when empty or already there)."""
        value = " ".join(value.split())
        if value and value.lower() not in {v.lower() for v in self.values}:
            self.values.append(value)
            self._changed()

    def remove(self, value: str) -> None:
        """Remove one phrase."""
        self.values = [v for v in self.values if v != value]
        self._changed()

    def _changed(self) -> None:
        self._draw()
        self.entry.set_error(None)
        if self._on_change:
            self._on_change(self.values)
        if self.control.page:
            self.control.update()

    def _draw(self) -> None:
        self._row.controls = [self._chip(v) for v in self.values]
        have = {v.lower() for v in self.values}
        self._sug.controls = [
            ft.Container(
                text(s, F.SMALL, color=C.MUTED), padding=ft.Padding.symmetric(
                    horizontal=S.MD, vertical=S.SM), border_radius=8,
                border=ft.Border.all(1, C.LINE), on_click=lambda _e, s=s: self.add(s),
                tooltip=f"Add {s}", ink=True,
            )
            for s in self._suggest if s.lower() not in have
        ]

    def _chip(self, value: str) -> ft.Control:
        return ft.Container(
            ft.Row([
                text(value, F.SMALL + 1, weight="medium"),
                ft.Container(ft.Icon(ft.Icons.CLOSE, size=16, color=C.MUTED),
                             on_click=lambda _e, v=value: self.remove(v), tooltip=f"Remove {value}",
                             padding=2, ink=True, border_radius=8),
            ], spacing=S.XS, tight=True),
            bgcolor=C.SUNKEN, border_radius=8,
            padding=ft.Padding(left=S.MD, top=S.XS + 2, right=S.XS + 2, bottom=S.XS + 2),
        )

    def set_error(self, message: str | None) -> None:
        """Show an error under the input."""
        self.entry.set_error(message)


def chips_input(label_: str, values: list[str], **kw: Any) -> Chips:
    """A chips input. Read ``.values``, put ``.control`` on the page."""
    return Chips(label_, values, **kw)


def toast(
    page: ft.Page, value: str, *, undo: Callable[[], Any] | None = None,
    on_close: Callable[[], Any] | None = None, seconds: float = 4,
) -> None:
    """A short message at the bottom. With ``undo`` it stays 6 seconds and has an Undo action."""
    def _undo(_e: Any) -> None:
        if undo:
            undo()

    snack = ft.SnackBar(
        content=text(value, F.TEXT, color=C.GROUND, weight="medium"),
        bgcolor=C.INK, behavior=ft.SnackBarBehavior.FLOATING, width=420,
        duration=ft.Duration(milliseconds=int((6 if undo else seconds) * 1000)),
        shape=ft.RoundedRectangleBorder(radius=R.CONTROL),
        action=ft.SnackBarAction(label="Undo", text_color=C.TEAL_SOFT, on_click=_undo)
        if undo else None,
        on_dismiss=(lambda _e: on_close()) if on_close else None,
    )
    page.show_dialog(snack)
