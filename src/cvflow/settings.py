"""AI provider presets, a live key test, and safe edits of ``config.yaml``."""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from cvflow.config import load_config
from cvflow.llm import LLMError, LLMHTTPError, LLMSetupError, _urllib_post

__all__ = [
    "PRESETS", "Preset", "preference_changes", "provider_changes", "test_key", "update_config"
]


@dataclass(frozen=True)
class Preset:
    id: str
    label: str
    base_url: str
    model: str
    key_url: str
    needs_key: bool
    note: str


PRESETS: list[Preset] = [
    Preset(
        "groq", "Groq (recommended)", "https://api.groq.com/openai/v1", "openai/gpt-oss-120b",
        "https://console.groq.com/keys", True,
        "Free plan, no card needed. Daily limits apply.",
    ),
    Preset(
        "gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-3.5-flash-lite", "https://aistudio.google.com/apikey", True,
        "Free plan with a Google account. Daily limits apply.",
    ),
    Preset(
        "openrouter", "OpenRouter", "https://openrouter.ai/api/v1",
        "nvidia/nemotron-3.5-super-vl:free",
        "https://openrouter.ai/keys", True,
        "Some models are free. Free models are slower and busier.",
    ),
    Preset(
        "ollama", "Ollama (on this computer)", "http://localhost:11434/v1", "llama3.1:8b",
        "https://ollama.com/download", False,
        "Runs on your own computer. No key and no limits, but it is slower and less accurate.",
    ),
    Preset(
        "custom", "Other (any OpenAI-compatible service)", "", "", "", True,
        "Enter the web address, model name and key yourself.",
    ),
]


def test_key(
    preset: Preset,
    key: str,
    *,
    post: Callable[[str, dict[str, str], str], str] = _urllib_post,
) -> str | None:
    """Send one tiny request. None means it works; otherwise a plain sentence for the user."""
    body = json.dumps(
        {"model": preset.model, "messages": [{"role": "user", "content": "Say ok."}],
         "max_tokens": 5}
    )
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        post(preset.base_url.rstrip("/") + "/chat/completions", headers, body)
    except LLMHTTPError as exc:
        if exc.status in (401, 403):
            return "That key was not accepted. Check that you copied all of it."
        if exc.status == 429:
            return "That service says its limit is reached. Wait a while and try again."
        if exc.status == 404:
            return f"That service does not know the model {preset.model}. Pick another one."
        return f"The service answered with an error (HTTP {exc.status}). Try again later."
    except LLMSetupError:
        return "That address or key does not look right. Check for extra spaces or letters."
    except LLMError:
        return "Could not reach the service. Check your internet connection."
    except OSError:
        return "Could not reach the service. Check your internet connection."
    return None


def provider_changes(preset: Preset, key: str) -> dict[str, Any]:
    """``update_config`` edits that point both AI roles at this provider."""
    fields: dict[str, Any] = {
        "provider": preset.id,
        "api_key": key.strip() or "none",  # a local server ignores it, but it cannot be blank
        "base_url": preset.base_url,
        "model": preset.model,
        # gpt-oss is a reasoning model; low effort leaves the token budget for the answer.
        "extra_body": {"reasoning_effort": "low"} if preset.id == "groq" else {},
    }
    return {f"llm.{role}.{k}": v for role in ("distillation", "tailoring")
            for k, v in fields.items()}


_TOP_TITLES = ["principal", "director", "vp", "head of"]


def preference_changes(
    *, years: int, min_lpa: int, target_lpa: int, locations: list[str], search_terms: list[str]
) -> dict[str, Any]:
    """``update_config`` edits for the answers given in setup.

    Only people early in their career have senior titles filtered out. "Manager" is a normal title
    from about three years on in many fields (marketing, product, accounts), so it stays then.
    """
    early = years < 5
    titles = ["senior", "sr."] + _TOP_TITLES if early else _TOP_TITLES if years < 10 else []
    if years < 3:
        titles += ["lead", "manager"]
    rules: list[dict[str, Any]] = [
        {"field": "min_years_required", "greater_than": years + 2},
        {"field": "country", "equals": "other"},
        {"field": "red_flags", "contains_any": ["unpaid", "commission_only", "scam"]},
    ]
    if early:
        rules.insert(0, {"field": "seniority_signal", "contains_any": ["senior", "lead"]})
    return {
        "preferences.yoe_have": years,
        "preferences.yoe_buffer": 2,
        "preferences.min_ctc_lpa": min_lpa,
        "preferences.top_ctc_lpa": max(target_lpa, min_lpa + 1),
        "preferences.exclude_title_keywords": titles,
        "preferences.allow_internships": years < 1,
        "preferences.exclude_when": rules,
        "discovery.locations": locations,
        "discovery.search_terms": search_terms,
    }


def _set(data: dict[str, Any], dotted: str, value: Any) -> None:
    *parents, last = dotted.split(".")
    node = data
    for name in parents:
        child = node.get(name)
        if not isinstance(child, dict):
            child = node[name] = {}
        node = child
    node[last] = value


def update_config(path: str | Path, changes: dict[str, Any]) -> None:
    """Apply ``{"a.b": value}`` edits. The file is replaced only if the result still loads.

    Comments in the file are not kept. Raises ConfigError (file untouched) on a bad result.
    """
    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for dotted, value in changes.items():
        _set(data, dotted, value)
    mode = path.stat().st_mode & 0o777
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True)
        load_config(tmp)
        with contextlib.suppress(OSError):
            tmp.chmod(mode)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
