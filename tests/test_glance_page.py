"""The first look at a résumé without an AI service, and the résumé page made from LaTeX."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from cvflow.onboarding.glance import glance, role_ideas
from cvflow.resume.page import page, page_from_file, plain

TODAY = date(2026, 12, 1)

ASHA = """ASHA MENON
Bengaluru, India | asha@example.com | +91 90000 00000
SUMMARY
Data analyst who likes clear answers.
EXPERIENCE
Data Analyst, Northwind Traders          Jan 2025 - Present
Built SQL reports and Power BI dashboards.
Intern, Contoso                          Jun 2024 – Dec 2024
EDUCATION
B.Sc. Statistics, Example College        2021 - 2024
SKILLS
SQL, Excel, Python, Power BI
"""


def test_reads_name_years_places_skills_and_roles():
    g = glance(ASHA, TODAY)
    assert g.name == "Asha Menon"
    assert g.years == 2  # 23 + 6 months of work; the three years of college do not count
    assert g.places == ["Bengaluru"]
    assert g.roles[0] == "Data analyst"
    assert {"SQL", "Excel", "Python", "Power BI"} <= set(g.skills)


def test_overlapping_jobs_count_once():
    text = "EXPERIENCE\nA 2020 - 2022\nB 2021 - 2022\n"
    assert glance(text, TODAY).years == 2


def test_stated_years_win():
    assert glance("Nurse with 6+ years of ICU experience", TODAY).years == 6


def test_works_without_headings_and_skips_the_degree():
    text = ("RAVI SHAH, CA\nManager, Example Mills, 2018 - present\nAssistant, Example Auto, "
            "2014 - 2018\nB.Com, Example University, 2008 - 2011\nVolunteer teacher since 2020\n")
    g = glance(text, TODAY)
    assert (g.name, g.years, g.roles) == ("Ravi Shah", 12, [])


def test_a_name_with_wide_gaps_from_a_pdf():
    assert glance("      Ravi   Shah\n x@example.com", TODAY).name == "Ravi Shah"
    assert glance("B.Tech Computer Science\nA Person", TODAY).name == "A Person"


def test_says_nothing_when_it_cannot_tell():
    g = glance("hello there", TODAY)
    assert (g.name, g.years, g.skills, g.places, g.roles) == ("", None, [], [], [])


def test_a_job_title_or_heading_is_not_a_name():
    assert glance("Senior Data Analyst\nWork Experience\nRavi Kumar\n", TODAY).name == "Ravi Kumar"


def test_words_inside_words_are_not_skills():
    assert "Java" not in glance("JavaScript developer", TODAY).skills
    assert "SEO" not in glance("Seoul", TODAY).skills


def test_role_ideas():
    assert "Business analyst" in role_ideas("data analyst")
    assert role_ideas("astronaut") == []


def test_page_from_the_template_macros():
    root = Path("tests/fixtures/resume")
    p = page_from_file(root / "master.tex", root)
    assert p["head"][0] == "Jordan Lee"
    exp = p["sections"][0]
    assert exp["title"] == "Experience"
    assert exp["rows"][0] == {"kind": "entry", "title": "Acme Web Services",
                              "right": "2023 – present", "sub": "Backend Developer",
                              "subright": "Remote"}
    assert exp["rows"][1]["kind"] == "bullet"


def test_page_marks_reworded_bullets():
    tex = r"\section{Work}\resumeItem{Cut \textbf{cost} by 10\%}\resumeItem{Same}"
    rows = page(tex, Path("."), {r"Cut \textbf{cost} by 10\%": r"Saved 10\% of cost"})[
        "sections"][0]["rows"]
    assert rows == [{"kind": "bullet", "text": "Cut cost by 10%", "was": "Saved 10% of cost"},
                    {"kind": "bullet", "text": "Same"}]


def test_page_never_reads_outside_the_resume_folder(tmp_path):
    (tmp_path / "secret.tex").write_text("secret", encoding="utf-8")
    root = tmp_path / "resume"
    root.mkdir()
    assert page(r"\section{A}\input{../secret.tex}", root)["sections"][0]["rows"] == []


def test_plain_keeps_the_words_of_unknown_commands():
    assert plain(r"Built \emph{fast} \href{https://x.example}{tools} \& more -- 5\%") == (
        "Built fast tools & more – 5%")


@pytest.mark.parametrize("heading", [
    r"\begin{center}{\Huge Asha Menon}\\\href{mailto:a@x.example}{a@x.example} | Pune"
    r"\end{center}",
    r"\begin{center}\textbf{\Huge \scshape Asha Menon} \\ \vspace{1pt} a@x.example $|$ Pune"
    r"\end{center}",
    "{\\LARGE \\textbf{Asha Menon}}\\\\\na@x.example | Pune\n",
    r"\begin{tabular*}{\textwidth}{l@{\extracolsep{\fill}}r}\textbf{Asha Menon} \\ "
    r"a@x.example | Pune \end{tabular*}",
    r"\begin{flushleft}[t]{\Large\bfseries Asha Menon}\newline a@x.example | Pune"
    r"\end{flushleft}",
])
def test_the_name_is_the_first_line_however_the_heading_is_written(heading):
    tex = "\\begin{document}\n" + heading + "\n\\section{Work}\\end{document}"
    assert page(tex, Path("."))["head"] == ["Asha Menon", "a@x.example | Pune"]
