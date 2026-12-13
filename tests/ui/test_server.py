"""The web server: who may come in, and what each request does."""

from __future__ import annotations

import io
import json
import time
import zipfile
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient
from tests.ui.demo import GOOD_KEY, fake_test_key, job_id, make_build

from cvflow import home
from cvflow.plan import FREE
from cvflow.ui.server import COOKIE, Reply, make_app
from cvflow.ui.state import State

OK = {"X-CV-Flow": "1"}
KEY = "the-desktop-key"
RESUME = (b"Asha Menon\nBengaluru\nExperience\nData analyst, Northwind  Jan 2023 - Jan 2025\n"
          b"Built SQL reports and dashboards for the sales team.\nSkills\nSQL, Excel\n")


def _state(tmp_path, monkeypatch, *, web, ready=True):
    monkeypatch.chdir(tmp_path)
    home.prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    return State(tmp_path, web=web, build=make_build(0, ready), test_key=fake_test_key)


@pytest.fixture
def state(tmp_path, monkeypatch):
    st = _state(tmp_path, monkeypatch, web=False)
    yield st
    st.stop()


@pytest.fixture
def app(state):
    """The desktop app, already opened with its key."""
    client = TestClient(make_app(state, KEY), base_url="http://127.0.0.1:5000", headers=OK)
    assert client.get(f"/?key={KEY}").status_code == 200
    return client


def _until(check, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := check():
            return found
        time.sleep(0.02)
    raise AssertionError("it never happened")


# who may come in


def test_the_desktop_lets_in_only_the_browser_with_the_key(state):
    c = TestClient(make_app(state, KEY), base_url="http://127.0.0.1:5000", headers=OK)
    assert c.get("/api/boot").status_code == 401
    assert c.get("/?key=wrong").status_code == 404
    assert c.get("/api/boot").status_code == 401
    first = c.get(f"/?key={KEY}", follow_redirects=False)
    assert first.status_code == 303 and first.headers["location"] == "/"
    cookie = first.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert c.get("/api/boot").json()["ready"] is True


def test_the_desktop_refuses_other_names_for_this_computer(state):
    c = TestClient(make_app(state, KEY), base_url="http://evil.example", headers=OK,
                   cookies={COOKIE: KEY})
    assert c.get("/api/boot").status_code == 421
    assert c.get("/").status_code == 421


def test_a_change_needs_the_header_another_site_cannot_send(app):
    r = app.post("/api/settings/looks", json={"theme": "dark"}, headers={"X-CV-Flow": ""})
    assert r.status_code == 403
    assert app.get("/api/boot").json()["theme"] == "system"


def test_server_mode_asks_for_the_password(tmp_path, monkeypatch):
    st = _state(tmp_path, monkeypatch, web=True)
    st.auth.set_password("right-password")
    c = TestClient(make_app(st), base_url="http://my.server", headers=OK)
    assert c.get("/api/hello").json() == {"in": False, "web": True}
    for path in ("/api/boot", "/api/jobs", "/api/resumes/master/pdf", "/api/export",
                 "/api/events", "/ext/pro.js", "/api/ext/x"):
        assert c.get(path).status_code == 401, path
    assert c.post("/api/login", json={"password": "nope"}).status_code == 403
    assert c.post("/api/login", json={"password": "right-password"}).status_code == 200
    assert c.get("/api/boot").status_code == 200
    assert c.post("/api/logout").status_code == 200
    assert c.get("/api/boot").status_code == 401
    for _ in range(5):
        c.post("/api/login", json={"password": "nope"})
    locked = c.post("/api/login", json={"password": "right-password"})
    assert locked.status_code == 429 and locked.json()["wait"] > 50
    st.stop()


def test_the_cookie_is_secure_behind_https(tmp_path, monkeypatch):
    st = _state(tmp_path, monkeypatch, web=True)
    st.auth.set_password("right-password")
    c = TestClient(make_app(st), base_url="http://my.server", headers=OK)
    r = c.post("/api/login", json={"password": "right-password"},
               headers={"X-Forwarded-Proto": "https"})
    assert "secure" in r.headers["set-cookie"].lower()
    st.stop()


@pytest.mark.parametrize("path", [
    "/..%2f..%2fauth.py", "/assets/..%2f..%2fserver.py", "/%2e%2e/auth.py", "/assets/none.js"])
def test_files_outside_the_built_pages_are_never_sent(app, path):
    assert app.get(path).status_code == 404


def test_every_answer_has_the_safety_headers(app):
    for path in ("/api/boot", "/api/none"):
        h = app.get(path).headers
        assert "default-src 'self'" in h["content-security-policy"]
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"


def test_odd_requests_get_a_plain_answer(app):
    assert app.post("/api/settings/looks", content=b"{not json").status_code == 400
    assert app.post("/api/settings/looks", content=b"[1]").status_code == 400
    assert app.post("/api/settings/looks", content=b"x" * 1_100_000).status_code == 413
    assert app.get("/api/nothing-here").status_code == 404


# jobs


def test_a_search_is_shown_while_it_runs_and_then_kept(app, state):
    heard = []
    state.listen(lambda: heard.append(json.dumps(app.get("/api/jobs").json()["search"])))
    assert app.post("/api/search").status_code == 200
    _until(lambda: not state.search.running)
    seen = [json.loads(h) for h in heard]
    during = [s for s in seen if s["running"]]
    assert during and during[-1]["checked"] == 46
    assert during[-1]["trays"] == {"pay": 2, "scam": 1, "skills": 1, "level": 1}
    assert during[-1]["passed"] == 5 and during[-1]["read"] == during[-1]["total"] == 8
    got = app.get("/api/jobs").json()
    assert got["last"]["checked"] == 46 and len(got["jobs"]) == 5
    assert [j["fit"] for j in got["jobs"]] == [88, 84, 79, 72, 66]
    assert got["taken_out"]["scam"][0]["title"] == "Typing work from home"
    assert got["left"]["searches"] == FREE.runs_per_day - 1


def test_the_daily_limit_is_said_in_words(app, state):
    state.engine.usage.record("run")
    state.engine.usage.record("run")
    r = app.post("/api/search")
    assert r.status_code == 429 and r.json()["limit"] and "both searches" in r.json()["error"]


def test_one_job_in_full(app):
    j = app.get(f"/api/jobs/{job_id('marigold')}").json()
    assert j["skills"]["both"] == ["sql"] and j["skills"]["new"] == ["dbt", "airflow"]
    assert j["checks"][0] == {"ok": True, "text": "Posted on the company's own hiring page"}
    assert any("16 lakh" in k for k in j["know"]) or j["pay"] == 16
    assert j["post"][0] == "About the role"
    care = app.get(f"/api/jobs/{job_id('cobalt')}").json()
    assert any(not c["ok"] and "first seen" in c["text"] for c in care["checks"])
    board = app.get(f"/api/jobs/{job_id('brightpath')}").json()
    assert {"ok": True, "text": "No fee or deposit asked"} in board["checks"]
    assert app.get("/api/jobs/none").status_code == 404


def test_keep_and_not_for_me(app):
    jid = job_id("lantern")
    app.post(f"/api/jobs/{jid}/keep", json={"on": True})
    assert app.get(f"/api/jobs/{jid}").json()["kept"] is True
    assert app.post(f"/api/jobs/{jid}/skip").status_code == 200
    assert jid not in [j["id"] for j in app.get("/api/jobs").json()["jobs"]]
    assert app.post(f"/api/jobs/{jid}/skip").status_code == 409  # already gone
    assert app.post("/api/jobs/none/skip").status_code == 404


def test_tailor_then_see_the_page_and_save_the_pdf(app, state):
    jid = job_id("cobalt")
    assert app.post(f"/api/jobs/{jid}/tailor").status_code == 200
    _until(lambda: app.get(f"/api/jobs/{jid}").json()["ready"])
    page = app.get(f"/api/resumes/{jid}/page").json()
    rows = page["sections"][0]["rows"]
    assert any(r.get("was") == "Built dashboards for sales and operations leads" for r in rows)
    pdf = app.get(f"/api/resumes/{jid}/pdf")
    assert pdf.content.startswith(b"%PDF")
    assert "Cobalt" in pdf.headers["content-disposition"]
    assert app.get("/api/resumes").json()["tailored"][0]["id"] == jid


def test_a_failed_resume_says_why_on_the_job(app, state, monkeypatch):
    def boom(_id):
        raise RuntimeError("no luck")

    monkeypatch.setattr(state.engine, "tailor", boom)
    jid = job_id("fernhill")
    app.post(f"/api/jobs/{jid}/tailor")
    note = _until(lambda: (n := app.get(f"/api/jobs/{jid}").json()["note"])["tone"] == "bad" and n)
    assert "no luck" in note["text"]
    assert state.begin_work()  # the lock was given back
    state.end_work()


def test_the_master_page_and_pdf(app):
    page = app.get("/api/resumes/master/page").json()
    assert page["head"][0] == "Asha Menon"
    assert app.get("/api/resumes/master/pdf").content.startswith(b"%PDF")
    assert app.get("/api/boot").json()["person"] == "Asha Menon"


# settings


def test_what_to_look_for_is_checked_and_saved(app, state):
    good = {"terms": ["Data analyst"], "places": ["Delhi NCR", "Remote"], "years": 3,
            "min_pay": 6, "target_pay": 12}
    got = app.post("/api/settings/look", json=good).json()
    assert got["places"] == ["Delhi NCR", "Remote"] and got["years"] == 3
    assert state.engine.config.discovery.locations == ["Delhi", "Gurugram", "Noida", "Remote"]
    bad = app.post("/api/settings/look", json={**good, "terms": [], "target_pay": 2})
    assert bad.status_code == 400 and set(bad.json()["fields"]) == {"terms", "target_pay"}


def test_at_least_one_site_stays_on(app, state):
    assert app.post("/api/settings/site", json={"id": "feeds", "on": False}).status_code == 400
    app.post("/api/settings/site", json={"id": "naukri", "on": True})
    assert state.engine.config.discovery.sites == ["feeds", "naukri"]
    assert app.post("/api/settings/site", json={"id": "evil", "on": True}).status_code == 400


def test_a_key_is_kept_only_when_it_works(app, state):
    bad = app.post("/api/settings/ai", json={"id": "groq", "key": "wrong-key-123"})
    assert bad.status_code == 400 and "not accepted" in bad.json()["error"]
    assert "wrong-key-123" not in (state.home / "config.yaml").read_text(encoding="utf-8")
    assert app.post("/api/settings/ai", json={"id": "groq", "key": ""}).status_code == 400
    assert app.post("/api/settings/ai", json={"id": "groq", "key": GOOD_KEY}).json()["ok"]
    assert app.get("/api/settings").json()["ai"]["connected"]
    assert GOOD_KEY not in app.get("/api/settings").text  # the key never goes back to the page
    assert app.post("/api/settings/ai/check").json() == {"ok": True}


def test_daily_search_turned_on_late_waits_for_tomorrow(app, state):
    from datetime import datetime

    state.now = lambda: datetime(2026, 3, 4, 17, 0)
    got = app.post("/api/settings/daily", json={"on": True, "time": "8:30"}).json()
    assert got["daily"] == {"on": True, "time": "08:30"}
    state.tick_once()
    assert not state.search.running and state.last_run() is None
    assert state.prefs.get("last_auto") == "2026-03-04"
    assert app.post("/api/settings/daily", json={"on": True, "time": "25:00"}).status_code == 400


def test_export_has_the_work_but_no_key(app):
    app.post("/api/settings/ai", json={"id": "groq", "key": GOOD_KEY})
    with zipfile.ZipFile(io.BytesIO(app.get("/api/export").content)) as zf:
        names = zf.namelist()
        assert "resume/master.tex" in names and "data/cvflow.db" in names
        assert not any("config.yaml" in n or "server.json" in n for n in names)
        assert all(GOOD_KEY.encode() not in zf.read(n) for n in names)


def test_start_over_needs_the_words(app, state):
    assert app.post("/api/start-over", json={"confirm": "yes"}).status_code == 400
    assert (state.home / "resume").exists()


# setup


def test_setup_from_a_file_to_a_finished_profile(tmp_path, monkeypatch):
    st = _state(tmp_path, monkeypatch, web=False, ready=False)
    c = TestClient(make_app(st, KEY), base_url="http://127.0.0.1:5000", headers=OK,
                   cookies={COOKIE: KEY})
    assert c.get("/api/boot").json()["ready"] is False
    up = c.post("/api/setup/file", content=RESUME, headers={"X-File-Name": "Asha%20CV.txt"})
    found = up.json()["found"]
    assert up.json()["file"] == "Asha CV.txt"
    assert found["name"] == "Asha Menon" and found["years"] == 2
    assert found["places"] == ["Bengaluru"] and "Business analyst" in found["ideas"]
    answers = {"terms": ["Data analyst"], "places": ["Bengaluru"], "years": 2,
               "min_pay": 6, "target_pay": 12}
    assert c.post("/api/setup/build", json=answers).status_code == 409  # no AI service yet
    c.post("/api/settings/ai", json={"id": "groq", "key": GOOD_KEY})
    assert c.post("/api/setup/build", json=answers).status_code == 200
    done = _until(lambda: (s := c.get("/api/setup").json())["done"] and s)
    assert done["ready"] and len(done["notes"]) == 3 and not done["error"]
    assert st.engine.config.discovery.search_terms == ["Data analyst"]
    st.stop()


@pytest.mark.parametrize("name,data,says", [
    ("cv.exe", b"MZ", "not supported"), ("cv.txt", b"", "empty"),
    ("cv.txt", b"two words", "almost no text"), ("cv.pdf", b"not a pdf", "damaged"),
])
def test_a_bad_file_gets_a_plain_answer(app, name, data, says):
    r = app.post("/api/setup/file", content=data, headers={"X-File-Name": name})
    assert r.status_code == 400 and says in r.json()["error"]


def test_a_huge_file_is_refused(app):
    r = app.post("/api/setup/file", content=b"x" * (5 * 1024 * 1024 + 1),
                 headers={"X-File-Name": "cv.txt"})
    assert r.status_code == 413 and "5 MB" in r.json()["error"]


def test_a_file_name_cannot_leave_the_upload_folder(app, state):
    r = app.post("/api/setup/file", content=RESUME,
                 headers={"X-File-Name": "..%2F..%2F..%2Fevil.txt"})
    assert r.status_code == 200
    assert (state.home / "data" / "upload" / "evil.txt").is_file()


def test_setup_without_a_resume(app):
    short = app.post("/api/setup/words", json={"name": "A", "about": "hi"})
    assert set(short.json()["fields"]) == {"name", "about"}
    ok = app.post("/api/setup/words", json={
        "name": "Ravi Shah", "about": "I worked as an accountant for three years in Pune and I "
        "know Tally and GST well."})
    assert ok.json()["found"]["name"] == "Ravi Shah"


def test_the_exact_reason_when_the_profile_step_fails(app, state):
    app.post("/api/settings/ai", json={"id": "groq", "key": GOOD_KEY})
    app.post("/api/setup/file", content=RESUME, headers={"X-File-Name": "cv.txt"})
    state.engine.onboard.run_auto = lambda *_a: SimpleNamespace(
        report=["Profile generation failed, nothing was written: too busy"], pdf_path=None)
    app.post("/api/setup/build", json={"terms": ["x"], "places": ["Pune"], "years": 1})
    got = _until(lambda: (s := app.get("/api/setup").json())["error"] and s)
    assert "too busy" in got["error"] and not got["running"]


# the add-on


def test_the_addon_answers_under_its_own_path(app, state, tmp_path):
    assert app.get("/api/ext/board").status_code == 404
    assert app.get("/ext/pro.js").status_code == 404
    web = tmp_path / "addon"
    web.mkdir()
    (web / "pro.js").write_text("export default 1", encoding="utf-8")
    state.ext = SimpleNamespace(
        name="Pro", limits=FREE, version="1", web_dir=web, tick=lambda _s: None,
        handle=lambda _s, m, p, d: Reply(b"a,b", "x.csv") if p == "csv" else [m, p, d])
    assert app.post("/api/ext/board/move", json={"to": "applied"}).json() == [
        "POST", "board/move", {"to": "applied"}]
    assert app.get("/api/ext/board?x=1").json() == ["GET", "board", {"x": "1"}]
    assert app.get("/api/ext/csv").content == b"a,b"
    assert app.get("/ext/pro.js").text == "export default 1"
    assert app.get("/ext/..%2f..%2fconfig.yaml").status_code == 404
    assert app.get("/api/boot").json()["pro"]["ui"] is True
