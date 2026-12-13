"""A pretend cv-flow for tests and screenshots: invented person, invented companies, no network.

Run it with ``python -m tests.ui.demo --port 8431`` (add ``--ready`` to skip the setup wizard).
The password is ``demo-password``.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from cvflow.discovery import DropRecord
from cvflow.plan import FREE, Limits, Usage
from cvflow.runs import DiscoverOutcome, OnboardOutcome
from cvflow.storage import Application, ApplicationStore

PASSWORD = "demo-password"  # noqa: S105
GOOD_KEY = "demo-key-123"

PERSONA = {"name": "Asha Menon", "role": "Data analyst", "years": 2, "city": "Bengaluru"}

_FLAGS = {
    "lantern": [{"kind": "no_salary", "level": "info",
                 "text": "The post does not say what it pays."}],
    "cobalt": [{"kind": "reposted", "level": "warn",
                "text": "This post has been listed for more than a month."}],
    "quick": [{"kind": "scam_fee", "level": "danger",
               "text": "Asks you to pay a fee before you start. Real employers do not."}],
}

# (id, company, role, lpa, fit, reason, concerns, days ago, location)
_JOBS = [
    ("lantern", "Lantern Analytics", "Junior data analyst", None, 88,
     "SQL, dashboards and stakeholder reporting match your last two roles.",
     ["PAY_UNKNOWN"], 2, "Bengaluru"),
    ("brightpath", "Brightpath Health", "Business intelligence analyst", 12, 84,
     "Your Power BI and Python work lines up with their reporting team.", [], 1, "Remote"),
    ("cobalt", "Cobalt Payments", "Data analyst, risk", 14, 79,
     "Risk reporting in SQL is close to what you did at your first job.",
     ["SENIORITY_BORDERLINE"], 6, "Bengaluru"),
    ("marigold", "Marigold Labs", "Analytics engineer", 16, 72,
     "Strong overlap in SQL and dbt. They also want Airflow, which is new for you.",
     ["STACK_MISMATCH"], 3, "Hyderabad"),
    ("fernhill", "Fernhill Logistics", "Operations analyst", 9, 66,
     "Spreadsheet modelling and reporting fit, but the work is more operations than data.",
     ["ROLE_ADJACENT"], 4, "Kolkata"),
    ("tidewater", "Tidewater Foods", "Reporting analyst", None, 61,
     "A reporting role with Excel and SQL. The post is short on detail.",
     ["PAY_UNKNOWN", "YOE_UNKNOWN"], 5, "Remote"),
    ("quick", "Quick Hire Services", "Data entry and analysis", None, 38,
     "Light analysis work.", ["PAY_UNKNOWN"], 1, "Remote"),
]

_POST = (
    "About the role\nWe are growing our analytics team and looking for someone who enjoys "
    "turning messy data into clear answers.\n\nWhat you will do\n"
    "Build and maintain weekly dashboards for the business teams.\n"
    "Write SQL to answer questions from product and finance.\n"
    "Check data quality and explain what you find in plain words.\n\n"
    "What we look for\n1 to 3 years of experience in an analyst role.\n"
    "Comfortable with SQL and a dashboard tool.\nClear written communication.\n\n"
    "How to apply\nUse the link on this page. We reply to every application."
)


def tiny_pdf(title: str) -> bytes:
    """A one-page PDF with a title, valid enough for any viewer."""
    text = title.replace("(", " ").replace(")", " ")
    stream = f"BT /F1 20 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


@dataclasses.dataclass(frozen=True)
class DemoApplication(Application):
    flags: str = ""
    location: str = ""


class DemoStore(ApplicationStore):
    """The real store, plus the flags and places the demo wants to show."""

    def _row_to_app(self, row: Any) -> Application:
        base = super()._row_to_app(row)
        extra = next((j for j in _JOBS if row["job_id"] == f"demo-{j[0]}"), None)
        return DemoApplication(
            **dataclasses.asdict(base),
            flags=json.dumps(_FLAGS.get(extra[0], [])) if extra else "",
            location=extra[8] if extra else "",
        )


class DemoOnboard:
    def __init__(self, root: Path, pause: float) -> None:
        self.root, self.pause = root, pause

    def run_auto(self, files: list[Path], facts: dict[str, str], force: bool,
                 notify: Callable[[str], None] | None = None) -> OnboardOutcome:
        say = notify or (lambda _m: None)
        for line in ("reading resume...", "generating candidate profile...", "applying...",
                     "compiling resume..."):
            say(line)
            time.sleep(self.pause)
        (self.root / "profile").mkdir(exist_ok=True)
        (self.root / "profile" / "ok").write_text("ok", encoding="utf-8")
        pdf = self.root / "data" / "resumes" / "onboarding.pdf"
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(tiny_pdf(f"{PERSONA['name']} - {PERSONA['role']}"))
        return OnboardOutcome(
            ["Onboarding complete - please review.",
             "Review notes:",
             "- Your dates for the second job overlap with the first. Check them.",
             "- A phone number is missing. Add it if you want it on the résumé.",
             "- The 40% figure under Projects is not in your file. Confirm it is real.",
             "Resume compiled successfully (attempt 1)."], pdf, False, True)


class DemoEngine:
    """Looks like ``cvflow.engine.Engine`` to the app."""

    def __init__(self, config: Any, limits: Limits, pause: float) -> None:
        self.config, self.limits, self.pause = config, limits, pause
        self.root = Path(config.storage.db_path).parent.parent
        self.store = DemoStore(config.storage.db_path)
        self.usage = Usage(self.store, limits)
        self.onboard = DemoOnboard(self.root, pause)
        self.runs = 0

    @property
    def ready(self) -> bool:
        return (self.root / "profile" / "ok").exists()

    def seed(self, *, tailored: str | None = None) -> list[str]:
        now = datetime.now(UTC)
        ids = []
        for key, company, role, lpa, fit, reason, concerns, days, _loc in _JOBS:
            jid = f"demo-{key}"
            ids.append(jid)
            if self.store.exists(jid):
                continue
            posted = (now - timedelta(days=days)).date().isoformat()
            self.store.add(jid, company, role, f"https://jobs.example.org/{key}",
                           date_posted=posted, date_posted_parsed=posted)
            self.store.set_discovery_meta(
                jid, benchmark=fit, fit_score=fit, fit_reason=reason, concerns=concerns,
                cohort="M" if lpa else "N", ctc_lpa=lpa)
            self.store.set_jd_text(jid, _POST)
        self.store.set_digest_slots(ids)
        if tailored:
            self.tailor(f"demo-{tailored}", count=False)
        return ids

    def discover(self, progress: Callable[[str], None] | None = None,
                 on_message: Callable[[str], None] | None = None) -> DiscoverOutcome:
        say = progress or (lambda _m: None)
        self.usage.check("run")
        say("📡 Scraped 312 raw postings in 5s")
        time.sleep(self.pause)
        say("🧹 41 candidates after prefilter + dedup (from 120 unique postings)")
        time.sleep(self.pause)
        say("🧪 Distilled 38/41 JDs in 30s")
        time.sleep(self.pause)
        say("📊 Cohorts: 💰4 stated-pay · 📋3 no-pay")
        time.sleep(self.pause)
        ids = self.seed()
        self.usage.record("run")
        dropped = [
            DropRecord("red flag", "Typing work from home @ Easy Cash Co",
                       "asks for a registration fee"),
            DropRecord("low pay", "Clerk @ Greenfield Stores", "3.0 LPA < 6"),
            DropRecord("low pay", "Data intern @ Oakridge Mills", "2.4 LPA < 6"),
            DropRecord("wrong stack", "Spark engineer @ Redwood Data", "missing spark, scala"),
            DropRecord("too senior", "Lead analyst @ Summit Bank", "seniority lead"),
        ]
        return DiscoverOutcome("", ids, 0, [], dropped)

    def tailor(self, job_id: str, count: bool = True) -> dict[str, str]:
        if count:
            self.usage.check("tailor")
            time.sleep(self.pause)
        app = self.store.get(job_id)
        assert app is not None
        pdf = self.root / "data" / "resumes" / f"tailored-{job_id}.pdf"
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(tiny_pdf(f"{PERSONA['name']} for {app.company}"))
        self.store.set_tailored(job_id, str(pdf))
        if count:
            self.usage.record("tailor")
        return {
            "job_id": job_id, "company": app.company, "role": app.role, "pdf_path": str(pdf),
            "diff": "Moved your SQL dashboard project to the top. 🔝\n"
                    "Reworded 3 bullets to use the post's words.\nKept every number as it was.",
            "unchanged": "",
        }


def make_build(pause: float, ready: bool) -> Callable[..., DemoEngine]:
    def build(config: Any, path: str = "config.yaml", *, limits: Limits = FREE) -> DemoEngine:
        eng = DemoEngine(config, limits, pause)
        if ready and not (eng.root / "profile" / "ok").exists():
            (eng.root / "profile").mkdir(exist_ok=True)
            (eng.root / "profile" / "ok").write_text("ok", encoding="utf-8")
            (eng.root / "data" / "resumes").mkdir(parents=True, exist_ok=True)
            (eng.root / "data" / "resumes" / "onboarding.pdf").write_bytes(
                tiny_pdf(f"{PERSONA['name']} - {PERSONA['role']}"))
            eng.seed(tailored="brightpath")
        return eng
    return build


def fake_test_key(preset: Any, key: str, **_kw: Any) -> str | None:
    time.sleep(0.4)
    if preset.needs_key and key != GOOD_KEY:
        return "That key was not accepted. Check that you copied all of it."
    return None


def run(port: int, home: str | None, ready: bool, pause: float) -> None:
    import uvicorn

    from cvflow.settings import preference_changes, update_config
    from cvflow.ui import main as ui

    os.environ["CVFLOW_HOME"] = home or tempfile.mkdtemp(prefix="cvflow-demo-")
    state = ui.make_state(web=True, build=make_build(pause, ready), test_key=fake_test_key)
    assert state.auth is not None
    state.auth.set_password(PASSWORD)
    if ready:
        update_config(state.config_path, preference_changes(
            years=2, min_lpa=6, target_lpa=12, locations=["Bengaluru", "Remote", "India"],
            search_terms=["Data analyst", "Business analyst"]))
        state.reload()
        state.prefs.set(daily=False)
        now = datetime.now().replace(hour=14, minute=5, second=0, microsecond=0)
        (state.home / "last_run.json").write_text(json.dumps({
            "at": now.isoformat(timespec="seconds"), "checked": 312, "filtered": 5,
            "notices": [], "error": None,
            "dropped": [list(d) for d in (
                ("red flag", "Typing work from home @ Easy Cash Co", "asks for a registration fee"),
                ("low pay", "Clerk @ Greenfield Stores", "3.0 LPA < 6"),
                ("low pay", "Data intern @ Oakridge Mills", "2.4 LPA < 6"),
                ("wrong stack", "Spark engineer @ Redwood Data", "missing spark, scala"),
                ("too senior", "Lead analyst @ Summit Bank", "seniority lead"))],
        }), encoding="utf-8")
    print(f"demo ready at http://127.0.0.1:{port}  password: {PASSWORD}  home: {state.home}",
          flush=True)
    uvicorn.run(ui.asgi_app(state), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8431)
    ap.add_argument("--home")
    ap.add_argument("--ready", action="store_true", help="skip the setup wizard")
    ap.add_argument("--pause", type=float, default=0.8, help="seconds each fake step takes")
    ns = ap.parse_args()
    run(ns.port, ns.home, ns.ready, ns.pause)
