"""What each screen shows, as plain data. Reads the shared state and never changes it."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import cvflow
from cvflow import extensions, licence
from cvflow.discovery.feeds import COMPANY_SYSTEMS
from cvflow.discovery.skills import load_skill_profile, uncovered_skills
from cvflow.resume.page import page, page_from_file
from cvflow.settings import PRESETS
from cvflow.statemachine import Status
from cvflow.ui import words
from cvflow.ui.state import State

__all__ = ["SITES", "allowance", "boot", "can_check", "job", "jobs", "master_pdf", "page_of",
           "resumes", "search", "settings", "setup"]

log = logging.getLogger("cvflow.ui")

WAITING = "Your AI service's free limit is refilling. This goes on by itself in a few minutes."

_COMPANY_SITES = (
    "boards.greenhouse.io", "job-boards.greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com",
    "jobs.smartrecruiters.com", "apply.workable.com", ".recruitee.com",
)
# (id, name, whether the site forbids automated searches)
SITES = [
    ("feeds", "Company sites and open boards", False), ("linkedin", "LinkedIn", True),
    ("indeed", "Indeed", True), ("naukri", "Naukri", True),
]


def _person(state: State) -> str:
    """The name on the master résumé, for the corner of the screen."""
    root = Path(state.engine.config.resume.master_tex_path)
    try:
        head = page(root.read_text(encoding="utf-8").split("\\input{sections", 1)[0],
                    root.parent)["head"]
    except (OSError, ValueError):
        return ""
    return str(head[0])[:60] if head else ""


def allowance(state: State) -> dict[str, Any]:
    usage, lim = state.engine.usage, state.engine.limits
    return {"searches": usage.left("run"), "searches_max": lim.runs_per_day,
            "resumes": usage.left("tailor"), "resumes_max": lim.tailors_per_day}


def _ai_ok(cfg: Any) -> bool:
    llm = cfg.llm.tailoring
    return bool(llm.api_key and llm.base_url and llm.model)


def _ai_name(provider: str) -> str:
    return next((p.label.split(" (")[0] for p in PRESETS if p.id == provider), provider)


def boot(state: State) -> dict[str, Any]:
    """What the app needs before it can draw anything."""
    cfg, ready, ext = state.engine.config, state.engine.ready, state.ext
    return {
        "version": cvflow.__version__, "web": state.web, "ready": ready,
        "can_quit": state.in_browser,
        "person": _person(state) if ready else "",
        "theme": state.prefs.get("theme", "system"), "calm": bool(state.prefs.get("calm", False)),
        "ai_ok": _ai_ok(cfg), "left": allowance(state),
        "daily": {"on": bool(state.prefs.get("daily", False)),
                  "time": cfg.schedule.daily_discovery_time},
        "pro": {
            "on": ext is not None, "name": getattr(ext, "name", ""),
            "ui": getattr(ext, "web_dir", None) is not None,
            "version": getattr(ext, "version", ""),
            "on_sale": bool(licence.BUY_URL and licence.SERVER_URL), "buy_url": licence.BUY_URL,
            "error": extensions.load_error or "",
        },
        "searching": state.search.running,
    }


def search(state: State) -> dict[str, Any]:
    """The search that is running, or ``{"running": False}``."""
    run = state.search
    if not run.running:
        return {"running": False}
    return {
        "running": True, "stage": run.stage, "seconds": int(time.monotonic() - run.started),
        "checked": run.checked, "total": run.total, "read": min(run.read, run.total),
        "passed": run.passed, "waiting": state.ai_waiting, "trays": dict(run.trays),
        "feed": list(run.feed),
    }


def _codes(raw: str | None) -> list[str]:
    try:
        return [str(c) for c in json.loads(raw or "[]")]
    except ValueError:
        return []


def _note(state: State, app: Any, flags: list[words.FlagView], codes: list[str]) -> dict[str, str]:
    """The one line a job card has room for: what matters most."""
    if app.job_id in state.tailoring:
        return {"tone": "busy", "text": WAITING if state.ai_waiting else "Tailoring your résumé"}
    if error := state.tailor_errors.get(app.job_id):
        return {"tone": "bad", "text": error}
    if app.status is Status.TAILORED:
        return {"tone": "good", "text": "Résumé ready"}
    if warn := next((f for f in flags if f.level != "info"), None):
        return {"tone": "care", "text": warn.text}
    if code := next((c for c in codes if c not in ("PAY_UNKNOWN", "YOE_UNKNOWN")), None):
        return {"tone": "plain", "text": words.concern_text(code)}
    return {"tone": "plain", "text": ""}


def _card(state: State, app: Any) -> dict[str, Any]:
    flags, codes = words.flags_of(app), _codes(app.concerns)
    return {
        "id": app.job_id, "title": app.role, "company": app.company,
        "place": ", ".join(p for p in (x.strip() for x in app.location.split(",")) if p),
        "age": words.age_text(app.date_posted, app.discovered_at, datetime.now()),
        "source": words.source_text(app.job_id), "url": app.jd_url, "fit": app.fit_score,
        "reason": words.clean(app.fit_reason or ""), "pay": app.ctc_lpa,
        # The status changes just before the notes on what changed are saved.
        "ready": app.status is Status.TAILORED and bool(app.tailored_pdf_path)
        and app.job_id not in state.tailoring,
        "tailoring": app.job_id in state.tailoring, "note": _note(state, app, flags, codes),
        "kept": app.job_id in (state.prefs.get("kept") or []),
        "care": any(f.level != "info" for f in flags),
    }


def _groups(state: State, apps: list[Any]) -> list[dict[str, Any]]:
    group = getattr(state.ext, "group", None)
    if not state.engine.limits.grouped or group is None:
        return []
    try:
        cruxes = state.engine.store.cruxes([a.job_id for a in apps])
        return [{"title": t, "ids": [a.job_id for a in g]} for t, g in group(apps, cruxes)]
    except Exception:  # noqa: BLE001 (fall back to one plain list)
        log.exception("add-on grouping failed")
        return []


def jobs(state: State) -> dict[str, Any]:
    """The home screen: the last search, its shortlist and what was taken out."""
    apps = [a for a in state.engine.store.last_search_jobs()
            if a.status in (Status.DISCOVERED, Status.TAILORED)]
    apps.sort(key=lambda a: a.fit_score or 0, reverse=True)
    last, cfg = state.last_run(), state.engine.config
    trays, unread = words.taken_out(last.dropped if last else [])
    return {
        "jobs": [_card(state, a) for a in apps], "groups": _groups(state, apps),
        "last": {
            "at": last.at, "checked": last.checked, "notices": last.notices,
            "error": last.error or "", "unread": unread,
        } if last else None,
        "taken_out": trays, "search": search(state), "left": allowance(state),
        "pay": {"min": cfg.preferences.min_ctc_lpa, "target": cfg.preferences.top_ctc_lpa},
        "ai": _ai_name(cfg.llm.tailoring.provider), "sites": list(cfg.discovery.sites),
    }


def can_check(url: str) -> bool:
    """Whether the post is on a hiring system that can be asked if it is still open."""
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or (h[0] == "." and host.endswith(h)) for h in _COMPANY_SITES)


def _skills(state: State, job_id: str) -> dict[str, list[str]]:
    """Skills the post asks for, split by whether they are in the person's profile."""
    crux = state.engine.store.cruxes([job_id]).get(job_id) or {}
    asked = [*(crux.get("must_have_skills") or []), *(crux.get("tech_stack") or [])]
    asked = list(dict.fromkeys(str(s).strip().lower() for s in asked if str(s).strip()))[:8]
    have, synonyms = load_skill_profile(
        Path(state.engine.config.profile.knowledge_base_dir) / "candidate_skills.yaml")
    missing = set(uncovered_skills(asked, have, synonyms))
    return {"both": [s for s in asked if s not in missing],
            "new": [s for s in asked if s in missing],
            "yours": sorted(h for h in have if h not in asked and len(h) <= 22)[:4]}


_SCAM_CHECKS = [
    ("scam_fee", "No fee or deposit asked"),
    ("scam_task", "Not a paid-task or earn-daily offer"),
    ("scam_chat", "No WhatsApp or Telegram interview"),
    ("scam_email", "No free mail address as contact"),
]
_OTHER_CHECKS = [
    ("stale", "Posted in the last 30 days"), ("reposted", "Not a repost"),
    ("bond", "No training or service bond"),
]


def _checks(app: Any, flags: list[words.FlagView]) -> list[dict[str, Any]]:
    """What was checked, in words. Only checks that really ran for this post are listed."""
    found = {f.kind: f for f in flags if f.level != "info"}
    company = app.job_id.partition(":")[0] in COMPANY_SYSTEMS
    out: list[dict[str, Any]] = []
    if company:  # the scam checks are skipped there
        out.append({"ok": True, "text": "Posted on the company's own hiring page"})
    for kind, good in _OTHER_CHECKS if company else _SCAM_CHECKS + _OTHER_CHECKS:
        flag = found.pop(kind, None)
        if kind == "stale" and flag is None and not app.date_posted_parsed:
            continue  # the post has no date, so there was nothing to check
        out.append({"ok": flag is None, "text": flag.text if flag else good})
    return out + [{"ok": False, "text": f.text} for f in found.values()]


def _to_know(app: Any, flags: list[words.FlagView], pay: Any) -> list[str]:
    said = [words.concern_text(c) for c in _codes(app.concerns) if c != "PAY_UNKNOWN"]
    if app.ctc_lpa is None:
        said.append("The pay is not stated. Ask about it early.")
    elif pay.top_ctc_lpa and app.ctc_lpa > pay.top_ctc_lpa:
        said.append(f"₹{app.ctc_lpa:g} lakh is more than you hoped for.")
    elif pay.min_ctc_lpa and app.ctc_lpa >= pay.min_ctc_lpa:
        said.append(f"₹{app.ctc_lpa:g} lakh is inside your range.")
    said += [f.text for f in flags if f.kind != "no_salary"]
    return list(dict.fromkeys(said))


def job(state: State, job_id: str) -> dict[str, Any] | None:
    """One job in full."""
    app = state.engine.store.get(job_id)
    if app is None:
        return None
    flags = words.flags_of(app)
    text = state.engine.store.get_jd_text(job_id) or ""
    return {
        **_card(state, app), "skills": _skills(state, job_id), "checks": _checks(app, flags),
        "know": _to_know(app, flags, state.engine.config.preferences),
        "post": [p.strip() for p in text.replace("\r", "").split("\n") if p.strip()],
        "can_check": can_check(app.jd_url), "can_skip": app.status is Status.DISCOVERED,
    }


def master_pdf(state: State) -> Path:
    return Path(state.engine.config.resume.output_dir) / "onboarding.pdf"


def resumes(state: State) -> dict[str, Any]:
    """The master résumé and every tailored one, newest first."""
    return {
        "master": {"pdf": master_pdf(state).is_file()},
        "tailored": [{
            "id": a.job_id, "title": a.role, "company": a.company, "at": a.tailored_at or "",
            "pdf": Path(a.tailored_pdf_path or "").is_file(), "url": a.jd_url,
        } for a in state.engine.store.list_tailored()],
        "left": allowance(state),
    }


def page_of(state: State, job_id: str | None) -> dict[str, Any] | None:
    """The page as blocks: the master, or the version for one job with its reworded lines."""
    master = Path(state.engine.config.resume.master_tex_path)
    path, new_to_old = master, {}
    if job_id is not None:
        app = state.engine.store.get(job_id)
        if app is None or not app.tailored_pdf_path:
            return None
        path = Path(app.tailored_pdf_path).with_suffix(".tex")
        new_to_old = {new: old for old, new in state.load_reworded(job_id).items()}
    try:
        return page_from_file(path, master.parent, new_to_old)
    except (OSError, ValueError):
        return None


def _services() -> list[dict[str, Any]]:
    return [{"id": p.id, "name": p.label.split(" (")[0], "note": p.note, "key_url": p.key_url,
             "needs_key": p.needs_key, "model": p.model} for p in PRESETS]


def _pro_until(state: State) -> str:
    token = licence.load_saved(state.home) if state.ext is not None else None
    if not token:
        return ""
    try:
        end = licence.verify(token).expires
    except licence.LicenceError as exc:
        return str(exc)
    return end.isoformat() if end else "forever"


def settings(state: State) -> dict[str, Any]:
    """Everything the Settings screen edits."""
    cfg = state.engine.config
    llm, on = cfg.llm.tailoring, set(cfg.discovery.sites)
    return {
        "terms": list(cfg.discovery.search_terms),
        "places": words.shown_places(list(cfg.discovery.locations)),
        "years": cfg.preferences.yoe_have, "min_pay": cfg.preferences.min_ctc_lpa,
        "target_pay": cfg.preferences.top_ctc_lpa,
        "sites": [{"id": i, "name": n, "on": i in on, "risky": r,
                   "warned": bool(state.prefs.get(f"warned_{i}", False))} for i, n, r in SITES],
        "ai": {"id": llm.provider, "name": _ai_name(llm.provider), "model": llm.model,
               "connected": _ai_ok(cfg)},
        "services": _services(), "folder": str(state.home), "pro_until": _pro_until(state),
    }


def setup(state: State) -> dict[str, Any]:
    """Where the setup stands, so a reload picks it up."""
    run = state.setup
    return {
        "file": run.file_name, "found": run.found, "running": run.running, "stage": run.stage,
        "error": run.error, "notes": run.notes, "done": run.done, "services": _services(),
        "ai_ok": _ai_ok(state.engine.config), "ready": state.engine.ready,
    }
