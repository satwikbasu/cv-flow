"""Turn the résumé's LaTeX into plain blocks, so a screen can draw the page and what changed.

It reads only the macros of the bundled template. An unknown command is dropped and its text is
kept, so nothing the person wrote disappears from view.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

__all__ = ["page", "page_from_file", "plain"]

_SYMBOLS = {
    "textbar": "|", "textbullet": "•", "cdot": "·", "bullet": "•", "ldots": "...", "dots": "...",
    "textasciitilde": "~", "textasciicircum": "^", "textbackslash": "/", "LaTeX": "LaTeX",
    "textendash": "–", "textemdash": "—", "rupee": "₹", "quad": " ", "qquad": " ", "hfill": "  ",
    "par": "\n", "newline": "\n", "textrightarrow": "→", "rightarrow": "→", "times": "×",
}
_DROP = {"vspace", "hspace", "vskip", "color", "pagecolor", "setlength", "label", "ref",
         "fontsize", "input", "begin", "end", "faIcon"}
_ENV_ARGS = {"tabular": 1, "array": 1, "tabular*": 2, "tabularx": 2, "minipage": 1,
             "multicols": 1}
_ESCAPED = {"\\": "\n", ",": " ", " ": " ", ";": " ", "!": "", "-": "", "/": "", ":": " "}
_ARGS = {"section": 1, "resumeSubheading": 4, "resumeSubSubheading": 2,
         "resumeProjectHeading": 2, "resumeItem": 1, "resumeSubItem": 1}
_STRUCT = re.compile(r"\\(" + "|".join(sorted(_ARGS, key=len, reverse=True)) + r")(?![A-Za-z])")
_INPUT = re.compile(r"\\input\{([^}]+)\}")


def _group(s: str, i: int) -> tuple[str, int]:
    """The ``{...}`` at or after ``i``, and where it ends."""
    n = len(s)
    while i < n and s[i].isspace():
        i += 1
    if i >= n or s[i] != "{":
        return "", i
    depth, j = 0, i
    while j < n:
        if s[j] == "\\":
            j += 2
            continue
        depth += (s[j] == "{") - (s[j] == "}")
        j += 1
        if depth == 0:
            return s[i + 1 : j - 1], j
    return s[i + 1 :], n


def _option(s: str, i: int) -> int:
    if i < len(s) and s[i] == "[":
        end = s.find("]", i)
        return end + 1 if end >= 0 else len(s)
    return i


def _text(s: str) -> str:
    out: list[str] = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            i += 1
            if i >= n:
                break
            if not s[i].isalpha():
                out.append(_ESCAPED.get(s[i], s[i]))
                i += 1
                continue
            j = i
            while j < n and s[j].isalpha():
                j += 1
            name, i = s[i:j], j
            if name in _DROP:
                arg, i = _group(s, i)
                if name == "begin":
                    i = _option(s, i)
                    for _ in range(_ENV_ARGS.get(arg, 0)):  # column widths, not words
                        _, i = _group(s, i)
                        i = _option(s, i)
            elif name == "href":
                url, i = _group(s, i)
                label, i = _group(s, i)
                out.append(_text(label) or url)
            elif name in _SYMBOLS:
                out.append(_SYMBOLS[name])
            else:
                i = _option(s, i)
                if i < n and s[i].isspace():
                    out.append(" ")
        elif c in "{}$^":
            i += 1
        elif c == "~":
            out.append(" ")
            i += 1
        elif s.startswith("---", i):
            out.append("—")
            i += 3
        elif s.startswith("--", i):
            out.append("–")
            i += 2
        elif s.startswith("``", i) or s.startswith("''", i):
            out.append('"')
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _lines(tex: str) -> list[str]:
    # A single line end in LaTeX is only a space; a blank line or \\ starts a new line.
    joined = re.sub(r"[ \t]*\n[ \t]*(?!\s*\n)", " ", re.sub(r"\n\s*\n", r"\\\\ ", tex))
    tidy = (re.sub(r"\s+", " ", x).strip(" |&") for x in _text(joined).split("\n"))
    return [x for x in tidy if x]


def plain(tex: str) -> str:
    """The words of a piece of LaTeX, on one line."""
    return " ".join(_lines(tex))


def _no_comments(tex: str) -> str:
    return re.sub(r"(?<!\\)%[^\n]*\n?", "", tex)


def _expand(tex: str, root: Path, depth: int = 0) -> str:
    def repl(m: re.Match[str]) -> str:
        path = (root / m[1]).resolve()
        if depth > 4 or root.resolve() not in path.parents or not path.is_file():
            return ""
        return _expand(_no_comments(path.read_text(encoding="utf-8")), root, depth + 1)

    return _INPUT.sub(repl, _no_comments(tex))


def page(tex: str, root: Path, was: dict[str, str] | None = None) -> dict[str, Any]:
    """``{"head": [lines], "sections": [{"title", "rows"}]}``.

    A row is ``{"kind": "entry", "title", "right", "sub", "subright"}``, ``{"kind": "bullet",
    "text", "was"?}`` or ``{"kind": "text", "text"}``. ``was`` maps reworded LaTeX to the original.
    """
    body = _expand(tex, root)
    start = body.find("\\begin{document}")
    if start >= 0:
        body = body[start + len("\\begin{document}") :]
    body = body.split("\\end{document}")[0]
    sections: list[dict[str, Any]] = []
    head: list[str] = []
    before = {k.strip(): v for k, v in (was or {}).items()}

    def loose(chunk: str) -> None:
        lines = _lines(re.sub(r"\\item(?![A-Za-z])", r"\\\\ ", chunk))
        if sections:
            sections[-1]["rows"] += [{"kind": "text", "text": x} for x in lines]
        else:
            head.extend(lines)

    i = 0
    while m := _STRUCT.search(body, i):
        loose(body[i : m.start()])
        i, args = m.end(), []
        for _ in range(_ARGS[m[1]]):
            arg, i = _group(body, i)
            args.append(arg)
        if m[1] == "section":
            sections.append({"title": plain(args[0]), "rows": []})
            continue
        if not sections:
            sections.append({"title": "", "rows": []})
        rows = sections[-1]["rows"]
        if m[1] in ("resumeItem", "resumeSubItem"):
            row = {"kind": "bullet", "text": plain(args[0])}
            if old := before.get(args[0].strip()):
                row["was"] = plain(old)
            rows.append(row)
        else:
            title, right, *rest = [plain(a) for a in args] + ["", ""]
            rows.append({"kind": "entry", "title": title, "right": right,
                         "sub": rest[0], "subright": rest[1]})
    loose(body[i:])
    return {"head": head, "sections": [s for s in sections if s["title"] or s["rows"]]}


def page_from_file(path: Path, root: Path, was: dict[str, str] | None = None) -> dict[str, Any]:
    return page(path.read_text(encoding="utf-8"), root, was)
