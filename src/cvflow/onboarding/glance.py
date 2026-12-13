"""A first look at a résumé, done on this computer without an AI service.

It only reports what it can see in the text. Anything unclear is left empty for the person to
fill in, and every value is shown to them before it is used.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

__all__ = ["CITIES", "Glance", "glance", "role_ideas"]

CITIES: dict[str, tuple[str, ...]] = {
    "Bengaluru": ("bengaluru", "bangalore"),
    "Hyderabad": ("hyderabad", "secunderabad"),
    "Mumbai": ("mumbai", "navi mumbai", "thane"),
    "Pune": ("pune",),
    "Delhi NCR": ("delhi", "noida", "gurugram", "gurgaon", "ghaziabad", "faridabad"),
    "Chennai": ("chennai",),
    "Kolkata": ("kolkata", "calcutta", "howrah"),
    "Ahmedabad": ("ahmedabad", "gandhinagar"),
    "Jaipur": ("jaipur",),
    "Kochi": ("kochi", "cochin", "ernakulam"),
}

# How a skill is shown, and other ways people write it. Matched as whole words.
_SKILLS: dict[str, tuple[str, ...]] = {
    "Python": (), "Java": (), "JavaScript": (), "TypeScript": (), "C++": (), "C#": (),
    "Golang": (), "Rust": (), "PHP": (), "Ruby": (), "Kotlin": (), "Swift": (), "Scala": (),
    "SQL": (), "PostgreSQL": ("postgres",), "MySQL": (), "MongoDB": (), "Redis": (),
    "React": ("react.js", "reactjs"), "Angular": (), "Vue": ("vue.js",),
    "Node.js": ("nodejs", "node js"), "Django": (), "Flask": (), "FastAPI": (),
    "Spring Boot": (), ".NET": ("dotnet",), "Flutter": (), "Android": (), "HTML": (), "CSS": (),
    "AWS": ("amazon web services",), "Azure": (), "GCP": ("google cloud",), "Docker": (),
    "Kubernetes": ("k8s",), "Terraform": (), "Ansible": (), "Jenkins": (), "Linux": (),
    "Git": (), "Kafka": (), "Airflow": (), "Spark": (), "dbt": (), "Snowflake": (),
    "Power BI": ("powerbi",), "Tableau": (), "Looker": (), "Excel": (),
    "Machine learning": (), "Deep learning": (), "TensorFlow": (), "PyTorch": (), "NLP": (),
    "Pandas": (), "Statistics": (), "Figma": (), "Photoshop": (), "Illustrator": (),
    "AutoCAD": (), "SolidWorks": (), "MATLAB": (), "SAP": (), "Salesforce": (), "HubSpot": (),
    "Tally": (), "GST": (), "Accounting": (), "Auditing": (), "Taxation": (), "Payroll": (),
    "Recruitment": ("recruiting", "talent acquisition"), "Onboarding": (),
    "Employee relations": (), "SEO": (), "Google Ads": (), "Google Analytics": (),
    "Content writing": (), "Copywriting": (), "Social media": (), "Email marketing": (),
    "Customer support": ("customer service",), "Sales": (), "Negotiation": (), "CRM": (),
    "Project management": (), "Agile": ("scrum",), "Jira": (), "Operations": (), "Logistics": (),
    "Procurement": (), "Supply chain": (), "Teaching": (), "Curriculum": (),
    "Patient care": (), "ICU": (), "Triage": (), "First aid": (), "BLS": (), "Research": (),
}

# A title in the text, and the close titles people also search for.
_ROLES: dict[str, tuple[str, ...]] = {
    "Data analyst": ("Business analyst", "Business intelligence analyst"),
    "Business analyst": ("Data analyst", "Product analyst"),
    "Data scientist": ("Machine learning engineer", "Data analyst"),
    "Data engineer": ("Analytics engineer", "Backend developer"),
    "Machine learning engineer": ("Data scientist", "AI engineer"),
    "Software engineer": ("Backend developer", "Full stack developer"),
    "Software developer": ("Software engineer", "Full stack developer"),
    "Backend developer": ("Software engineer", "Full stack developer"),
    "Frontend developer": ("Full stack developer", "UI developer"),
    "Full stack developer": ("Software engineer", "Frontend developer"),
    "Android developer": ("Mobile developer", "Software engineer"),
    "DevOps engineer": ("Site reliability engineer", "Cloud engineer"),
    "Site reliability engineer": ("DevOps engineer", "Platform engineer"),
    "QA engineer": ("Test engineer", "Automation tester"),
    "Product manager": ("Product analyst", "Project manager"),
    "Project manager": ("Programme manager", "Operations manager"),
    "UI/UX designer": ("Product designer", "Graphic designer"),
    "Graphic designer": ("UI/UX designer", "Visual designer"),
    "Digital marketing executive": ("SEO executive", "Social media executive"),
    "Marketing executive": ("Digital marketing executive", "Content writer"),
    "Marketing manager": ("Brand manager", "Digital marketing manager"),
    "Content writer": ("Copywriter", "Content marketing executive"),
    "Sales executive": ("Business development executive", "Account manager"),
    "Business development executive": ("Sales executive", "Inside sales executive"),
    "Customer support executive": ("Customer success executive", "Operations executive"),
    "HR executive": ("Recruiter", "HR generalist"),
    "HR manager": ("HR business partner", "Talent acquisition manager"),
    "Recruiter": ("HR executive", "Talent acquisition executive"),
    "Accountant": ("Accounts executive", "Finance executive"),
    "Financial analyst": ("Finance executive", "Business analyst"),
    "Operations executive": ("Operations analyst", "Supply chain executive"),
    "Operations manager": ("Project manager", "Supply chain manager"),
    "Mechanical engineer": ("Design engineer", "Production engineer"),
    "Civil engineer": ("Site engineer", "Project engineer"),
    "Electrical engineer": ("Maintenance engineer", "Design engineer"),
    "Staff nurse": ("Nurse", "Clinical nurse"),
    "Nurse": ("Staff nurse", "Clinical nurse"),
    "Teacher": ("Academic coordinator", "Tutor"),
}
# Other words for the same titles.
_ROLE_WORDS = {
    "full-stack developer": "Full stack developer", "front end developer": "Frontend developer",
    "front-end developer": "Frontend developer", "back end developer": "Backend developer",
    "back-end developer": "Backend developer", "sde": "Software engineer",
    "backend engineer": "Backend developer", "frontend engineer": "Frontend developer",
    "full stack engineer": "Full stack developer", "sre": "Site reliability engineer",
    "ux designer": "UI/UX designer", "ui designer": "UI/UX designer",
    "product designer": "UI/UX designer", "human resources executive": "HR executive",
    "human resources manager": "HR manager", "talent acquisition executive": "Recruiter",
    "test engineer": "QA engineer", "registered nurse": "Staff nurse",
}

_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_POINT = (r"(?:(?P<{0}m>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s*'?"
          r"|(?P<{0}n>0?[1-9]|1[0-2])[/.-])?(?P<{0}y>(?:19|20)\d\d)")
_RANGE = re.compile(
    _POINT.format("a") + r"\s*(?:-|–|—|to|till|until)\s*(?:" + _POINT.format("b")
    + r"|(?P<now>present|current|now|today|till date|date|ongoing))(?!\d)", re.I)
_WORK = re.compile(r"^\W*(work|professional|employment|relevant)?\s*"
                   r"(experience|employment|work history|career history|internships?)\b", re.I)
_OTHER = re.compile(
    r"^\W*(education|academic|qualification|projects?|personal projects|skills?|technical skills|"
    r"certifications?|achievements?|awards?|languages|interests|hobbies|summary|profile|"
    r"objective|about|references?|declaration|publications?|volunteer\w*|courses?)\b", re.I)
_STATED = re.compile(r"(\d{1,2})(?:\.\d)?\s*\+?\s*(?:years?|yrs?)\b[^.\n]{0,30}?\bexperience", re.I)
_NOT_A_NAME = re.compile(
    r"\d|@|https?:|www\.|\b(resume|résumé|curriculum|vitae|cv|contact|page|linkedin|summary|"
    r"experience|skills|education|profile|top|languages|certifications|engineer|developer|"
    r"analyst|manager|designer|executive|teacher|accountant|university|college|institute|school|"
    r"science|technologies|limited|ltd|pvt|staff nurse|b\.?\s?(tech|e|sc|com|a)|m\.?b\.?a|"
    r"m\.?tech)\b", re.I)
_STUDY = re.compile(
    r"\b(universit\w+|college|school|institute|cgpa|gpa|degree|diploma|b\.?tech|b\.?e|b\.?sc|"
    r"b\.?com|b\.?a|m\.?tech|m\.?sc|mba|hsc|ssc|icse|cbse|isc|career break|sabbatical)\b", re.I)


@dataclass(frozen=True)
class Glance:
    name: str
    years: int | None
    skills: list[str]
    places: list[str]
    roles: list[str]


def _has(text: str, word: str) -> bool:
    return re.search(r"(?<![\w+#.])" + re.escape(word) + r"(?![\w+#])", text) is not None


def _name(lines: list[str]) -> str:
    for line in lines[:12]:
        # Names set in small capitals come out of a PDF with a gap after each first letter.
        line = re.sub(r"\b([A-Z]) (?=[A-Z]{2,}\b)", r"\1", line.strip())
        if len(line.split()) <= 3:  # a PDF can also put wide gaps between the words of a name
            line = " ".join(line.split())
        parts = re.split(r"\s{3,}|[|•·,]| [-–—] | / (?=[A-Z])", line)
        first = next((x.strip() for x in parts if re.match(r"\s*[^\W\d_]", x)
                      and x.strip()[0].isupper()), "")
        words = first.split()
        if 2 <= len(words) <= 4 and not _NOT_A_NAME.search(first) and all(
            w[0].isalpha() and w[0].isupper() and re.fullmatch(r"[^\W\d_][\w.'’-]*", w)
            for w in words
        ):
            return " ".join(w.capitalize() if w.isupper() and len(w) > 2 else w for w in words)
    return ""


def _months(lines: Iterable[str], today: date) -> set[int]:
    out: set[int] = set()
    now = today.year * 12 + today.month - 1
    for line in lines:
        for m in _RANGE.finditer(line):
            def point(p: str, default: int, m: re.Match[str] = m) -> int:
                word, num = m[p + "m"], m[p + "n"]
                month = _MONTHS[word.lower()[:3]] if word else int(num) if num else default
                return int(m[p + "y"]) * 12 + month - 1

            start = point("a", 1)
            end = now if m["now"] else point("b", 1)  # "2014 - 2018" is four years, not five
            if start <= end and end - start < 600:
                out.update(range(start, min(end, now)))
    return out


def _years(text: str, lines: list[str], today: date) -> int | None:
    """Whole years of work, from what the person states or from the dates under Experience."""
    if stated := _STATED.search(text):
        return int(stated[1])
    work, inside, found = [], False, False
    for line in lines:
        short = len(line.split()) <= 5
        if short and _WORK.match(line):
            inside = found = True
        elif short and _OTHER.match(line):
            inside = False
        elif inside:
            work.append(line)
    if not found:  # no headings: every dated line that is not about studying
        work = [x for x in lines if not _STUDY.search(x)]
        if len({ln for ln in work if _RANGE.search(ln)}) < 2 and len(lines) < 4:
            return None
    months = _months(work, today)
    return len(months) // 12 if months else None


def role_ideas(role: str) -> list[str]:
    """Close titles for one title, for the suggestions."""
    known = next((r for r in _ROLES if r.lower() == role.strip().lower()), None)
    return list(_ROLES[known]) if known else []


def glance(text: str, today: date | None = None) -> Glance:
    """What the résumé text plainly says."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    low = " ".join(text.lower().split())
    paid = " ".join(x for x in lines if not re.search(r"volunteer|interest|hobb", x, re.I)).lower()
    paid = " ".join(paid.split())
    skills = [(low.find(s.lower()), s) for s, also in _SKILLS.items()
              if any(_has(low, w) for w in (s.lower(), *also))]
    first = [(i, r) for r in _ROLES if (i := paid.find(r.lower())) >= 0 and _has(paid, r.lower())]
    first += [(paid.find(w), r) for w, r in _ROLE_WORDS.items() if _has(paid, w)]
    roles = list(dict.fromkeys(r for _, r in sorted(first)))[:3]
    head = " ".join(lines[:15]).lower()
    places = [c for c, also in CITIES.items() if any(_has(head, w) for w in also)]
    places = places or [c for c, also in CITIES.items() if any(_has(low, w) for w in also)][:2]
    return Glance(
        name=_name(lines), years=_years(text, lines, today or date.today()),
        skills=[s for _, s in sorted(skills)][:12], places=places, roles=roles,
    )
