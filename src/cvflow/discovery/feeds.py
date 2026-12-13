"""Job feeds: company career boards and open remote boards, read through their public JSON APIs.

``search_feeds`` is called once per run with every search term and location, so each company
board is fetched once. Jobs are matched on the title, kept when they are in India, in one of the
user's locations, or remote and open to India, and returned as rows for ``normalize_rows``.

Terms of the open boards: Remotive, Remote OK and Himalayas ask for a link back and a mention of
the source. Every row carries the board's own URL and ``site`` name for that reason; show both.
"""

from __future__ import annotations

import html
import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import lru_cache, partial
from importlib import resources
from itertools import zip_longest
from typing import Any
from urllib.parse import quote, urlparse

import requests
import yaml

__all__ = ["search_feeds", "still_open", "load_companies", "FeedError", "COMPANY_SYSTEMS"]

logger = logging.getLogger("cvflow.discovery.feeds")

USER_AGENT = "cv-flow (+https://github.com/satwikbasu/cv-flow)"
COMPANY_SYSTEMS = ("greenhouse", "lever", "ashby", "smartrecruiters", "workable", "recruitee")
MAX_WORKERS = 6
COMPANY_MAX_AGE_DAYS = 45   # company boards keep old posts live, so they get a wider window
OPEN_MIN_AGE_DAYS = 14
PER_COMPANY_PER_TERM = 5
DETAILS_PER_COMPANY = 8


class FeedError(Exception):
    """Every feed failed."""


class FeedHTTPError(Exception):
    def __init__(self, status: int, url: str) -> None:
        super().__init__(f"HTTP {status} for {url}")
        self.status = status


def _get_json(url: str, timeout: float = 20) -> Any:
    resp = requests.get(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}, timeout=timeout
    )
    if resp.status_code >= 400:
        raise FeedHTTPError(resp.status_code, url)
    return resp.json()


Get = Callable[[str], Any]


@lru_cache(maxsize=1)
def load_companies() -> list[dict[str, str]]:
    text = resources.files("cvflow.discovery").joinpath("companies.yaml").read_text("utf-8")
    return [c for c in yaml.safe_load(text) or [] if c.get("system") in COMPANY_SYSTEMS]


# ----------------------------------------------------------------------------- text helpers

_BLOCK_RE = re.compile(r"</?(?:p|div|br|li|ul|ol|h[1-6]|tr)\b[^>]*>", re.I)
_TAG_RE = re.compile(r"<[^>]+>")


def _text(raw: Any) -> str:
    """HTML (possibly entity-escaped, as Greenhouse sends it) to plain text."""
    s = html.unescape(str(raw or ""))
    s = _TAG_RE.sub("", _BLOCK_RE.sub("\n", s))
    s = html.unescape(s)
    return re.sub(r"[ \t\xa0]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


def _iso(value: Any) -> str:
    """Epoch seconds or milliseconds, or an ISO-ish string, to ``YYYY-MM-DD`` ('' if unknown)."""
    if value in (None, ""):
        return ""
    try:
        n = float(value)
        return datetime.fromtimestamp(n / 1000 if n > 1e11 else n, UTC).date().isoformat()
    except (TypeError, ValueError):
        m = re.match(r"\d{4}-\d{2}-\d{2}", str(value))
        return m.group(0) if m else ""


# ----------------------------------------------------------------------------- location rules

_INDIA = (
    "india|bengaluru|bangalore|mumbai|navi mumbai|delhi|gurgaon|gurugram|noida|hyderabad|pune|"
    "chennai|kolkata|ahmedabad|jaipur|kochi|cochin|chandigarh|indore|coimbatore|thiruvananthapuram|"
    "trivandrum|lucknow|nagpur|bhubaneswar|vadodara|mysuru|mysore|surat|visakhapatnam|mohali|"
    "faridabad|ghaziabad|greater noida|nashik|bhopal|patna|ranchi|guwahati|mangaluru"
)
_INDIA_RE = re.compile(rf"\b(?:{_INDIA})\b", re.I)
# What may be left of a remote location once the filler words are removed.
_OPEN_RE = re.compile(
    r"\b(?:worldwide|world wide|anywhere|global|globally|apac|asia|asia pacific|any location|"
    r"international)\b",
    re.I,
)
_FILLER_RE = re.compile(
    r"\b(?:remote|hybrid|work from home|wfh|fully|flexible|virtual|home[- ]?based|distributed|"
    r"or|and|only|based|first|friendly|location|work|from|home|office|onsite|on-site|"
    r"open|to|candidates|applicants)\b|[^\w]+",
    re.I,
)


def _location_ok(places: list[str], remote: bool, wanted: list[str]) -> str | None:
    """The location text to show if the job is wanted, else ``None``."""
    for place in places:
        low = place.lower()
        if _INDIA_RE.search(place) or any(re.search(rf"\b{re.escape(w)}\b", low) for w in wanted):
            return place
    # Remote: bare "Remote" is open to everyone; "Remote - Germany" is not.
    for place in places or [""]:
        is_remote = remote or "remote" in place.lower()
        if not is_remote:
            continue
        rest = _FILLER_RE.sub(" ", place).strip()
        if not rest or _OPEN_RE.search(place):
            return place or "Remote"
    return None


def _wanted_places(locations: list[str]) -> list[str]:
    return [loc.lower() for loc in locations if loc.strip() and loc.lower() not in ("remote",)]


# ----------------------------------------------------------------------------- term matching


_MAKERS = ("developer", "engineer", "programmer")


def _term_matcher(term: str) -> Callable[[str], bool]:
    tokens = re.findall(r"[a-z0-9+#]+", term.lower())
    if len(tokens) > 1:  # "backend developer" and "backend engineer" are the same job
        tokens = ["|".join(_MAKERS) if t in _MAKERS else re.escape(t) for t in tokens]
    else:
        tokens = [re.escape(t) for t in tokens]
    regs = [re.compile(rf"(?<![a-z0-9])(?:{t})(?:s|es|ing)?(?![a-z0-9])") for t in tokens]
    return lambda title: bool(regs) and all(r.search(title.lower()) for r in regs)


# ----------------------------------------------------------------------------- company systems
# Each lister returns plain dicts: id, title, places, remote, url, date, description (or None
# when a second request is needed, see _DETAIL), extra.


def _greenhouse(slug: str, get: Get) -> list[dict[str, Any]]:
    data = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    return [
        {"id": str(j["id"]), "title": j.get("title", ""),
         "places": [(j.get("location") or {}).get("name") or ""], "remote": False,
         "url": f"https://boards.greenhouse.io/{slug}/jobs/{j['id']}",
         "date": _iso(j.get("first_published") or j.get("updated_at")), "description": None}
        for j in data.get("jobs", [])
    ]


def _greenhouse_detail(slug: str, job: dict[str, Any], get: Get) -> str:
    return _text(get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{job['id']}")
                 .get("content"))


def _lever(slug: str, get: Get) -> list[dict[str, Any]]:
    out = []
    for j in get(f"https://api.lever.co/v0/postings/{slug}?mode=json"):
        cats = j.get("categories") or {}
        places = cats.get("allLocations") or [cats.get("location") or ""]
        desc = j.get("descriptionPlain") or _text(j.get("description"))
        out.append({
            "id": j["id"], "title": j.get("text", ""), "places": places,
            "remote": j.get("workplaceType") == "remote", "url": j.get("hostedUrl", ""),
            "date": _iso(j.get("createdAt")),
            "description": f"{desc}\n{j.get('additionalPlain') or ''}".strip(),
        })
    return out


def _ashby(slug: str, get: Get) -> list[dict[str, Any]]:
    out = []
    for j in get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}").get("jobs", []):
        if j.get("isListed") is False:
            continue
        places = [j.get("location") or "",
                  *[s.get("location") or "" for s in j.get("secondaryLocations") or []]]
        out.append({
            "id": j["id"], "title": j.get("title", ""), "places": places,
            "remote": bool(j.get("isRemote")) or j.get("workplaceType") == "Remote",
            "url": j.get("jobUrl", ""), "date": _iso(j.get("publishedAt")),
            "description": j.get("descriptionPlain") or _text(j.get("descriptionHtml")),
        })
    return out


def _smartrecruiters(slug: str, get: Get) -> list[dict[str, Any]]:
    # shortcut: India postings only (country=in), so remote jobs listed under another country
    # are not seen; widen if a company turns out to hire remotely from elsewhere.
    out: list[dict[str, Any]] = []
    for offset in range(0, 300, 100):
        page = get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
                   f"?limit=100&offset={offset}&country=in")
        for j in page.get("content", []):
            loc = j.get("location") or {}
            out.append({
                "id": j["id"], "title": j.get("name", ""),
                "places": [loc.get("fullLocation") or loc.get("city") or "India"],
                "remote": bool(loc.get("remote")),
                "url": f"https://jobs.smartrecruiters.com/{slug}/{j['id']}",
                "date": _iso(j.get("releasedDate")), "description": None,
            })
        if offset + 100 >= page.get("totalFound", 0):
            break
    return out


def _smartrecruiters_detail(slug: str, job: dict[str, Any], get: Get) -> str:
    sections = get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{job['id']}"
                   ).get("jobAd", {}).get("sections", {})
    return "\n".join(_text(s.get("text")) for s in sections.values() if isinstance(s, dict))


def _workable(slug: str, get: Get) -> list[dict[str, Any]]:
    out = []
    for j in get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true"
                 ).get("jobs", []):
        places = [", ".join(p for p in (loc.get("city"), loc.get("country")) if p)
                  for loc in j.get("locations") or []] or [j.get("country") or ""]
        out.append({
            "id": f"{slug}-{j['shortcode']}", "title": j.get("title", ""), "places": places,
            "remote": bool(j.get("telecommuting")),
            "url": f"https://apply.workable.com/{slug}/j/{j['shortcode']}/",
            "date": _iso(j.get("published_on") or j.get("created_at")),
            "description": _text(j.get("description")),
        })
    return out


def _recruitee(slug: str, get: Get) -> list[dict[str, Any]]:
    out = []
    for j in get(f"https://{slug}.recruitee.com/api/offers/").get("offers", []):
        places = [", ".join(p for p in (loc.get("city"), loc.get("country")) if p)
                  for loc in j.get("locations") or []] or [j.get("location") or ""]
        out.append({
            "id": f"{slug}-{j['id']}", "title": j.get("title", ""), "places": places,
            "remote": bool(j.get("remote")),
            "url": f"https://{slug}.recruitee.com/o/{j['slug']}",
            "date": _iso(j.get("published_at") or j.get("created_at")),
            "description": _text(f"{j.get('description') or ''}\n{j.get('requirements') or ''}"),
        })
    return out


_LIST: dict[str, Callable[[str, Get], list[dict[str, Any]]]] = {
    "greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby,
    "smartrecruiters": _smartrecruiters, "workable": _workable, "recruitee": _recruitee,
}
_DETAIL: dict[str, Callable[[str, dict[str, Any], Get], str]] = {
    "greenhouse": _greenhouse_detail, "smartrecruiters": _smartrecruiters_detail,
}


def _company_jobs(
    company: dict[str, str], wanted: list[str], matchers: list[Callable[[str], bool]],
    oldest: str, get: Get,
) -> list[dict[str, Any]]:
    system, slug = company["system"], company["slug"]
    keep = []
    for job in _LIST[system](slug, get):
        if job["date"] and job["date"] < oldest:
            continue
        if not any(m(job["title"]) for m in matchers):
            continue
        place = _location_ok(job["places"], job["remote"], wanted)
        if place is None:
            continue
        job.update(site=system, company=company["name"], location=place)
        keep.append(job)
    keep = sorted(keep, key=lambda j: j["date"], reverse=True)[:DETAILS_PER_COMPANY]
    for job in keep:
        if job["description"] is None:
            try:
                job["description"] = _DETAIL[system](slug, job, get)
            except Exception as exc:  # noqa: BLE001 (a missing description must not lose the job)
                logger.info("no description for %s:%s: %s", system, job["id"], exc)
                job["description"] = ""
    return keep


# ----------------------------------------------------------------------------- open boards


def _remotive(get: Get, terms: list[str]) -> list[dict[str, Any]]:
    del terms  # the public feed ignores search and returns only its newest jobs
    return [
        {"site": "remotive", "id": str(j["id"]), "title": j.get("title", ""),
         "company": j.get("company_name", ""),
         "places": [j.get("candidate_required_location") or ""],
         "remote": True, "url": j.get("url", ""), "date": _iso(j.get("publication_date")),
         "description": _text(j.get("description")), "job_type": j.get("job_type")}
        for j in get("https://remotive.com/api/remote-jobs").get("jobs", [])
    ]


def _remoteok(get: Get, terms: list[str]) -> list[dict[str, Any]]:
    del terms
    return [
        {"site": "remoteok", "id": str(j["id"]), "title": j.get("position", ""),
         "company": j.get("company", ""), "places": [j.get("location") or ""], "remote": True,
         "url": j.get("url", ""), "date": _iso(j.get("date")),
         "description": _text(j.get("description"))}
        for j in get("https://remoteok.com/api")[1:] if isinstance(j, dict) and j.get("id")
    ]


def _himalayas(get: Get, terms: list[str]) -> list[dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for term in terms:
        data = get(f"https://himalayas.app/jobs/api/search?q={quote(term)}&country=IN")
        for j in data.get("jobs", []):
            link = j.get("applicationLink") or j.get("guid") or ""
            yearly = j.get("salaryPeriod") == "annual"
            out[j.get("guid") or link] = {
                "site": "himalayas", "id": j.get("guid") or link, "title": j.get("title", ""),
                "company": j.get("companyName", ""),
                "places": [", ".join(j.get("locationRestrictions") or [])], "remote": True,
                "url": link, "date": _iso(j.get("pubDate")),
                "description": _text(j.get("description")),
                "min_amount": j.get("minSalary") if yearly else None,
                "max_amount": j.get("maxSalary") if yearly else None,
                "currency": j.get("currency") if yearly else None,
                "job_type": j.get("employmentType"),
            }
    return list(out.values())


_OPEN_BOARDS: dict[str, Callable[[Get, list[str]], list[dict[str, Any]]]] = {
    "remotive": _remotive, "remoteok": _remoteok, "himalayas": _himalayas,
}


def _open_jobs(
    name: str, wanted: list[str], matchers: list[Callable[[str], bool]], terms: list[str],
    oldest: str, get: Get,
) -> list[dict[str, Any]]:
    keep = []
    for job in _OPEN_BOARDS[name](get, terms):
        if job["date"] and job["date"] < oldest:
            continue
        if not any(m(job["title"]) for m in matchers):
            continue
        place = _location_ok(job["places"], job["remote"], wanted)
        if place is None:
            continue
        job["location"] = place
        keep.append(job)
    return keep


# ----------------------------------------------------------------------------- the search


def search_feeds(
    *, search_terms: list[str], locations: list[str], results_wanted: int, hours_old: int,
    companies: list[dict[str, str]] | None = None, get: Get = _get_json,
    on_error: Callable[[str, Exception], None] | None = None,
) -> list[dict[str, Any]]:
    """One pass over every company board and open board. Raises ``FeedError`` only when every
    source failed; ``on_error(source, exc)`` hears about each single failure."""
    if companies is None:
        companies = load_companies()
    terms = [t for t in search_terms if t.strip()]
    matchers = [_term_matcher(t) for t in terms]
    wanted = _wanted_places(locations)
    today = datetime.now(UTC).date()
    days = hours_old // 24
    company_oldest = (today - timedelta(days=max(COMPANY_MAX_AGE_DAYS, days))).isoformat()
    open_oldest = (today - timedelta(days=max(OPEN_MIN_AGE_DAYS, days))).isoformat()

    jobs: list[tuple[str, Callable[[], list[dict[str, Any]]]]] = [
        (f"{c['system']}:{c['slug']}",
         partial(_company_jobs, c, wanted, matchers, company_oldest, get))
        for c in companies
    ] + [
        (name, partial(_open_jobs, name, wanted, matchers, terms, open_oldest, get))
        for name in _OPEN_BOARDS
    ]
    found: list[dict[str, Any]] = []
    failed = 0
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        for source, fut in [(name, pool.submit(fn)) for name, fn in jobs]:
            try:
                found.extend(fut.result())
            except Exception as exc:  # noqa: BLE001 (one source never stops the rest)
                failed += 1
                logger.warning("feed %s failed: %s", source, exc)
                if on_error:
                    on_error(source, exc)
    if jobs and failed == len(jobs):
        raise FeedError("every job source failed")

    # Newest first per term, a few per company so one big board cannot fill the list.
    chosen: dict[tuple[str, str], dict[str, Any]] = {}
    per_term: list[list[dict[str, Any]]] = []
    for matcher in matchers:
        per_term.append([])
        per_company: dict[str, int] = {}
        hits = sorted((j for j in found if matcher(j["title"])), key=lambda j: j["date"],
                      reverse=True)
        taken = 0
        for j in hits:
            if taken >= results_wanted:
                break
            key = (j["site"], str(j["id"]))
            if key in chosen:
                continue
            if per_company.get(j["company"], 0) >= PER_COMPANY_PER_TERM:
                continue
            per_company[j["company"]] = per_company.get(j["company"], 0) + 1
            chosen[key] = j
            per_term[-1].append(j)
            taken += 1
    return [
        {"id": j["id"], "site": j["site"], "title": j["title"],
         "company": j["company"], "location": j["location"], "description": j["description"],
         "job_url": j["url"], "date_posted": j["date"], "min_amount": j.get("min_amount"),
         "max_amount": j.get("max_amount"), "currency": j.get("currency"),
         "job_type": j.get("job_type")}
        # One from each term in turn, so a small reading cap downstream covers every term.
        for row in zip_longest(*per_term) for j in row if j is not None
    ]


# ----------------------------------------------------------------------------- still_open


def still_open(url: str, get: Get = _get_json) -> bool | None:
    """True if a company-system job page is still live, False if it is gone, None if unknown."""
    u = urlparse(url)
    parts = [p for p in u.path.split("/") if p]
    host = (u.hostname or "").lower()
    try:
        if host in ("boards.greenhouse.io", "job-boards.greenhouse.io") and len(parts) >= 3:
            get(f"https://boards-api.greenhouse.io/v1/boards/{parts[0]}/jobs/{parts[2]}")
        elif host == "jobs.lever.co" and len(parts) >= 2:
            get(f"https://api.lever.co/v0/postings/{parts[0]}/{parts[1]}")
        elif host == "jobs.ashbyhq.com" and len(parts) >= 2:
            board = get(f"https://api.ashbyhq.com/posting-api/job-board/{parts[0]}")
            return any(j.get("id") == parts[1] for j in board.get("jobs", []))
        elif host == "jobs.smartrecruiters.com" and len(parts) >= 2:
            get(f"https://api.smartrecruiters.com/v1/companies/{parts[0]}/postings/"
                f"{parts[1].split('-')[0]}")
        elif host == "apply.workable.com" and len(parts) >= 3 and parts[1] == "j":
            get(f"https://apply.workable.com/api/v2/accounts/{parts[0]}/jobs/{parts[2]}")
        elif host.endswith(".recruitee.com") and len(parts) >= 2 and parts[0] == "o":
            get(f"https://{host}/api/offers/{parts[1]}")
        else:
            return None
        return True
    except FeedHTTPError as exc:
        return False if exc.status in (404, 410) else None
    except Exception:  # noqa: BLE001
        return None

