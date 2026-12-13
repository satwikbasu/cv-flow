"""Safety flags: table-driven, with the honest wordings that must stay quiet."""

from dataclasses import replace
from datetime import date
from types import SimpleNamespace

import pytest

from cvflow.discovery import JobPosting
from cvflow.discovery.safety import check

TODAY = date(2026, 12, 13)


def _post(description: str, *, title: str = "Data Analyst", company: str = "Acme Pay",
          posted: str = "2026-12-10", min_amount: float | None = 900000.0) -> JobPosting:
    return JobPosting("x:1", title, company, "Pune", description, "https://x/1", "x", posted,
                      min_amount=min_amount)


def _kinds(post: JobPosting, **kw) -> set[str]:
    return {f.kind for f in check(post, None, today=TODAY, seen_before=kw.get("seen_before"))}


@pytest.mark.parametrize("text,kind", [
    ("Pay a refundable security deposit of Rs 5000 to confirm your seat.", "scam_fee"),
    ("A registration fee of 1500 is needed before the interview.", "scam_fee"),
    ("Candidates must pay Rs. 2,000 as training charges. Laptop deposit applies.", "scam_fee"),
    ("Interviews will be conducted only on WhatsApp.", "scam_chat"),
    ("Send your resume on Telegram to join.", "scam_chat"),
    ("Contact HR on WhatsApp: +91 98765 43210", "scam_chat"),
    ("Like and subscribe to our channel videos, earn Rs 3000 per day.", "scam_task"),
    ("Part time online tasks, daily payout, no experience needed.", "scam_task"),
    ("Send your CV to jobs.hr1234@gmail.com", "scam_email"),
    ("You must sign a 2 year service bond with a penalty of Rs 2 lakh.", "bond"),
    ("Training agreement for 18 months applies.", "bond"),
])
def test_positive(text: str, kind: str) -> None:
    assert kind in _kinds(_post(text))


@pytest.mark.parametrize("text,kind", [
    ("We never ask for any registration fee or security deposit.", "scam_fee"),
    ("There is no registration fee. Beware of fraud asking for training charges.", "scam_fee"),
    ("Registration with the professional body is required.", "scam_fee"),
    ("Pay Rs 5000 per month to vendors; we do not charge candidates.", "scam_fee"),
    ("Build WhatsApp Business API integrations and Telegram bots.", "scam_chat"),
    ("Experience with WhatsApp marketing campaigns is a plus.", "scam_chat"),
    ("Apply on our careers page. We never interview on WhatsApp or Telegram.", "scam_chat"),
    ("Trade government bond futures and manage the bond desk risk.", "bond"),
    ("Negotiate service agreements with enterprise clients.", "bond"),
    ("Write to careers@acme.com for questions.", "scam_email"),
    ("Follow our engineering blog and subscribe to the newsletter.", "scam_task"),
])
def test_negative(text: str, kind: str) -> None:
    assert kind not in _kinds(_post(text))


@pytest.mark.parametrize("text", [
    "Run campaigns on platforms like Instagram and YouTube, and follow trends on Instagram.",
    "Grow our channel: plan videos that make people subscribe on YouTube.",
    "Reconcile daily payments and loan processing fees for our lending partners.",
    "Handle tenant security deposits and rent collection for 40 flats.",
    "Contact HR on WhatsApp: +91 98765 43210",
    "Send your CV to jobs.hr1234@gmail.com",
    "Sign the employment agreement. 2 years of experience needed.",
])
def test_real_jobs_are_never_dropped(text: str) -> None:
    levels = {f.level for f in check(_post(text), None, today=TODAY, seen_before=None)}
    assert "danger" not in levels


@pytest.mark.parametrize("text", [
    "Pay a refundable security deposit of Rs 5000 to confirm your seat.",
    "Interviews on WhatsApp. Training charges will be told on call.",
    "Get paid for liking and subscribing to channels.",
])
def test_clear_scams_are_dropped(text: str) -> None:
    assert "danger" in {f.level for f in check(_post(text), None, today=TODAY, seen_before=None)}


def test_company_sites_skip_the_scam_checks() -> None:
    post = replace(_post("A refundable security deposit is required."), site="greenhouse")
    assert _kinds(post) == set()


def test_clean_post_has_no_flags() -> None:
    assert check(_post("Build dashboards in SQL. Apply on our site."), None, today=TODAY,
                 seen_before=None) == []


def test_stale_and_repost() -> None:
    old = _post("Build dashboards.", posted="2026-10-01")
    assert "stale" in _kinds(old)
    assert "stale" not in _kinds(_post("Build dashboards.", posted="2026-12-01"))
    assert "reposted" in _kinds(_post("x"), seen_before=date(2026, 11, 20))
    assert "reposted" not in _kinds(_post("x"), seen_before=date(2026, 12, 5))


def test_missing_salary_is_info_only() -> None:
    flags = check(_post("Build dashboards.", min_amount=None), None, today=TODAY,
                  seen_before=None)
    assert [(f.kind, f.level) for f in flags] == [("no_salary", "info")]


@pytest.mark.parametrize("company,level", [
    ("Infosys Limited", "info"), ("Tata Consultancy Services", "info"),
    ("Bright Staffing Solutions", "warn"), ("Raj Consultancy", "warn"),
])
def test_consultancy(company: str, level: str) -> None:
    flags = check(_post("Build dashboards.", company=company), None, today=TODAY,
                  seen_before=None)
    assert [f.level for f in flags if f.kind == "consultancy"] == [level]


def test_an_agency_outside_tech_is_not_called_an_it_company() -> None:
    crux = SimpleNamespace(company_type="service", role_family="marketing", stated_salary=None)
    flags = check(_post("Run ad campaigns."), crux, today=TODAY, seen_before=None)  # type: ignore[arg-type]
    assert "consultancy" not in {f.kind for f in flags}
