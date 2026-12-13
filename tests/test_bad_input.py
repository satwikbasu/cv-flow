"""Bad files, bad answers and bad data that real use will sooner or later bring."""

import json
from http.client import RemoteDisconnected
from pathlib import Path
from typing import Any

import pytest
from tests.test_onboarding_bundle import _valid

from cvflow.discovery import normalize_rows
from cvflow.discovery.benchmark import fit_scores
from cvflow.discovery.distill import Crux
from cvflow.discovery.skills import uncovered_skills
from cvflow.llm import ChatClient, LLMError, LLMHTTPError, LLMSetupError, explain
from cvflow.onboarding import OnboardingError
from cvflow.onboarding.applier import apply_bundle
from cvflow.onboarding.backends import _known_roles
from cvflow.onboarding.bundle import CandidateBundle
from cvflow.onboarding.parse import ResumeParseError, parse_resume
from cvflow.resume import ResumeTailor
from cvflow.storage import ApplicationStore


@pytest.mark.parametrize("name", ["cv.pdf", "cv.docx"])
def test_a_damaged_file_is_a_plain_message(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_bytes(b"not really")
    with pytest.raises(ResumeParseError, match="damaged or not a real"):
        parse_resume(tmp_path / name)


def test_a_locked_pdf_says_so(tmp_path: Path) -> None:
    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(100, 100)
    w.encrypt("secret")
    w.write(tmp_path / "cv.pdf")
    with pytest.raises(ResumeParseError, match="password"):
        parse_resume(tmp_path / "cv.pdf")


@pytest.mark.parametrize("codec", ["cp1252", "utf-16", "utf-8-sig"])
def test_text_files_from_older_programs(tmp_path: Path, codec: str) -> None:
    (tmp_path / "cv.txt").write_bytes("Résumé of Asha".encode(codec))
    assert parse_resume(tmp_path / "cv.txt").text == "Résumé of Asha"


@pytest.mark.parametrize("slug", ["/abs", "../../up", "a/b", "nul"])
def test_a_project_name_can_never_leave_the_folder(tmp_path: Path, slug: str) -> None:
    home = tmp_path / "a" / "home"
    home.mkdir(parents=True)
    d = _valid()
    d["project_docs"] = {slug: "x"}
    d["resume"]["project_blocks"] = {slug: "y"}
    with pytest.raises(OnboardingError, match="unsafe project name"):
        apply_bundle(CandidateBundle.model_validate(d), home)
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def _crux(job_id: str) -> Crux:
    return Crux(job_id=job_id, role_family="data", seniority_signal="junior",
                min_years_required=1, max_years_required=2, work_mode="remote", location_text="",
                country="india", stated_salary=None, tech_stack=[], night_shift_only=False,
                app_maintenance_focus=False, company_type="product", red_flags=[],
                applicant_instructions=None, one_line="x")


def test_odd_scores_never_stop_a_search() -> None:
    scores = {"a": "high", "b": 9999, "c": -5, "d": "72", "e": None}
    reply = json.dumps({"results": [
        {"job_id": k, "fit_score": v, "fit_reason": None, "concern_codes": None}
        for k, v in scores.items()]})
    provider = type("P", (), {"generate": lambda *_a, **_k: reply})()
    out = fit_scores([_crux(k) for k in scores], fingerprint="", prefer_roles={},
                     provider=provider)
    assert {k: r.fit_score for k, r in out.items()} == {"a": 0, "b": 100, "c": 0, "d": 72, "e": 0}
    assert out["a"].concerns == ["RANKING_DEGRADED"] and out["b"].fit_reason == ""


def test_rows_that_are_not_rows_are_ignored() -> None:
    good = {"id": "1", "site": "lever", "title": "Analyst", "job_url": "https://x.test/1"}
    rows: list[Any] = [None, "x", {}, good]
    assert len(normalize_rows(rows)) == 1


def test_a_damaged_database_is_kept_aside(tmp_path: Path) -> None:
    db = tmp_path / "jobs.db"
    db.write_bytes(b"garbage" * 500)
    store = ApplicationStore(db)
    store.add("a:1", "Acme", "Analyst", "https://x.test/1")
    assert store.get("a:1") is not None
    kept = list(tmp_path.glob("jobs.db.damaged-*"))
    assert len(kept) == 1 and kept[0].read_bytes().startswith(b"garbage")


def _client(reply: str = "") -> ChatClient:
    body = json.dumps({"choices": [{"message": {"content": reply}}]})
    return ChatClient(base_url="https://x.test", api_key="k", model="m",
                      max_requests_per_minute=9, post_fn=lambda *_a: body)


def test_json_inside_a_code_block_is_unwrapped() -> None:
    assert _client('```json\n{"a": 1}\n```').generate_structured("p") == '{"a": 1}'


def test_a_dropped_connection_and_a_bad_address(monkeypatch: pytest.MonkeyPatch) -> None:
    def gone(*_a: object, **_k: object) -> None:
        raise RemoteDisconnected("bye")

    monkeypatch.setattr("urllib.request.urlopen", gone)
    client = ChatClient(base_url="https://x.test", api_key="k", model="m",
                        max_requests_per_minute=9)
    with pytest.raises(LLMError) as dropped:
        client.generate("p")
    assert "internet" in explain(dropped.value)
    client = ChatClient(base_url="nonsense", api_key="k", model="m", max_requests_per_minute=9)
    with pytest.raises(LLMSetupError):
        client.generate("p")


def test_ai_errors_are_plain_sentences() -> None:
    assert "key" in explain(LLMHTTPError("POST https://x -> HTTP 401", 401))
    assert "limit" in explain(LLMHTTPError("x", 429))
    assert "https" not in explain(LLMHTTPError("POST https://x -> HTTP 500", 500))


def test_a_made_up_name_is_not_accepted_in_a_reword() -> None:
    tailor = ResumeTailor.__new__(ResumeTailor)
    tailor._fact_corpus = "Works with Power BI."
    assert not tailor._guard_ok("Made a dashboard", "Made a dashboard in Tableau")
    assert tailor._guard_ok("Made a dashboard", "Made a dashboard in Power BI")


def test_a_per_minute_limit_is_waited_out_not_given_up_on() -> None:
    sleeps: list[float] = []
    left = [LLMHTTPError("slow down", 429, retry_after=15.0)] * 6

    def post(*_a: object) -> str:
        if left:
            raise left.pop()
        return json.dumps({"choices": [{"message": {"content": "hi"}}]})

    client = ChatClient(base_url="https://x.test", api_key="k", model="m",
                        max_requests_per_minute=99, post_fn=post, sleep=sleeps.append)
    assert client.generate("p") == "hi"
    assert sleeps == [16.0] * 6


def test_job_titles_become_families_and_the_main_one_ranks_high() -> None:
    assert _known_roles({"Staff Nurse": 1.0, "wizard": 1}) == {"healthcare": 1.0}
    assert _known_roles({"backend": 0.5, "devops": 0.25}) == {"backend": 0.9, "devops": 0.45}
    assert _known_roles(["hr"]) == {"hr": 0.9}
    assert _known_roles(None) == {}


def test_web_basics_come_with_react() -> None:
    assert uncovered_skills(["HTML", "CSS", "Go"], frozenset({"react"}), {}) == ["go"]


def test_a_career_break_is_never_reworded() -> None:
    tailor = ResumeTailor.__new__(ResumeTailor)
    tailor._fact_corpus = ""
    assert not tailor._guard_ok("Career break, family", "Managed family alongside work")
