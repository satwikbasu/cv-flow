"""A pretend cv-flow for tests and screenshots: invented person, invented companies, no network.

Run it with ``python -m tests.ui.demo --port 8431`` (add ``--ready`` to skip the setup wizard).
The password is ``demo-password``.
"""

from __future__ import annotations

import argparse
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
from cvflow.storage import ApplicationStore

PASSWORD = "demo-password"  # noqa: S105
GOOD_KEY = "demo-key-123"

PERSONA = {"name": "Asha Menon", "role": "Data analyst", "years": 2, "city": "Bengaluru"}

_FLAGS = {
    "lantern": [{"kind": "no_salary", "level": "info",
                 "text": "No salary is stated."}],
    "cobalt": [{"kind": "reposted", "level": "warn",
                "text": "The same job was first seen on 2 November."}],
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


_HEAD = (r"\begin{center}\textbf{\Huge Asha Menon} \\ \vspace{1pt} "
         r"asha@example.com $|$ Bengaluru, India\end{center}")
_WORK = r"""\section{Experience}
\resumeSubHeadingListStart
\resumeSubheading{Data analyst}{2024 -- Present}{Northwind Traders}{Bengaluru}
\resumeItemListStart
\resumeItem{Wrote SQL reports that teams used to plan each week}
\resumeItem{Built dashboards for sales and operations leads}
\resumeItemListEnd
\resumeSubheading{Junior analyst}{2023 -- 2024}{Contoso Foods}{Kochi}
\resumeItemListStart
\resumeItem{Shared monthly findings with managers and their teams}
\resumeItemListEnd
\resumeSubHeadingListEnd
"""
_REST = r"""\section{Skills}
\textbf{Data}: SQL, Excel, Power BI, Python \\ \textbf{Working with people}: Stakeholder reporting
\section{Education}
\resumeSubheading{B.Sc. Statistics}{2020 -- 2023}{Example College}{Kochi}
"""
REWORDED = {
    "Wrote SQL reports that teams used to plan each week":
        "Wrote the SQL behind the weekly planning reports business teams relied on",
    "Built dashboards for sales and operations leads":
        "Built and looked after business intelligence dashboards for sales and operations leads",
}
SKILLS = ["sql", "excel", "power bi", "python", "dashboards", "stakeholder reporting"]
_ASKED = {
    "lantern": ["sql", "dashboards", "stakeholder reporting"], "brightpath": ["sql", "power bi"],
    "cobalt": ["sql", "stakeholder reporting"], "marigold": ["sql", "dbt", "airflow"],
    "fernhill": ["excel", "dashboards"],
}


def write_resume(root: Path) -> None:
    """A small profile and master résumé, in the shape the real setup writes them."""
    template = (root / "resume.template" / "master.tex").read_text(encoding="utf-8")
    (root / "resume" / "sections").mkdir(parents=True, exist_ok=True)
    (root / "resume" / "sections" / "experience.tex").write_text(_WORK, encoding="utf-8")
    (root / "resume" / "sections" / "rest.tex").write_text(_REST, encoding="utf-8")
    (root / "resume" / "master.tex").write_text(
        template.replace("%__HEADING__", _HEAD).replace(
            "%__SECTIONS__", "\\input{sections/experience.tex}\n\\input{sections/rest.tex}"),
        encoding="utf-8")
    (root / "profile").mkdir(exist_ok=True)
    (root / "profile" / "candidate_skills.yaml").write_text(
        json.dumps({"skills": SKILLS}), encoding="utf-8")
    (root / "profile" / "ok").write_text("ok", encoding="utf-8")


NOTES = ("Moved your SQL dashboard project to the top. 🔝\n"
         "Reworded 3 bullets to use the post's words.\nKept every number as it was.")


def job_id(key: str) -> str:
    """Like the real ids: the site, then the post. One job is from an open board."""
    return f"{'himalayas' if key == 'brightpath' else 'greenhouse'}:{key}"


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


DROPPED = [
    ("likely scam", "Typing work from home @ Easy Cash Co",
     "It asks you to pay a fee or deposit. Real employers do not."),
    ("low pay", "Clerk @ Greenfield Stores", "3.0 LPA < 6"),
    ("low pay", "Data intern @ Oakridge Mills", "2.4 LPA < 6"),
    ("wrong stack", "Spark engineer @ Redwood Data", "missing spark, scala"),
    ("too senior", "Lead analyst @ Summit Bank", "seniority_signal contains_any ['lead']"),
]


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
        write_resume(self.root)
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
        self.store = ApplicationStore(config.storage.db_path)
        self.usage = Usage(self.store, limits)
        self.onboard = DemoOnboard(self.root, pause)
        self.runs = 0

    @property
    def ready(self) -> bool:
        return (self.root / "profile" / "ok").exists()

    def seed(self, *, tailored: str | None = None) -> list[str]:
        now = datetime.now(UTC)
        ids = []
        for key, company, role, lpa, fit, reason, concerns, days, place in _JOBS:
            jid = job_id(key)
            ids.append(jid)
            if self.store.exists(jid):
                continue
            posted = (now - timedelta(days=days)).date().isoformat()
            self.store.add(jid, company, role, f"https://jobs.example.org/{key}",
                           date_posted=posted, date_posted_parsed=posted, location=place)
            self.store.set_discovery_meta(
                jid, benchmark=fit, fit_score=fit, fit_reason=reason, concerns=concerns,
                cohort="M" if lpa else "N", ctc_lpa=lpa,
                flags=json.dumps(_FLAGS.get(key, [])))
            self.store.set_jd_text(jid, _POST)
            self.store.save_crux(jid, json.dumps({"must_have_skills": _ASKED[key]}))
        self.store.set_digest_slots(ids)
        if tailored:
            self.tailor(job_id(tailored), count=False)
        return ids

    def discover(self, progress: Callable[[str], None] | None = None,
                 on_message: Callable[[str], None] | None = None,
                 on_event: Callable[[dict[str, Any]], None] | None = None) -> DiscoverOutcome:
        say = on_event or (lambda _e: None)
        self.usage.check("run")
        time.sleep(self.pause * 2)
        say({"kind": "in", "n": 46})
        dropped = [DropRecord(*d) for d in DROPPED]
        for d in dropped[1:3]:
            say({"kind": "out", "bucket": d.bucket, "label": d.label, "detail": d.detail})
            time.sleep(self.pause)
        rest = [dropped[0], *dropped[3:]]
        say({"kind": "total", "n": len(_JOBS) + len(rest)})
        for k in range(max(len(_JOBS), len(rest))):
            if k < len(_JOBS):
                _key, company, role, *_x, place = _JOBS[k]
                time.sleep(self.pause)
                say({"kind": "read", "title": role, "company": company})
                say({"kind": "pass", "title": role, "company": company, "place": place})
            if k < len(rest):
                d = rest[k]
                time.sleep(self.pause)
                say({"kind": "read", "title": d.label, "company": ""})
                say({"kind": "out", "bucket": d.bucket, "label": d.label, "detail": d.detail})
        say({"kind": "rank", "n": len(_JOBS)})
        time.sleep(self.pause * 2)
        ids = self.seed()
        self.usage.record("run")
        return DiscoverOutcome("", ids, 0, [], dropped)

    def tailor(self, job_id: str, count: bool = True) -> dict[str, str]:
        if count:
            self.usage.check("tailor")
            time.sleep(self.pause)
        app = self.store.get(job_id)
        assert app is not None
        name = f"tailored-{job_id.replace(':', '-')}.pdf"
        pdf = self.root / "data" / "resumes" / name
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(tiny_pdf(f"{PERSONA['name']} for {app.company}"))
        tex = (self.root / "resume" / "master.tex").read_text(encoding="utf-8")
        work = _WORK
        for old, new in REWORDED.items():
            work = work.replace(old, new)
        pdf.with_suffix(".tex").write_text(
            tex.replace("\\input{sections/experience.tex}", work), encoding="utf-8")
        self.store.set_tailored(job_id, str(pdf))
        if count:
            self.usage.record("tailor")
        return {
            "job_id": job_id, "company": app.company, "role": app.role, "pdf_path": str(pdf),
            "diff": NOTES, "reworded": json.dumps(REWORDED),
            "unchanged": "",
        }


def make_build(pause: float, ready: bool) -> Callable[..., DemoEngine]:
    def build(config: Any, path: str = "config.yaml", *, limits: Limits = FREE) -> DemoEngine:
        eng = DemoEngine(config, limits, pause)
        if ready and not (eng.root / "profile" / "ok").exists():
            write_resume(eng.root)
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
        state.save_diff(job_id("brightpath"), NOTES, json.dumps(REWORDED))
        now = datetime.now().replace(hour=14, minute=5, second=0, microsecond=0)
        (state.home / "last_run.json").write_text(json.dumps({
            "at": now.isoformat(timespec="seconds"), "checked": 46, "filtered": 5,
            "notices": [], "error": None,
            "dropped": [list(d) for d in DROPPED],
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
