"""Design tokens. Nothing else in the app may hard-code a colour, size or font.

Colours are stored as Material colour-scheme roles, so a control that says ``bgcolor=C.SURFACE``
follows the light or dark theme by itself, with no rebuild when the theme changes.
"""

from __future__ import annotations

from typing import Any, cast

import flet as ft

__all__ = [
    "C", "F", "R", "S", "DARK", "LIGHT", "FONTS", "MIN_TARGET", "SIDEBAR_W", "WIDE_FROM",
    "build_themes", "mode",
]

def _c(role: str) -> str:
    """Flet's name for a colour-scheme role (no underscores)."""
    return role.replace("_", "")


# Role names used in the app. The hex values for each theme are in LIGHT and DARK below.
class C:
    GROUND = _c("surface")                    # page background
    SURFACE = _c("surface_container_lowest")  # cards, inputs
    SUNKEN = _c("surface_container")          # quiet panels, tracks
    LINE = _c("outline_variant")              # hairline borders
    LINE_STRONG = _c("outline")               # input borders
    INK = _c("on_surface")
    MUTED = _c("on_surface_variant")
    TEAL = _c("primary")
    ON_TEAL = _c("on_primary")
    TEAL_DARK = _c("primary_fixed_dim")       # pressed and hover
    TEAL_SOFT = _c("primary_container")
    ORANGE = _c("tertiary_fixed")             # text-safe orange, flow accent only
    ORANGE_MARK = _c("tertiary_fixed_dim")
    DANGER = _c("error")
    DANGER_BG = _c("error_container")
    WARN = _c("tertiary")
    WARN_BG = _c("tertiary_container")
    INFO = _c("secondary")
    INFO_BG = _c("secondary_container")


class F:
    BODY = "Inter"
    BODY_MEDIUM = "Inter Medium"
    BODY_SEMI = "Inter Semi"
    HEAD = "Grotesk"            # Space Grotesk 600
    HEAD_BOLD = "Grotesk Bold"  # Space Grotesk 700
    TITLE = 32
    SECTION = 22
    CARD_TITLE = 18
    TEXT = 15
    SMALL = 13


class R:
    CARD = 12
    CONTROL = 10


class S:
    XS, SM, MD, LG, XL, XXL, XXXL = 4, 8, 12, 16, 24, 32, 48


MIN_TARGET = 44
SIDEBAR_W = 220
WIDE_FROM = 900

FONTS = {
    F.BODY: "fonts/Inter-400.ttf",
    F.BODY_MEDIUM: "fonts/Inter-500.ttf",
    F.BODY_SEMI: "fonts/Inter-600.ttf",
    F.HEAD: "fonts/SpaceGrotesk-600.ttf",
    F.HEAD_BOLD: "fonts/SpaceGrotesk-700.ttf",
}

LIGHT: dict[str, str] = {
    "surface": "#F7F6F2", "surface_container_lowest": "#FFFFFF", "surface_container": "#EFEDE7",
    "outline_variant": "#DEDCD5", "outline": "#B4B1A7",
    "on_surface": "#17191E", "on_surface_variant": "#565B66",
    "primary": "#0B6B5F", "on_primary": "#FFFFFF", "primary_fixed_dim": "#084E46",
    "primary_container": "#E3F1EE", "on_primary_container": "#17191E",
    "tertiary_fixed": "#C2571A", "tertiary_fixed_dim": "#E8833A",
    "error": "#A3261D", "error_container": "#FBE9E7", "on_error": "#FFFFFF",
    "tertiary": "#7A4B00", "tertiary_container": "#FBF0DA",
    "secondary": "#33506B", "secondary_container": "#E8EFF5",
}

DARK: dict[str, str] = {
    "surface": "#14161A", "surface_container_lowest": "#1C1F25", "surface_container": "#23272E",
    "outline_variant": "#31363F", "outline": "#4C5360",
    "on_surface": "#F2F1EC", "on_surface_variant": "#A9AEB8",
    "primary": "#4DB6A6", "on_primary": "#0D1F1C", "primary_fixed_dim": "#7FD0C3",
    "primary_container": "#17332F", "on_primary_container": "#F2F1EC",
    "tertiary_fixed": "#F29A62", "tertiary_fixed_dim": "#E8833A",
    "error": "#FF9C92", "error_container": "#3A1F1D", "on_error": "#14161A",
    "tertiary": "#EDBF6B", "tertiary_container": "#33280F",
    "secondary": "#9DBEDC", "secondary_container": "#1B2A38",
}


def _scheme(colors: dict[str, str]) -> ft.ColorScheme:
    return ft.ColorScheme(**cast(Any, colors))


def build_themes() -> tuple[ft.Theme, ft.Theme]:
    """The light and dark Flet themes."""
    common: dict[str, Any] = {
        "font_family": F.BODY,
        "use_material3": True,
        "visual_density": ft.VisualDensity.COMFORTABLE,
        "page_transitions": ft.PageTransitionsTheme(
            android=ft.PageTransitionTheme.NONE, ios=ft.PageTransitionTheme.NONE,
            linux=ft.PageTransitionTheme.NONE, macos=ft.PageTransitionTheme.NONE,
            windows=ft.PageTransitionTheme.NONE,
        ),
    }
    light = ft.Theme(color_scheme=_scheme(LIGHT), scaffold_bgcolor=LIGHT["surface"], **common)
    dark = ft.Theme(color_scheme=_scheme(DARK), scaffold_bgcolor=DARK["surface"], **common)
    return light, dark


def mode(name: str) -> ft.ThemeMode:
    """'light', 'dark' or anything else (system)."""
    return {"light": ft.ThemeMode.LIGHT, "dark": ft.ThemeMode.DARK}.get(
        name, ft.ThemeMode.SYSTEM
    )
