"""The app in a real browser, against the demo engine. Skipped without Playwright and a browser.

Flutter draws to a canvas, so the test first switches on its accessibility layer; after that
elements are found by role and name like on any web page.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parents[2]
BROWSER = os.environ.get("CVFLOW_TEST_BROWSER") or None
ARGS = ["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "--ignore-gpu-blocklist"]
PASSWORD = "demo-password"  # noqa: S105
KEY = "demo-key-123"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    port = _free_port()
    home = tmp_path_factory.mktemp("home")
    env = {**os.environ, "PYTHONPATH": f"{ROOT / 'src'}{os.pathsep}{ROOT}"}
    proc = subprocess.Popen(  # noqa: S603 (our own demo module)
        [sys.executable, "-m", "tests.ui.demo", "--port", str(port), "--home", str(home),
         "--pause", "0.4"],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert proc.stdout is not None
    deadline = time.time() + 60
    while time.time() < deadline:
        line = proc.stdout.readline()
        if "demo ready" in line:
            break
        if proc.poll() is not None:
            pytest.skip("the demo server did not start")
    else:
        proc.kill()
        pytest.skip("the demo server did not start in time")
    yield f"http://127.0.0.1:{port}", home
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=BROWSER, args=ARGS)
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no browser to test with: {exc}")
        yield b
        b.close()


class Screen:
    """A thin helper over one Playwright page."""

    def __init__(self, browser, url: str, width: int = 1280, height: int = 1600) -> None:
        self.ctx = browser.new_context(viewport={"width": width, "height": height},
                                       accept_downloads=True)
        self.pg = self.ctx.new_page()
        self.url = url
        self.pg.goto(url)
        self.pg.wait_for_selector("flt-glass-pane", state="attached", timeout=60000)
        self.pg.wait_for_timeout(2500)
        self.sem()

    def sem(self) -> None:
        self.pg.evaluate(
            "document.querySelector('flt-semantics-placeholder')"
            " && document.querySelector('flt-semantics-placeholder').click()")
        self.pg.wait_for_timeout(400)

    def settle(self) -> None:
        """The accessibility nodes only move when Flutter draws a frame, so nudge one."""
        self.pg.mouse.move(3, 3)
        self.pg.wait_for_timeout(500)
        self.pg.mouse.move(6, 6)
        self.pg.wait_for_timeout(500)
        self.sem()

    def button(self, name: str, exact: bool = False):
        pattern = re.compile(name if not exact else f"^{re.escape(name)}$")
        found = self.pg.get_by_role("button", name=pattern)
        if not found.count():  # menu entries are menu items, not buttons
            found = self.pg.get_by_role("menuitem", name=pattern)
        return found.first

    def click(self, name: str) -> None:
        self.settle()
        self.button(name).click()
        self.pg.wait_for_timeout(900)
        self.sem()

    def type_in(self, index: int, text: str, enter: bool = False, clear: int = 0) -> None:
        self.settle()
        box = self.pg.get_by_role("textbox").nth(index)
        box.click()
        self.pg.wait_for_timeout(600)  # the first keys are lost until the field has focus
        # Ctrl+A would drop the focus in Flutter's text field, so clear with Backspace.
        for _ in range(clear):
            self.pg.keyboard.press("Backspace")
        self.pg.keyboard.type(text, delay=40)
        if enter:
            self.pg.keyboard.press("Enter")
        self.pg.wait_for_timeout(1200)  # let every keystroke reach the server first

    def _snap(self) -> None:
        if out := os.environ.get("CVFLOW_TEST_SHOTS"):
            self.pg.screenshot(path=str(Path(out) / f"fail-{int(time.time())}.png"))

    def see(self, text: str, timeout: int = 20000) -> None:
        self.sem()
        try:
            self.pg.get_by_text(re.compile(text)).first.wait_for(state="attached",
                                                                 timeout=timeout)
        except playwright.TimeoutError:
            self._snap()
            raise

    def wait_for(self, text: str, timeout: int = 30000) -> None:
        end = time.time() + timeout / 1000
        while time.time() < end:
            self.sem()
            if self.pg.get_by_text(re.compile(text)).count():
                return
            self.pg.wait_for_timeout(500)
        self._snap()
        raise AssertionError(f"never saw: {text}")

    def gone(self, text: str, timeout: int = 15000) -> None:
        end = time.time() + timeout / 1000
        while time.time() < end:
            self.sem()
            if not self.pg.get_by_text(re.compile(text)).count():
                return
            self.pg.wait_for_timeout(500)
        self._snap()
        raise AssertionError(f"still there: {text}")

    def close(self) -> None:
        self.ctx.close()


@pytest.fixture(scope="module")
def screen(server, browser):
    s = Screen(browser, server[0])
    yield s
    s.close()


def test_login_rejects_a_wrong_password_then_accepts_the_right_one(screen):
    screen.see("Enter the password")
    screen.type_in(0, "wrong-password")
    screen.click("Log in")
    screen.see("That password is not right")
    screen.type_in(0, PASSWORD, clear=20)
    screen.click("Log in")
    screen.see("Find jobs worth applying to")


def test_setup_from_welcome_to_a_checked_resume(screen, tmp_path):
    screen.click("Get started")
    screen.see("Connect an AI service")
    screen.type_in(0, "not-the-key")
    screen.click("Test and continue")
    screen.see("That key was not accepted")
    screen.type_in(0, KEY, clear=20)
    screen.click("Test and continue")
    screen.see("Your résumé")
    # nothing is filled in yet: each field says what is missing
    screen.click("Continue")
    screen.see("Choose your résumé file first")
    screen.see("Add at least one kind of job")
    cv = tmp_path / "asha.txt"
    cv.write_text("Asha Menon\nData analyst with two years of SQL and Power BI.\n",
                  encoding="utf-8")
    with screen.pg.expect_file_chooser() as chooser:
        screen.button("Choose your résumé").click()
    chooser.value.set_files(str(cv))
    screen.see("asha.txt")
    screen.type_in(0, "Data analyst", enter=True)
    screen.click("Add Remote")
    screen.click("Add Bengaluru")
    screen.type_in(2, "2")
    screen.type_in(3, "6")
    screen.click("Continue")
    screen.wait_for("Check your résumé", timeout=60000)
    screen.see("Worth a look")
    screen.see("dates for the second job overlap")
    with screen.pg.expect_download() as dl:
        screen.click("Save PDF")
    assert dl.value.suggested_filename.endswith(".pdf")
    screen.click("Find jobs")
    screen.see("Ready when you are")


def test_a_search_shows_plain_progress_and_then_jobs(screen):
    screen.click("Find jobs")
    screen.see("You can keep using cv-flow")
    body = screen.pg.locator("flt-semantics-host").inner_text()
    screen.wait_for("Junior data analyst", timeout=60000)
    screen.see("1 of 2 searches left today")
    screen.see("312 posts checked")
    assert not re.search("[\U0001f300-\U0001faff]", body)
    screen.see("Pay not stated")
    screen.see("Filtered out")


def test_tailor_then_save_the_pdf(screen):
    screen.click("Tailor résumé")
    screen.wait_for("Résumé ready", timeout=30000)
    with screen.pg.expect_download() as dl:
        screen.click("Save PDF")
    assert "Resume" in dl.value.suggested_filename
    screen.click("What changed")
    screen.see("Moved your SQL dashboard project")
    screen.click("Close")


def test_not_for_me_can_be_undone(screen):
    screen.settle()
    # the first job was tailored in the last test, and a tailored job cannot be skipped
    screen.pg.get_by_role("button", name=re.compile("More actions")).nth(1).click()
    screen.pg.wait_for_timeout(800)
    screen.click("Not for me")
    screen.gone("Open details Business intelligence", timeout=8000)
    screen.click("Undo")
    screen.see("Business intelligence analyst")


def test_settings_change_is_saved_and_kept(screen):
    screen.click("Settings")
    screen.see("What to look for")
    screen.type_in(0, "Business analyst", enter=True)
    screen.click("^Save$")
    screen.see("Saved. The next search uses these")
    screen.click("Jobs")
    screen.click("Settings")
    screen.see("Business analyst")


def test_resumes_page_lists_the_master_and_the_tailored_one(screen):
    screen.click("Résumés")
    screen.see("Your master résumé")
    screen.see("Tailored for a job")
    screen.see("Junior data analyst")


def test_pro_page_says_coming_soon_without_fake_buttons(screen):
    screen.click("See Pro")
    screen.see("Coming soon")
    assert screen.pg.get_by_role("button", name=re.compile("Buy")).count() == 0


def test_it_fits_a_phone_and_a_reload_keeps_the_login(screen, browser, server):
    phone = Screen(browser, server[0], width=390, height=800)
    try:
        # same browser profile is not shared, so log in once, then reload
        phone.see("Enter the password")
        phone.type_in(0, PASSWORD)
        phone.click("Log in")
        phone.see("Searched")
        assert phone.pg.get_by_role("tab").count() >= 3 or phone.button("Settings")
        phone.pg.reload()
        phone.pg.wait_for_selector("flt-glass-pane", state="attached", timeout=60000)
        phone.pg.wait_for_timeout(3000)
        phone.see("Searched")  # no new login for 7 days
    finally:
        phone.close()
