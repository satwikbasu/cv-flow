"""Feeds with a fake HTTP getter: matching, location rules, partial failure, still_open."""

from datetime import UTC, datetime, timedelta

import pytest

from cvflow.discovery import normalize_rows
from cvflow.discovery.feeds import FeedError, FeedHTTPError, search_feeds, still_open

NOW = datetime.now(UTC)
RECENT = (NOW - timedelta(days=3)).isoformat()
OLD = (NOW - timedelta(days=90)).isoformat()


def _gh(jobs):
    return {"jobs": [{"id": i, "title": t, "location": {"name": loc}, "first_published": d}
                     for i, t, loc, d in jobs]}


def _fake(routes):
    def get(url):
        for part, value in routes.items():
            if part in url:
                if isinstance(value, Exception):
                    raise value
                return value(url) if callable(value) else value
        raise FeedHTTPError(404, url)
    return get


OPEN_OFF = {"remotive.com": {"jobs": []}, "remoteok.com": [{}], "himalayas.app": {"jobs": []}}


def _run(routes, companies, **kw):
    get = _fake({**OPEN_OFF, **routes})
    return search_feeds(
        search_terms=kw.pop("terms", ["software engineer"]), locations=["India", "Remote"],
        results_wanted=10, hours_old=72, companies=companies, get=get, **kw)


def test_greenhouse_match_location_and_description():
    jobs = [(1, "Software Engineer, Payments", "Bengaluru, India", RECENT),
            (2, "Software Engineer", "Berlin, Germany", RECENT),
            (3, "Software Engineer", "Remote - US", RECENT),
            (4, "Software Engineer", "Remote", RECENT),
            (5, "Software Engineer", "Pune", OLD),
            (6, "Office Manager", "Pune", RECENT)]
    rows = _run({"/boards/acme/jobs/": {"content": "&lt;p&gt;Write &amp;amp; ship&lt;/p&gt;"},
                 "/boards/acme/jobs": _gh(jobs)},
                [{"name": "Acme", "system": "greenhouse", "slug": "acme"}])
    assert sorted(r["id"] for r in rows) == ["1", "4"]
    row = next(r for r in rows if r["id"] == "1")
    assert row["site"] == "greenhouse" and row["company"] == "Acme"
    assert row["description"] == "Write & ship"
    assert row["job_url"] == "https://boards.greenhouse.io/acme/jobs/1"
    assert normalize_rows(rows)[0].job_id == "greenhouse:1"


def test_word_aware_term_match():
    jobs = [(1, "Data Analyst", "India", RECENT), (2, "Analyst, Data Science", "India", RECENT),
            (3, "Database Administrator", "India", RECENT)]
    rows = _run({"/boards/acme/jobs/": {"content": ""}, "/boards/acme/jobs": _gh(jobs)},
                [{"name": "Acme", "system": "greenhouse", "slug": "acme"}], terms=["data analyst"])
    assert sorted(r["id"] for r in rows) == ["1", "2"]  # every word, any order; not "Database"


def test_one_failure_does_not_stop_others_and_is_reported():
    failed = []
    rows = _run({"/boards/ok/jobs/": {"content": "x"},
                 "/boards/ok/jobs": _gh([(1, "Software Engineer", "India", RECENT)])},
                [{"name": "Ok", "system": "greenhouse", "slug": "ok"},
                 {"name": "Bad", "system": "greenhouse", "slug": "bad"}],
                on_error=lambda src, exc: failed.append(src))
    assert len(rows) == 1 and failed == ["greenhouse:bad"]


def test_all_failed_raises():
    with pytest.raises(FeedError):
        search_feeds(search_terms=["x"], locations=["India"], results_wanted=5, hours_old=72,
                     companies=[{"name": "A", "system": "lever", "slug": "a"}],
                     get=_fake({"": FeedHTTPError(500, "u")}))


def test_lever_remote_and_open_board_location():
    lever = [{"id": "u1", "text": "Software Engineer", "hostedUrl": "https://jobs.lever.co/a/u1",
              "createdAt": int(NOW.timestamp() * 1000), "workplaceType": "remote",
              "categories": {"allLocations": ["Remote, Germany"]}, "descriptionPlain": "d"}]
    himalayas = {"jobs": [{"title": "Software Engineer", "companyName": "H", "guid": "g1",
                           "applicationLink": "https://himalayas.app/x",
                           "locationRestrictions": ["India", "US"], "pubDate": int(NOW.timestamp()),
                           "description": "<p>hi</p>"},
                          {"title": "Software Engineer", "companyName": "H2", "guid": "g2",
                           "applicationLink": "https://himalayas.app/y",
                           "locationRestrictions": ["Brazil"], "pubDate": int(NOW.timestamp())}]}
    rows = _run({"api.lever.co": lever, "himalayas.app": himalayas},
                [{"name": "A", "system": "lever", "slug": "a"}])
    assert [r["site"] for r in rows] == ["himalayas"]  # "Remote, Germany" and Brazil are out
    assert rows[0]["description"] == "hi"


def test_still_open():
    get = _fake({"/jobs/7": {"id": 7}})
    assert still_open("https://boards.greenhouse.io/acme/jobs/7", get) is True
    assert still_open("https://boards.greenhouse.io/acme/jobs/8", get) is False
    assert still_open("https://www.linkedin.com/jobs/view/1", get) is None
    assert still_open("https://boards.greenhouse.io/acme/jobs/7",
                      _fake({"": FeedHTTPError(500, "u")})) is None
    ash = _fake({"job-board/acme": {"jobs": [{"id": "abc"}]}})
    assert still_open("https://jobs.ashbyhq.com/acme/abc", ash) is True
    assert still_open("https://jobs.ashbyhq.com/acme/zzz", ash) is False


def test_developer_and_engineer_are_the_same_word_after_another_word():
    from cvflow.discovery.feeds import _term_matcher

    match = _term_matcher("Backend developer")
    assert match("Senior Backend Engineer, Payments") and match("Backend Programmer")
    assert not match("Frontend Engineer") and not match("Backend Analyst")
    assert not _term_matcher("engineer")("Web Developer")  # alone, the word is meant as written
