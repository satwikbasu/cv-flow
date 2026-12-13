"""Logic behind the app that has no screen: login, throttle, sessions, wording, checks."""

from __future__ import annotations

import os
import stat
import sys

import pytest

from cvflow.ui import auth, words


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_first_password_is_hashed_private_and_shown_once(tmp_path):
    a = auth.ServerAuth(tmp_path)
    pw = a.create_first_password()
    assert pw and a.create_first_password() is None
    raw = (tmp_path / "server.json").read_text()
    assert pw not in raw and "scrypt$" in raw
    if sys.platform != "win32":
        assert stat.S_IMODE(os.stat(tmp_path / "server.json").st_mode) == 0o600
    assert a.check(pw) == (True, 0)
    assert a.check("nope")[0] is False


def test_five_wrong_tries_lock_everyone_for_a_minute(tmp_path):
    clock = Clock()
    a = auth.ServerAuth(tmp_path, clock)
    a.set_password("right-one")
    for _ in range(4):
        assert a.check("bad") == (False, 0)
    assert a.check("bad") == (False, 60)
    assert a.check("right-one") == (False, 60)  # even the right one waits
    clock.now += 61
    assert a.check("right-one") == (True, 0)


def test_session_token_lasts_seven_days_and_dies_on_logout(tmp_path):
    clock = Clock()
    a = auth.ServerAuth(tmp_path, clock)
    a.set_password("pw")
    token = a.new_session()
    assert token not in (tmp_path / "server.json").read_text()
    assert a.valid(token) and not a.valid("other") and not a.valid(None)
    clock.now += 6 * 86400
    assert a.valid(token)
    clock.now += 2 * 86400
    assert not a.valid(token)
    fresh = a.new_session()
    a.end_session(fresh)
    assert not a.valid(fresh)


def test_changing_the_password_signs_everyone_out(tmp_path):
    a = auth.ServerAuth(tmp_path)
    a.set_password("one")
    token = a.new_session()
    a.set_password("two")
    assert not a.valid(token) and a.check("two")[0] and not a.check("one")[0]


def test_progress_lines_are_mapped_and_have_no_emoji():
    lines = [
        "📡 Scraped 312 raw postings in 5s",
        "🧹 20 candidates after prefilter + dedup (from 90 unique postings)",
        "🧪 Distilled 18/20 JDs in 30s",
        "📊 Cohorts: 💰3 stated-pay · 📋4 no-pay",
        "✂️ Showing the best 5 of 7 ranked jobs",
    ]
    stages = [words.search_stage(line) for line in lines]
    assert stages[0].startswith("Removing duplicates")
    assert stages[1] == "Reading the job posts"
    assert stages[2] == stages[3] == "Ranking jobs against your résumé"
    assert stages[4] == "Picking the best matches"
    assert all(ord(c) < 0x2190 or c in "·₹é" for s in stages for c in s)
    assert words.scraped_count(lines[0]) == 312 and words.scraped_count(lines[1]) is None
    assert words.clean("⚠️ Daily  run 🗞️ ok") == "Daily run ok"


def test_onboard_stages():
    assert [words.onboard_stage(m) for m in (
        "reading resume...", "generating candidate profile...", "applying...",
        "compiling resume...", "something else")] == [0, 1, 1, 2, None]


def test_concerns_have_plain_words():
    assert "tools" in words.concern_text("STACK_MISMATCH")
    assert words.concern_text("SOME_NEW_CODE") == "Some new code."


def test_wizard_validation_names_each_problem():
    ok, errs = words.validate_answers(
        file_name="cv.pdf", terms=["Data analyst"], locations=["Remote"], years="2",
        min_pay="6", target_pay="")
    assert not errs and ok and (ok.years, ok.min_lpa, ok.target_lpa) == (2, 6, 0)
    ok, errs = words.validate_answers(
        file_name=None, terms=[], locations=[], years="abc", min_pay="x", target_pay="3")
    assert ok is None and set(errs) == {"file", "terms", "locations", "years", "min_pay"}
    _, errs = words.validate_answers(
        file_name="a.txt", terms=["a"], locations=["b"], years="1", min_pay="10", target_pay="5")
    assert set(errs) == {"target_pay"}


def test_flags_read_defensively_and_sort_danger_first():
    class Job:
        flags = '[{"kind":"stale","level":"info","text":"Old."},' \
                '{"kind":"scam_fee","level":"danger","text":"Asks for money."}]'
    assert [f.kind for f in words.flags_of(Job())] == ["scam_fee", "stale"]
    assert words.flags_of(object()) == []

    class Bad:
        flags = "not json"
    assert words.flags_of(Bad()) == []


def test_filtered_list_puts_likely_scams_first():
    groups = words.filter_groups([
        ("low pay", "Analyst @ Acme", "3 LPA < 6"),
        ("red flag", "Easy money @ Quick Co", "asks for a fee"),
        ("low pay", "Clerk @ Beta", "2 LPA < 6"),
        ("capped", "(summary)", "5 more"),
    ])
    assert groups[0][1] is True and groups[0][0].startswith("Looks like a scam")
    assert groups[1][0] == "Pay below your minimum" and len(groups[1][2]) == 2
    assert groups[1][2][0] == "Analyst at Acme: 3 lakh, under your minimum of 6"
    assert len(groups) == 2


def test_share_link_and_pay():
    url = words.whatsapp_url("Analyst", "Acme", "https://x.test/1")
    assert url.startswith("https://wa.me/?text=") and "cv-flow" in url and "%0A" in url
    assert words.pay_text(12) == "₹12 lakh a year" and words.pay_text(None) == "Pay not stated"


@pytest.mark.parametrize("secs,out", [(5, "5 seconds"), (125, "2 min 5 s")])
def test_elapsed(secs, out):
    assert words.elapsed(secs) == out
