"""The pages in a real browser, against the demo app. Skipped when there is no browser."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from tests.ui.demo import GOOD_KEY, PASSWORD, job_id

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect

CONTRAST = Path(__file__).with_name("contrast.js").read_text(encoding="utf-8")
CV = ("ASHA MENON\nBengaluru, India | asha@example.com\nEXPERIENCE\n"
      "Data analyst, Northwind Traders   Jan 2023 - Jan 2025\nWrote SQL reports.\n"
      "EDUCATION\nB.Sc. Statistics, Example College, 2020 - 2023\nSKILLS\nSQL, Excel, Power BI\n")


def _serve(tmp_path, *args: str):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen(  # noqa: S603
        [sys.executable, "-m", "tests.ui.demo", "--port", str(port), "--home", str(tmp_path),
         *args], env={**os.environ, "PYTHONPATH": os.pathsep.join(["src", "."])},
        stdout=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            urllib.request.urlopen(url + "/api/hello", timeout=1)  # noqa: S310
            return proc, url
        except OSError:
            time.sleep(0.25)
    proc.kill()
    raise RuntimeError("the demo server did not start")


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001
            if os.environ.get("CI"):
                raise  # in CI a missing browser is a broken build, not a reason to skip
            pytest.skip(f"no browser to test with: {exc}")
        yield b
        b.close()


@pytest.fixture
def ready(tmp_path, browser):
    """A signed-in page of an app that is already set up, and the errors the page printed."""
    proc, url = _serve(tmp_path, "--ready", "--pause", "0.15")
    yield from _page(browser, url)
    proc.kill()
    proc.wait()


@pytest.fixture
def fresh(tmp_path, browser):
    proc, url = _serve(tmp_path, "--pause", "0.15")
    yield from _page(browser, url)
    proc.kill()
    proc.wait()


def _page(browser, url, **kw):
    context = browser.new_context(base_url=url, viewport={"width": 1280, "height": 900}, **kw)
    page = context.new_page()
    page.set_default_timeout(15000)
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error"
            and "Failed to load resource" not in m.text else None)
    page.goto("/")
    _sign_in(page, PASSWORD)
    expect(page.locator("#main h1, .setup h1").first).to_be_visible(timeout=15000)
    yield page
    assert errors == []
    context.close()


def _sign_in(page, password):
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()


def _button(page, name, **kw):
    return page.get_by_role("button", name=name, **kw)


def test_a_wrong_password_and_signing_out(ready):
    page = ready
    expect(page.get_by_role("heading", name="5 jobs worth your time")).to_be_visible()
    page.goto("/settings")
    _button(page, "Sign out").click()
    _sign_in(page, "nope")
    expect(page.get_by_role("alert")).to_contain_text("not right")
    _sign_in(page, PASSWORD)
    expect(page.get_by_role("heading", name="5 jobs worth your time")).to_be_visible()


def test_setup_from_a_file_to_the_first_shortlist(fresh, tmp_path):
    page = fresh
    cv = tmp_path / "cv.txt"
    cv.write_text(CV, encoding="utf-8")
    expect(page.get_by_role("heading", name="Fewer, better applications.")).to_be_visible()
    page.locator("input[type=file]").set_input_files(cv)
    expect(page.get_by_role("heading", name="Hello, Asha")).to_be_visible()
    expect(page.get_by_text("2 years").first).to_be_visible()
    _button(page, "Next").click()
    expect(_button(page, "Bengaluru", exact=True)).to_have_attribute("aria-pressed", "true")
    _button(page, "Kolkata", exact=True).click()
    _button(page, "Next").click()
    page.reload()  # the answers survive a reload
    expect(page.get_by_role("heading", name="How much experience")).to_be_visible()
    _button(page, "Next").click()
    page.get_by_label("The least you would take").fill("6")
    _button(page, "Next").click()
    _button(page, "Only when I ask").click()
    page.get_by_label("Your Groq key").fill("wrong")
    _button(page, "Test and continue").click()
    expect(page.get_by_role("alert")).to_contain_text("not accepted")
    page.get_by_label("Your Groq key").fill(GOOD_KEY)
    _button(page, "Test and continue").click()
    expect(page.get_by_role("heading", name="Your profile is ready")).to_be_visible()
    expect(page.get_by_text("A phone number is missing")).to_be_visible()
    _button(page, "Find jobs").click()
    _button(page, "See your shortlist").click(timeout=30000)
    expect(page.get_by_role("heading", name="5 jobs worth your time")).to_be_visible()


def test_setup_without_a_resume(fresh):
    page = fresh
    _button(page, "No résumé?").click()
    _button(page, "Continue").click()
    expect(page.get_by_text("Add your name.")).to_be_visible()
    page.get_by_label("Your name").fill("Ravi Shah")
    page.get_by_label("Your work, studies and skills").fill(
        "Accountant at a shop in Pune for two years. I do billing, Tally and GST returns.")
    _button(page, "Continue").click()
    expect(page.get_by_role("heading", name="Hello, Ravi")).to_be_visible()


def test_a_search_is_shown_live(ready):
    page = ready
    _button(page, "Find jobs").click()
    expect(page.get_by_role("heading", name="Reading each post")).to_be_visible()
    expect(page.get_by_role("heading", name="Just read")).to_be_visible()
    expect(page.get_by_role("progressbar")).to_be_visible()
    expect(page.get_by_role("heading", name="5 jobs worth your time")).to_be_visible(timeout=30000)
    expect(page.get_by_text("1 search", exact=True)).to_be_visible()


def test_what_was_taken_out(ready):
    page = ready
    expect(page.get_by_text("Typing work from home")).to_be_visible()
    _button(page, "Below your pay, 2. Show them").click()
    expect(page.get_by_text("3.0 lakh, under your minimum of 6.")).to_be_visible()


def test_tailor_then_see_what_changed_and_save_the_pdf(ready):
    page = ready
    page.goto(f"/job/{job_id('cobalt')}")
    _button(page, "Tailor résumé").click()
    page.get_by_role("link", name="Résumé ready").first.click()
    expect(page.get_by_text("2 lines reworded")).to_be_visible()
    old = page.get_by_text("Built dashboards for sales and operations leads")
    page.wait_for_timeout(2000)
    _button(page, "Before").click()
    expect(old).to_have_css("opacity", "1")
    with page.expect_download() as got:
        page.get_by_role("link", name="Save PDF").click()
    assert got.value.suggested_filename == "Resume - Cobalt Payments - Data analyst, risk.pdf"


def test_not_for_me_can_be_undone(ready):
    page = ready
    title = page.get_by_role("link", name="Junior data analyst", exact=True)
    _button(page, "Not for me").click()
    expect(title).to_have_count(0)
    _button(page, "Undo").click()
    expect(title).to_be_visible()
    page.reload()
    expect(title).to_be_visible()


def test_not_for_me_stays_gone_when_the_page_closes_at_once(ready):
    page = ready
    _button(page, "Not for me").click()
    page.reload()
    expect(page.get_by_role("heading", name="4 jobs worth your time")).to_be_visible()


def test_one_by_one_with_the_keyboard_only(ready):
    page = ready
    page.keyboard.press("t")
    expect(page.get_by_role("heading", name="One by one")).to_be_visible()
    expect(page.get_by_role("heading", name="Junior data analyst")).to_be_visible()
    page.keyboard.press("ArrowRight")
    expect(page.get_by_role("heading", name="Business intelligence analyst")).to_be_visible()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowLeft")
    expect(page.get_by_role("heading", name="Analytics engineer")).to_be_visible()
    page.keyboard.press("z")
    expect(page.get_by_role("heading", name="Data analyst, risk")).to_be_visible()


def test_the_command_box(ready):
    page = ready
    page.keyboard.press("Control+k")
    page.get_by_role("combobox").fill("marigold")
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="Analytics engineer")).to_be_visible()
    expect(page.get_by_text("Airflow", exact=True)).to_be_visible()
    page.keyboard.press("Control+k")
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)


def test_settings_are_saved_and_a_risky_site_asks_first(ready):
    page = ready
    page.goto("/settings")
    _button(page, "Edit").click()
    _button(page, "Pune", exact=True).click()
    _button(page, "Save", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(page.get_by_text("India and Pune")).to_be_visible()
    naukri = page.get_by_role("switch", name="Naukri")
    naukri.click()
    expect(page.get_by_role("dialog")).to_contain_text("does not allow automated searches")
    _button(page, "Turn on").click()
    expect(naukri).to_have_attribute("aria-checked", "true")
    page.get_by_role("group", name="Colours").get_by_role("button", name="Dark").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    expect(naukri).to_have_attribute("aria-checked", "true")


def test_start_over_needs_the_words(ready):
    page = ready
    page.goto("/settings")
    _button(page, "Start over").click()
    go = _button(page, "Delete and start over")
    expect(go).to_be_disabled()
    page.get_by_label("Type start over to confirm").fill("start over")
    go.click()
    expect(page.get_by_role("heading", name="Fewer, better applications.")).to_be_visible()


def test_pro_is_honest_about_not_being_on_sale(ready):
    page = ready
    page.goto("/pro")
    expect(page.get_by_text("Coming soon")).to_be_visible()
    expect(page.get_by_role("link", name="Buy Pro")).to_have_count(0)


@pytest.mark.parametrize("width", [360, 820, 1280])
def test_nothing_scrolls_sideways_and_everything_has_a_name(ready, width):
    page = ready
    page.set_viewport_size({"width": width, "height": 800})
    for path in ("/", f"/job/{job_id('marigold')}", "/triage", "/resumes",
                 f"/resumes/{job_id('brightpath')}", "/settings", "/pro"):
        page.goto(path)
        expect(page.locator("#main h1").first).to_be_visible()
        wide = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        assert wide <= 0, f"{path} is {wide}px too wide at {width}"
        nameless = page.evaluate(
            "[...document.querySelectorAll('button, a[href], input')].filter(e => e.offsetParent"
            " && !(e.innerText || e.ariaLabel || e.labels?.[0]?.innerText || e.title || '').trim())"
            ".map(e => e.outerHTML.slice(0, 120))")
        assert nameless == [], path


def test_text_is_easy_to_read_in_both_themes(ready):
    """Every visible text has enough contrast with the colour behind it (WCAG AA)."""
    page = ready
    for theme in ("light", "dark"):
        page.emulate_media(color_scheme=theme, reduced_motion="reduce")
        for path in ("/", f"/job/{job_id('cobalt')}", "/triage", "/resumes", "/settings", "/pro"):
            page.goto(path)
            expect(page.locator("#main h1").first).to_be_visible()
            page.wait_for_timeout(900)
            weak = page.evaluate(CONTRAST)
            assert weak == [], f"{theme} {path}: {weak[:5]}"
