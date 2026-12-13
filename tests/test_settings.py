import os
import stat
import sys
from pathlib import Path

import pytest
import yaml

from cvflow import settings
from cvflow.config import ConfigError
from cvflow.llm import LLMError, LLMHTTPError
from cvflow.settings import PRESETS, update_config

DATA = Path(__file__).parent.parent / "src" / "cvflow" / "data"


def _raises(exc: Exception):  # type: ignore[no-untyped-def]
    def post(*_a: object) -> str:
        raise exc

    return post


@pytest.mark.parametrize(
    ("exc", "words"),
    [
        (LLMHTTPError("x", 401), "not accepted"),
        (LLMHTTPError("x", 429), "limit"),
        (LLMHTTPError("x", 404), "model"),
        (LLMError("down"), "internet"),
    ],
)
def test_test_key_explains_failures(exc: Exception, words: str) -> None:
    msg = settings.test_key(PRESETS[0], "k", post=_raises(exc))
    assert msg is not None and words in msg


def test_test_key_ok_and_ollama_sends_no_auth() -> None:
    seen: dict[str, dict[str, str]] = {}

    def post(_url: str, headers: dict[str, str], _body: str) -> str:
        seen["h"] = headers
        return "{}"

    ollama = next(p for p in PRESETS if p.id == "ollama")
    assert settings.test_key(ollama, "", post=post) is None
    assert "Authorization" not in seen["h"] and not ollama.needs_key


def test_update_config_edits_and_keeps_mode(tmp_path: Path) -> None:
    p = tmp_path / "config.yaml"
    p.write_text((DATA / "config.example.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    if sys.platform != "win32":
        p.chmod(0o600)
    update_config(p, {"llm.tailoring.model": "other-model"})
    saved = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert saved["llm"]["tailoring"]["model"] == "other-model"
    if sys.platform != "win32":
        assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert [f.name for f in tmp_path.iterdir()] == ["config.yaml"]


def test_update_config_refuses_a_result_that_does_not_load(tmp_path: Path) -> None:
    p = tmp_path / "config.yaml"
    text = (DATA / "config.example.yaml").read_text(encoding="utf-8")
    p.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError):
        update_config(p, {"discovery.hours_old": "soon"})
    assert p.read_text(encoding="utf-8") == text
    assert [f.name for f in tmp_path.iterdir()] == ["config.yaml"]


def test_switching_provider_drops_groq_only_options(tmp_path: Path) -> None:
    groq, gemini = (next(p for p in settings.PRESETS if p.id == i) for i in ("groq", "gemini"))
    assert settings.provider_changes(groq, " k ")["llm.tailoring.extra_body"]
    changes = settings.provider_changes(gemini, " k ")
    assert changes["llm.tailoring.extra_body"] == {}
    assert changes["llm.distillation.api_key"] == "k"


def test_only_early_career_people_lose_senior_titles() -> None:
    def titles(years: int) -> list[str]:
        out = settings.preference_changes(
            years=years, min_lpa=5, target_lpa=0, locations=["India"], search_terms=["accountant"]
        )
        assert out["preferences.top_ctc_lpa"] == 6
        return list(out["preferences.exclude_title_keywords"])

    assert {"senior", "manager"} <= set(titles(1))
    assert "senior" in titles(3) and "manager" not in titles(3)
    assert "senior" not in titles(6) and "director" in titles(6)
    assert titles(12) == []
