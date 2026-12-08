from pathlib import Path
from typing import Any

import pytest
import yaml

from cvflow.config import ConfigError, load_config


def _valid() -> dict[str, Any]:
    return {
        "telegram": {"bot_token": "t", "authorized_user_id": 123},
        "schedule": {
            "daily_discovery_time": "08:00",
            "timezone": "Asia/Kolkata",
            "heartbeat_interval_minutes": 720,
        },
        "discovery": {
            "search_terms": ["devops"],
            "locations": ["Remote"],
            "sites": ["linkedin"],
            "results_wanted_per_site": 25,
            "hours_old": 48,
            "country_indeed": "india",
            "linkedin_fetch_description": True,
            "max_distill_per_cohort": 200,
            "top_n_per_cohort": 5,
            "reconsider_discovered": False,
        },
        "preferences": {
            "yoe_have": 2,
            "min_ctc_lpa": 7,
            "exclude_title_keywords": ["senior"],
            "yoe_buffer": 1,
            "top_ctc_lpa": 20,
            "fit_weight": 0.7,
            "comp_weight": 0.3,
            "prefer_roles": {"devops": 0.9},
            "exclude_when": [{"field": "country", "equals": "other"}],
        },
        "llm": {
            "distillation": {
                "provider": "mistral",
                "api_key": "k",
                "base_url": "https://api.mistral.ai/v1",
                "model": "mistral-small-2506",
                "max_requests_per_minute": 60,
            },
            "tailoring": {
                "provider": "cerebras",
                "api_key": "k",
                "base_url": "https://api.cerebras.ai/v1",
                "model": "gpt-oss-120b",
                "max_requests_per_minute": 5,
            },
        },
        "resume": {
            "master_tex_path": "resume/master.tex",
            "output_dir": "data/resumes",
            "latex_compiler": "tectonic",
        },
        "storage": {"db_path": "data/cvflow.db", "form_fields_path": "profile/form_fields.json"},
        "profile": {"knowledge_base_dir": "profile"},
    }


def _write(tmp_path: Path, data: dict[str, Any]) -> Path:
    p = tmp_path / "config.yaml"
    p.write_text(yaml.safe_dump(data))
    return p


def test_loads_valid_config(tmp_path: Path) -> None:
    cfg = load_config(_write(tmp_path, _valid()))
    assert cfg.telegram.authorized_user_id == 123
    assert cfg.llm.distillation.model == "mistral-small-2506"
    assert cfg.llm.tailoring.provider == "cerebras"


def test_public_defaults(tmp_path: Path) -> None:
    cfg = load_config(_write(tmp_path, _valid()))
    assert cfg.discovery.retention_days == 21
    assert cfg.resume.rephrase is False
    assert cfg.resume.max_projects == 2
    assert cfg.resume.use_jd_analysis is False
    assert cfg.discovery.drop_summary_provider == "distillation"


def test_missing_section_raises(tmp_path: Path) -> None:
    data = _valid()
    del data["llm"]
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, data))


def test_fit_comp_must_sum_to_one(tmp_path: Path) -> None:
    data = _valid()
    data["preferences"]["fit_weight"] = 0.5
    data["preferences"]["comp_weight"] = 0.3
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, data))


def test_bad_time_format_raises(tmp_path: Path) -> None:
    data = _valid()
    data["schedule"]["daily_discovery_time"] = "8am"
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, data))


def test_disabled_sections_parsed(tmp_path: Path) -> None:
    data = _valid()
    data["resume"]["sections"] = {"certifications": False, "skills": True}
    cfg = load_config(_write(tmp_path, data))
    assert "certifications" in cfg.resume.disabled_sections
    assert "skills" not in cfg.resume.disabled_sections


def test_no_automation_auth_security(tmp_path: Path) -> None:
    cfg = load_config(_write(tmp_path, _valid()))
    assert not hasattr(cfg, "automation")
    assert not hasattr(cfg, "auth")
    assert not hasattr(cfg, "security")


def test_missing_file_raises() -> None:
    with pytest.raises(ConfigError):
        load_config("/no/such/config.yaml")


def test_extra_body_parsed_and_validated(tmp_path: Path) -> None:
    data = _valid()
    data["llm"]["distillation"]["extra_body"] = {"reasoning_effort": "none"}
    assert load_config(_write(tmp_path, data)).llm.distillation.extra_body == {
        "reasoning_effort": "none"
    }
    assert load_config(_write(tmp_path, _valid())).llm.tailoring.extra_body == {}
    data["llm"]["distillation"]["extra_body"] = "x"
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, data))


def test_example_config_parses() -> None:
    cfg = load_config(Path(__file__).parent.parent / "config.example.yaml")
    assert cfg.llm.distillation.model == "openai/gpt-oss-120b"
    assert cfg.llm.tailoring.provider == "groq"
    # gpt-oss on Groq accepts only low/medium/high; anything else is a 400 on every call.
    assert cfg.llm.distillation.extra_body["reasoning_effort"] in {"low", "medium", "high"}
    assert "google" not in cfg.discovery.sites


def test_min_fit_score_defaults_to_30_and_can_be_turned_off(tmp_path: Path) -> None:
    data = yaml.safe_load((Path(__file__).parent.parent / "config.example.yaml").read_text())
    data["preferences"].pop("min_fit_score", None)
    assert load_config(_write(tmp_path, data)).preferences.min_fit_score == 30
    data["preferences"]["min_fit_score"] = 0
    assert load_config(_write(tmp_path, data)).preferences.min_fit_score == 0


def test_heartbeat_is_off_when_not_set(tmp_path: Path) -> None:
    data = _valid()
    del data["schedule"]["heartbeat_interval_minutes"]
    assert load_config(_write(tmp_path, data)).schedule.heartbeat_interval_minutes == 0
