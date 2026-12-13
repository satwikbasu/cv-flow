"""Deterministic safety flags for one job posting, tuned for Indian job scams.

Plain pattern checks on the posting text plus the facts the distiller extracted. A ``danger``
flag means "almost certainly a scam" and the job is dropped; ``warn`` and ``info`` flags are
shown next to the job. Each pattern is written to skip the honest forms of the same words, such
as "we never ask for fees" or "WhatsApp Business API experience".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Literal

from cvflow.dates import parse_posting_date

if TYPE_CHECKING:
    from cvflow.discovery import JobPosting
    from cvflow.discovery.distill import Crux

__all__ = ["Flag", "check"]

STALE_DAYS = 30
REPOST_DAYS = 14


@dataclass(frozen=True)
class Flag:
    kind: str  # scam_fee scam_chat scam_email scam_task stale reposted bond no_salary consultancy
    level: Literal["danger", "warn", "info"]
    text: str  # one plain sentence for the user


_I = re.I
_FEE = re.compile(
    r"\b(?:registration|training|security|joining|processing|refundable|application|"
    r"verification|id[- ]?card|uniform|kit|laptop|onboarding|interview|documentation)\s+"
    r"(?:fee|fees|charges?|deposit|amount|money)\b"
    r"|\b(?:pay|deposit|transfer|send)\s+(?:a\s+)?(?:small\s+)?(?:rs\.?|inr|₹)\s*\d[\d,]*"
    r"(?:\s+(?:as|for|towards)\b|\s+to\s+(?:confirm|secure|book|join|get|reserve|process))"
    r"|\b(?:rs\.?|inr|₹)\s*\d[\d,]*\s*(?:as|for|towards)\s+(?:the\s+)?"
    r"(?:registration|security|training|laptop|kit|joining)",
    _I,
)
# A negation shortly before a fee phrase means the post is promising there is none.
_NEGATION = re.compile(
    r"\b(?:no|never|not|without|free of|zero|don'?t|doesn'?t|do not|does not|won'?t|"
    r"will not|nor|refuse|beware|scam|fraud|fake)\b",
    _I,
)
_CHAT = re.compile(
    r"\b(?:interviews?|hiring|selection|recruitment|process)\s+(?:will\s+be\s+|is\s+|are\s+)?"
    r"(?:conducted\s+|held\s+|done\s+|taken\s+)?(?:only\s+)?(?:on|via|through|over)\s+"
    r"(?:whatsapp|telegram)\b"
    r"|\b(?:contact|apply|reach|message|text|call|ping)\s+(?:us\s+|me\s+|hr\s+)?(?:only\s+)?"
    r"(?:on|via|through|at)\s+(?:whatsapp|telegram)\b"
    r"|\b(?:send|share|forward|whatsapp|telegram)\s+(?:your\s+|ur\s+)?(?:resume|cv)\s+"
    r"(?:on|to|via|at)\s+(?:whatsapp|telegram)\b"
    r"|\b(?:whatsapp|telegram)\s+(?:your\s+|ur\s+)?(?:resume|cv)\b"
    r"|\b(?:whatsapp|telegram)\s*(?:no\.?|number|id)?\s*[:\-]\s*\+?\d[\d\s-]{7,}"
    r"|\bwa\.me/|\bt\.me/",
    _I,
)
_EMAIL = re.compile(
    r"[\w.+-]+@((?:gmail|yahoo|ymail|hotmail|outlook|live|rediffmail|aol)\.[a-z.]+)", _I
)
_TASK = re.compile(
    r"\blike\s*(?:and|&|\+|,)?\s*subscribe\b"
    r"|\b(?:like|follow|subscribe)\b[^.\n]{0,30}\b(?:youtube|instagram)\b"
    r"|\bearn\s+(?:up\s+to\s+)?(?:rs\.?|inr|₹)?\s*\d[\d,]*\s*(?:/|per|a)?\s*(?:day|daily)\b"
    r"|\bearn\s+daily\b|\bdaily\s+(?:payout|payment|income)\b"
    r"|\bpart[- ]?time\s+(?:online\s+)?tasks?\b|\btask[- ]based\s+(?:job|work|income)\b",
    _I,
)
_BOND = re.compile(
    r"\b(?:service|training|employment|job)\s+(?:bond|agreement)\b"
    r"|\bbond\s+(?:period|of)\b"
    r"|\b(?:sign|execute|bound\s+by)\s+an?\s+(?:\d+[- ]?(?:year|month|yr)s?\s+)?"
    r"(?:bond|agreement)\b",
    _I,
)
_BOND_TERMS = re.compile(
    r"\b\d+(?:\.\d+)?[- ]?(?:years?|yrs?|months?)\b|(?:rs\.?|inr|₹)\s*\d"
    r"|\b\d+\s*(?:lakhs?|lacs?)\b",
    _I,
)
_STAFFING_WORDS = re.compile(
    r"\b(?:consultancy|consultants|staffing|manpower|placements?|recruitment|recruiters?|"
    r"human resources|hr services|teamlease|randstad|adecco|quess|kelly|manpowergroup)\b",
    _I,
)
_IT_SERVICES = re.compile(
    r"\b(?:tcs|tata consultancy services|infosys|wipro|hcl|hcltech|tech mahindra|cognizant|"
    r"capgemini|accenture|ltimindtree|mindtree|mphasis|hexaware|genpact|coforge|zensar|"
    r"birlasoft|cyient|niit technologies|sonata software|nagarro|ibm consulting|dxc)\b",
    _I,
)


def _unnegated(pattern: re.Pattern[str], text: str) -> bool:
    for m in pattern.finditer(text):
        before = text[max(0, m.start() - 80): m.start()]
        # Only the clause the phrase sits in counts: a negation in an earlier sentence is not one.
        clause = re.split(r"[.!?\n]", before)[-1]
        if not _NEGATION.search(clause):
            return True
    return False


def _bond_flag(text: str) -> bool:
    for m in _BOND.finditer(text):
        near = text[max(0, m.start() - 100): m.end() + 100]
        if _BOND_TERMS.search(near):
            return True
    return False


def check(
    posting: JobPosting, crux: Crux | None, *, today: date, seen_before: date | None
) -> list[Flag]:
    text = f"{posting.title}\n{posting.description}"
    flags: list[Flag] = []

    if _unnegated(_FEE, text):
        flags.append(Flag("scam_fee", "danger",
                          "It asks you to pay a fee or deposit. Real employers do not."))
    if _unnegated(_CHAT, text):
        flags.append(Flag("scam_chat", "danger",
                          "It sends you to WhatsApp or Telegram for the interview or contact."))
    if _TASK.search(text):
        flags.append(Flag("scam_task", "danger",
                          "It reads like a task or 'earn daily' offer, not a real job."))
    free = _EMAIL.search(text)
    if free:
        flags.append(Flag("scam_email", "warn",
                          f"The contact uses a free mail address (@{free.group(1).lower()})."))

    posted = parse_posting_date(posting.date_posted, today)
    if posted and (today - posted).days > STALE_DAYS:
        flags.append(Flag("stale", "warn",
                          f"Posted {(today - posted).days} days ago, so it may be filled."))
    if seen_before and (today - seen_before).days >= REPOST_DAYS:
        flags.append(Flag("reposted", "warn",
                          f"The same job was first seen on {seen_before.isoformat()}."))

    if _bond_flag(text):
        flags.append(Flag("bond", "warn",
                          "It asks for a service or training bond. Check the length and the "
                          "amount before you accept."))

    stated = crux.stated_salary if crux else None
    has_pay = posting.min_amount is not None or posting.max_amount is not None or (
        stated is not None and (stated.min_amount is not None or stated.max_amount is not None)
    )
    if not has_pay:
        flags.append(Flag("no_salary", "info", "No salary is stated."))

    company = posting.company or ""
    known_service = _IT_SERVICES.search(company)
    if (crux and crux.company_type == "staffing") or (
        not known_service and _STAFFING_WORDS.search(company)
    ):
        flags.append(Flag("consultancy", "warn",
                          "This looks like a staffing or consultancy firm, not the employer."))
    elif (crux and crux.company_type == "service") or known_service:
        flags.append(Flag("consultancy", "info",
                          "An IT services company: you may be placed on a client's project."))
    return flags
