"""Plain-words helpers: progress lines, concerns, pay, reasons, checks of what was typed."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

__all__ = [
    "TRAYS", "Answers", "clean", "concern_text", "engine_places", "flags_of", "onboard_stage",
    "review_items", "shown_places", "taken_out", "tray_of", "validate_answers", "why_text",
]

# Emoji and the joiners that go with them; the engine's progress lines are full of them.
_EMOJI = re.compile(
    "[←-⇿⌀-⏿①-➿⤀-⥿⬀-⯿〰〽㊗㊙"
    "\U0001f000-\U0001faff️‍]"
)


def clean(line: str) -> str:
    """The line without emoji, with spaces tidied."""
    return " ".join(_EMOJI.sub(" ", line).split())


_ONBOARD = [("reading", 0), ("generating", 1), ("applying", 1), ("compiling", 2)]


def onboard_stage(line: str) -> int | None:
    """Which of the three setup stages a progress line belongs to (0, 1, 2), or None."""
    low = clean(line).lower()
    return next((i for key, i in _ONBOARD if low.startswith(key)), None)


_CONCERNS = {
    "STACK_MISMATCH": "It asks for tools that are not on your résumé.",
    "SERVICE_COMPANY": "The company looks like a service or staffing firm.",
    "SENIORITY_BORDERLINE": "The seniority is close to your limit.",
    "ROLE_ADJACENT": "The role is near what you look for, but not exactly it.",
    "PAY_UNKNOWN": "The pay is not stated.",
    "YOE_UNKNOWN": "It does not say how many years of experience it needs.",
    "RANKING_DEGRADED": "The AI service could not score this job, so its place is a guess.",
}


def concern_text(code: str) -> str:
    """A sentence for a concern code. Unknown codes become readable words."""
    return _CONCERNS.get(code, code.replace("_", " ").capitalize() + ".")


@dataclass(frozen=True)
class FlagView:
    kind: str
    level: str
    text: str


def flags_of(app: Any) -> list[FlagView]:
    """The job's flags, danger first. Reads defensively: older databases have none."""
    raw = getattr(app, "flags", None)
    try:
        items = json.loads(raw) if isinstance(raw, str) else (raw or [])
        flags = [
            FlagView(str(f["kind"]), str(f["level"]), str(f["text"]))
            for f in items if isinstance(f, dict)
        ]
    except (ValueError, KeyError, TypeError):
        return []
    order = {"danger": 0, "warn": 1, "info": 2}
    return sorted(flags, key=lambda f: order.get(f.level, 3))


_SOURCES = {
    "remotive": "Remotive", "remoteok": "Remote OK", "himalayas": "Himalayas",
    "linkedin": "LinkedIn", "indeed": "Indeed", "naukri": "Naukri",
}


def source_text(job_id: str) -> str:
    """'via Himalayas' for a job board, 'company site' for a hiring system."""
    from cvflow.discovery.feeds import COMPANY_SYSTEMS

    site = job_id.partition(":")[0]
    if site in COMPANY_SYSTEMS:
        return "company site"
    return f"via {_SOURCES[site]}" if site in _SOURCES else ""


_REASONS = {
    "likely scam": "Likely scams",
    "red flag": "Looks like a scam or an unfair offer",
    "too senior": "Too senior for you",
    "over-experience": "Asks for more experience than you have",
    "abroad": "Outside the places you chose",
    "wrong stack": "Needs skills you do not have",
    "low pay": "Pay below your minimum",
    "low fit": "A weak match for your résumé",
    "night shift": "Night shift",
    "maintenance": "Support or maintenance work",
    "other filter": "Did not match your filters",
    "already seen": "Already shown before",
    "capped": "Not read this time (daily limit)",
    "distill failed": "Could not be read",
}


_DETAILS: list[tuple[str, str]] = [
    (r"([\d.]+) LPA < (\d+)", r"\1 lakh, under your minimum of \2"),
    (r"(\d+)y > ceiling \d+", r"asks for \1 years"),
    (r"min_years_required greater_than (\d+)", r"asks for more than \1 years"),
    (r"fit (\d+) < \d+", r"fit \1 out of 100"),
    (r"missing (.+)", r"asks for \1"),
    (r"seniority_signal .*", "a senior role"),
    (r"country .*", "not in India or open to it"),
    (r"excluded title keyword", "the title is above your level"),
    (r"red_flags .*", "unpaid, commission only or a scam"),
    (r"\w+: .*", "the AI service could not read it"),
]


def detail_text(bucket: str, detail: str) -> str:
    """Why one job was left out, without the engine's shorthand."""
    if "scam" in bucket:
        return detail
    for pattern, plain in _DETAILS:
        if re.fullmatch(pattern, detail, re.S):
            return re.sub(pattern, plain, detail, flags=re.S)
    return detail


# The trays under the sieve, and the engine's reasons that fall into each.
TRAYS = {
    "scam": ("likely scam", "red flag"),
    "pay": ("low pay",),
    "skills": ("wrong stack",),
    "level": ("too senior", "over-experience"),
    "other": ("abroad", "low fit", "night shift", "maintenance", "other filter", "already seen"),
}



def tray_of(bucket: str, detail: str = "") -> str | None:
    """The tray for an engine reason. None for posts that were not judged at all."""
    if detail == "excluded title keyword":
        return "level"
    if bucket in ("capped", "distill failed"):
        return None
    return next((tray for tray, buckets in TRAYS.items() if bucket in buckets), "other")


def why_text(bucket: str, detail: str) -> str:
    """One short sentence on why a post was taken out."""
    if bucket in ("already seen", "night shift", "maintenance"):
        return _REASONS[bucket] + "."
    text = detail_text(bucket, detail).strip()
    return text[:1].upper() + text[1:].rstrip(".") + "." if text else _REASONS.get(bucket, "")


def taken_out(dropped: Iterable[Any]) -> tuple[dict[str, list[dict[str, str]]], int]:
    """The posts in each tray, and how many were not read this time."""
    trays: dict[str, list[dict[str, str]]] = {t: [] for t in TRAYS}
    unread = 0
    for rec in dropped:
        bucket, label_, detail = str(rec[0]), str(rec[1]), str(rec[2])
        tray = tray_of(bucket, detail)
        if label_ == "(summary)":
            unread += int(m[0]) if (m := re.match(r"\d+", detail)) else 0
        elif tray is None:
            unread += 1
        else:
            title, _, company = label_.rpartition(" @ ")
            trays[tray].append({"title": title or company, "company": company if title else "",
                                "why": why_text(bucket, detail)})
    return trays, unread


# Some places on the map are several towns to the job sites.
_AREAS = {"Delhi NCR": ["Delhi", "Gurugram", "Noida"]}


def engine_places(shown: list[str]) -> list[str]:
    """The places as the job sites know them."""
    return list(dict.fromkeys(x for p in shown for x in _AREAS.get(p, [p])))


def shown_places(places: list[str]) -> list[str]:
    """The reverse of ``engine_places``, for the settings screen."""
    out = list(places)
    for area, towns in _AREAS.items():
        if all(t in out for t in towns):
            at = out.index(towns[0])
            out = [p for p in out if p not in towns]
            out.insert(at, area)
    return out


_REVIEW_SKIP = (
    "Onboarding complete", "Profile written to", "Form fields needing",
    "Essay answers still", "Next steps", "Review notes",
    "Resume compiled successfully", "Projects wired",
)


def review_items(report: Iterable[str]) -> list[str]:
    """The notes worth reading from the onboarding report, one sentence each."""
    items: list[str] = []
    for chunk in report:
        for raw in chunk.splitlines():
            line = clean(raw).removeprefix("- ").strip()
            # Names of application-form fields ("date_of_birth") and single words are not advice;
            # the app does not fill forms.
            if re.search(r"\b[a-z]+_[a-z0-9_]+\b", line) or " " not in line:
                continue
            if line and not line.startswith(_REVIEW_SKIP):
                items.append(line)
    return items


@dataclass(frozen=True)
class Answers:
    terms: list[str]
    locations: list[str]
    years: int
    min_lpa: int
    target_lpa: int


def _number(value: str) -> float | None:
    try:
        return float(value.replace(",", "."))
    except ValueError:
        return None


def validate_answers(
    *, file_name: str | None, terms: list[str], locations: list[str], years: str,
    min_pay: str, target_pay: str,
) -> tuple[Answers | None, dict[str, str]]:
    """Check the setup answers. Returns the clean answers, or a plain message per field."""
    errors: dict[str, str] = {}
    if not file_name:
        errors["file"] = "Choose your résumé file first."
    if not terms:
        errors["terms"] = "Add at least one kind of job, for example Data analyst."
    if not locations:
        errors["locations"] = "Add at least one place, or Remote."
    y = _number(years) if years else None
    if y is None or y < 0 or y > 60:
        errors["years"] = "Enter a number from 0 to 60. Use 0 if you are just starting."
    lo = _number(min_pay) if min_pay else 0.0
    if lo is None or lo < 0:
        errors["min_pay"] = "Enter a number such as 6, or leave it empty."
    hi = _number(target_pay) if target_pay else 0.0
    if hi is None or hi < 0:
        errors["target_pay"] = "Enter a number such as 12, or leave it empty."
    elif lo is not None and hi and lo and hi < lo:
        errors["target_pay"] = "This should be at least your minimum."
    if errors:
        return None, errors
    assert y is not None and lo is not None and hi is not None  # noqa: S101
    return Answers(terms, locations, int(y), round(lo), round(hi)), {}


def day_of(iso: str | None) -> date | None:
    """The calendar date of an ISO time stamp, or None."""
    try:
        return datetime.fromisoformat(iso).date() if iso else None
    except ValueError:
        return None


def notice_text(notice: str) -> tuple[str, str | None]:
    """A notice from the engine in app words, and the page where it can be fixed, if any."""
    from cvflow.discovery import LLM_KEY_NOTICE, LLM_LIMIT_NOTICE

    if notice == LLM_KEY_NOTICE:
        return "Your AI service did not accept the key, so no jobs could be read.", "settings"
    if notice == LLM_LIMIT_NOTICE:
        return (
            "The AI service reached its daily limit, so some jobs were left out. "
            "They are tried again on the next search.", None,
        )
    return clean(notice), None


def due(now: datetime, hhmm: str, last_done: date | None) -> bool:
    """True when the daily search should start: its time has passed today and it has not run.

    This also covers a computer that was off at that time: the search catches up once on start.
    """
    try:
        hour, minute = (int(x) for x in hhmm.split(":"))
    except ValueError:
        return False
    return last_done != now.date() and (now.hour, now.minute) >= (hour, minute)


def age_text(date_posted: str, discovered_at: str, now: datetime) -> str:
    """'today', 'yesterday' or '3 days ago' for a posting. Falls back to when it was found."""
    from cvflow.dates import parse_posting_date

    day = parse_posting_date(date_posted, now.date())
    if day is None:
        day = day_of(discovered_at)
    if day is None:
        return ""
    days = (now.date() - day).days
    if days <= 0:
        return "today"
    return "yesterday" if days == 1 else f"{days} days ago"


def pdf_name(company: str, role: str) -> str:
    """A safe file name such as 'Resume - Acme - Data analyst.pdf'."""
    raw = f"Resume - {company} - {role}"
    return re.sub(r'[\\/:*?"<>|\r\n]+', " ", raw).strip()[:90] + ".pdf"
