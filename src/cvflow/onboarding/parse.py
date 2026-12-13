"""Extract plain text from an uploaded résumé (PDF, DOCX, TXT/MD)."""

from __future__ import annotations

import logging
import zipfile
from dataclasses import dataclass
from pathlib import Path

import docx
from docx.document import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

log = logging.getLogger("cvflow.onboarding")

MAX_BYTES = 5 * 1024 * 1024
_MAX_UNPACKED = 100 * 1024 * 1024
_MIN_PDF_CHARS = 50


class ResumeParseError(Exception):
    """Raised when a résumé cannot be read into text."""


@dataclass(frozen=True)
class ParsedResume:
    text: str
    kind: str
    warnings: list[str]


def _pdf_text(path: Path) -> str:
    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise ResumeParseError("the PDF is locked with a password. Save a copy without one")
    text = "\n".join(p.extract_text(extraction_mode="layout") for p in reader.pages)
    if len(text.strip()) < _MIN_PDF_CHARS:
        text = "\n".join(p.extract_text() for p in reader.pages)
    if not text.strip():
        raise ResumeParseError("no extractable text, is this a scanned PDF?")
    return text


def _docx_text(path: Path) -> str:
    document: DocxDocument = docx.Document(str(path))
    lines: list[str] = []
    for child in document.element.body.iterchildren():
        if child.tag.endswith("}p"):
            lines.append(Paragraph(child, document).text)
        elif child.tag.endswith("}tbl"):
            table = Table(child, document)
            for row in table.rows:
                lines.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(lines)


def _plain_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")  # what older Windows programs save


def _check_docx(path: Path) -> None:
    """A small file can unpack to gigabytes; look at the sizes it declares first."""
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > _MAX_UNPACKED:
            raise ResumeParseError(f"{path.name} is too large once unpacked")


def parse_resume(path: str | Path) -> ParsedResume:
    """Read one résumé. Anything wrong with the file is a ``ResumeParseError``."""
    p = Path(path)
    try:
        return _parse(p)
    except ResumeParseError:
        raise
    except FileNotFoundError as exc:
        raise ResumeParseError(f"{p.name} was not found") from exc
    except Exception as exc:  # the PDF and Word libraries raise many kinds for a bad file
        log.warning("could not read %s: %r", p.name, exc)
        raise ResumeParseError(
            f"{p.name} is damaged or not a real {p.suffix.lstrip('.').upper()} file"
        ) from exc


def _parse(p: Path) -> ParsedResume:
    ext = p.suffix.lower()
    if ext not in (".pdf", ".docx", ".txt", ".md"):
        raise ResumeParseError(f"unsupported résumé file type: {ext or p.name!r}")
    if p.stat().st_size > MAX_BYTES:
        raise ResumeParseError(f"{p.name} exceeds the {MAX_BYTES // (1024 * 1024)} MB limit")
    if ext == ".pdf":
        return ParsedResume(_pdf_text(p), "pdf", [])
    if ext == ".docx":
        _check_docx(p)
        text = _docx_text(p)
        if not text.strip():
            raise ResumeParseError(f"{p.name} has no text in it")
        return ParsedResume(text, "docx", [])
    text = _plain_text(p)
    if not text.strip():
        raise ResumeParseError(f"{p.name} is empty")
    return ParsedResume(text, "text", [])


def parse_resumes(paths: list[str | Path]) -> ParsedResume:
    parts: list[str] = []
    warnings: list[str] = []
    for path in paths:
        parsed = parse_resume(path)
        parts.append(f"\n\n=== FILE: {Path(path).name} ===\n\n{parsed.text}")
        warnings.extend(parsed.warnings)
    return ParsedResume("".join(parts), "mixed", warnings)
