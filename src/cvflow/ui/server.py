"""The app's web server: a small JSON API, live updates and the built pages.

On the desktop it listens on this computer only and lets in one browser, through a random key.
In server mode it asks for the password. Everything that changes something needs the header
``X-CV-Flow``, which another web page cannot send.
"""

from __future__ import annotations

import asyncio
import dataclasses
import hmac
import io
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import zipfile
from collections.abc import AsyncIterator, Callable
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import unquote
from urllib.request import Request as UrlRequest
from urllib.request import urlopen

import yaml
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.requests import ClientDisconnect, Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from cvflow import extensions, licence
from cvflow.config import ConfigError
from cvflow.discovery.feeds import still_open
from cvflow.engine import Busy
from cvflow.onboarding.glance import glance, role_ideas
from cvflow.onboarding.parse import MAX_BYTES, ResumeParseError, parse_resume
from cvflow.plan import LimitReached
from cvflow.settings import PRESETS, preference_changes, provider_changes
from cvflow.statemachine import IllegalTransition, Status
from cvflow.storage import UnknownJob
from cvflow.ui import views, words
from cvflow.ui.state import SetupRun, State

__all__ = ["COOKIE", "Problem", "Reply", "make_app", "new_key"]

log = logging.getLogger("cvflow.ui")

COOKIE = "cvflow"
STATIC = Path(str(resources.files("cvflow") / "ui" / "static"))
_MAX_JSON = 1024 * 1024
_TIME = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")
_TYPES = (".pdf", ".docx", ".txt", ".md")
_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


class Problem(Exception):
    """Something the person should read. ``fields`` holds one message per form field."""

    def __init__(self, message: str, status: int = 400,
                 fields: dict[str, str] | None = None, **more: Any) -> None:
        super().__init__(message)
        self.status, self.fields, self.more = status, fields, more


@dataclasses.dataclass(frozen=True)
class Reply:
    """A file to save. Add-ons return it too."""

    data: bytes
    name: str
    type: str = "application/octet-stream"


def new_key() -> str:
    return secrets.token_urlsafe(32)


# ---------------------------------------------------------------- requests


async def _body(request: Request, limit: int) -> bytes:
    size = request.headers.get("content-length", "")
    if size.isdigit() and int(size) > limit:
        raise Problem("That is too large.", 413)
    out = bytearray()
    async for chunk in request.stream():
        out += chunk
        if len(out) > limit:
            raise Problem("That is too large.", 413)
    return bytes(out)


async def _json(request: Request) -> dict[str, Any]:
    raw = await _body(request, _MAX_JSON)
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise Problem("The request could not be read.") from exc
    if not isinstance(data, dict):
        raise Problem("The request could not be read.")
    return data


def _strings(value: Any, limit: int = 20) -> list[str]:
    if not isinstance(value, list):
        return []
    clean = (" ".join(str(v).split())[:80] for v in value[:limit])
    return list(dict.fromkeys(v for v in clean if v))


def _answers(data: dict[str, Any]) -> words.Answers:
    """The checked answers, or a Problem with a message per field."""
    def number(name: str) -> str:
        value = data.get(name)
        return "" if value is None else str(value)

    answers, errors = words.validate_answers(
        file_name="x", terms=_strings(data.get("terms")), locations=_strings(data.get("places")),
        years=number("years"), min_pay=number("min_pay"), target_pay=number("target_pay"))
    if answers is None:
        raise Problem(next(iter(errors.values())), fields=errors)
    return answers


def _download(name: str, data: bytes, type_: str) -> Response:
    from urllib.parse import quote

    plain = re.sub(r"[^A-Za-z0-9 ._-]", "", name) or "file"
    return Response(data, media_type=type_, headers={
        "Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name)}"})


# ---------------------------------------------------------------- the API


class Api:
    """The handlers. Each takes the request data and returns something to send as JSON."""

    def __init__(self, state: State) -> None:
        self.state = state

    # jobs

    def search(self, _data: dict[str, Any]) -> Any:
        st = self.state
        st.engine.usage.check("run")
        if not st.engine.ready:
            raise Problem("Finish the setup first.", 409)
        st.start_search()
        return views.search(st)

    def job(self, job_id: str) -> Any:
        found = views.job(self.state, job_id)
        if found is None:
            raise Problem("That job is no longer here.", 404)
        return found

    def skip(self, job_id: str, _data: dict[str, Any]) -> Any:
        self.state.engine.store.set_status(job_id, Status.SKIPPED)
        self._keep(job_id, False)
        return {}

    def keep(self, job_id: str, data: dict[str, Any]) -> Any:
        self._keep(job_id, bool(data.get("on", True)))
        return {}

    def _keep(self, job_id: str, on: bool) -> None:
        kept = [k for k in self.state.prefs.get("kept") or [] if k != job_id]
        self.state.prefs.set(kept=([*kept, job_id] if on else kept)[-200:])
        self.state.changed()

    def tailor(self, job_id: str, _data: dict[str, Any]) -> Any:
        if self.state.engine.store.get(job_id) is None:
            raise Problem("That job is no longer here.", 404)
        self.state.start_tailor(job_id)
        return {}

    def still_open(self, job_id: str, _data: dict[str, Any]) -> Any:
        app = self.state.engine.store.get(job_id)
        if app is None or not views.can_check(app.jd_url):
            return {"open": None}
        return {"open": still_open(app.jd_url)}

    # résumés

    def page(self, job_id: str) -> Any:
        found = views.page_of(self.state, None if job_id == "master" else job_id)
        if found is None:
            raise Problem("The page could not be drawn. Save the PDF to see it.", 404)
        return found

    def pdf(self, job_id: str) -> Response:
        if job_id == "master":
            path, name = views.master_pdf(self.state), "Resume.pdf"
        else:
            app = self.state.engine.store.get(job_id)
            path = Path((app and app.tailored_pdf_path) or "")
            name = words.pdf_name(app.company, app.role) if app else ""
        if not path.is_file():
            raise Problem("That PDF is no longer on this computer. Tailor the résumé again.", 404)
        return _download(name, path.read_bytes(), "application/pdf")

    # settings

    def set_look(self, data: dict[str, Any]) -> Any:
        a = _answers(data)
        self.state.change_config(preference_changes(
            years=a.years, min_lpa=a.min_lpa, target_lpa=a.target_lpa,
            locations=words.engine_places(a.locations), search_terms=a.terms))
        return views.settings(self.state)

    def set_site(self, data: dict[str, Any]) -> Any:
        site, on = data.get("id"), bool(data.get("on"))
        if site not in {s for s, _, _ in views.SITES}:
            raise Problem("That site is not known.")
        now = set(self.state.engine.config.discovery.sites)
        now = now | {site} if on else now - {site}
        if not now:
            raise Problem("Keep at least one place to look.")
        if on:
            self.state.prefs.set(**{f"warned_{site}": True})
        self.state.change_config(
            {"discovery.sites": [s for s, _, _ in views.SITES if s in now]})
        return views.settings(self.state)

    def set_ai(self, data: dict[str, Any]) -> Any:
        """Test a key, and keep it only when it works."""
        preset = next((p for p in PRESETS if p.id == data.get("id")), None)
        if preset is None:
            raise Problem("Pick a service first.")
        key, model = str(data.get("key") or "").strip(), str(data.get("model") or "").strip()
        if preset.id == "custom":
            base = str(data.get("base_url") or "").strip()
            if not base.startswith(("http://", "https://")) or not model:
                raise Problem("Fill in the web address and the model name.")
            preset = dataclasses.replace(preset, base_url=base, model=model)
        elif preset.id == "ollama" and model:
            preset = dataclasses.replace(preset, model=model)
        if preset.needs_key and not key:
            raise Problem("Paste your key first.")
        if key and key not in self.state.secrets:
            self.state.secrets.append(key)  # hidden in the log from now on
        if problem := self.state.test_key(preset, key):
            raise Problem(problem)
        self.state.change_config(provider_changes(preset, key))
        return {"ok": True, "name": preset.label.split(" (")[0]}

    def check_ai(self, _data: dict[str, Any]) -> Any:
        """Test the service that is already set."""
        llm = self.state.engine.config.llm.tailoring
        preset = next((p for p in PRESETS if p.id == llm.provider), PRESETS[-1])
        preset = dataclasses.replace(preset, base_url=llm.base_url, model=llm.model)
        if problem := self.state.test_key(preset, llm.api_key):
            raise Problem(problem)
        return {"ok": True}

    def set_daily(self, data: dict[str, Any]) -> Any:
        at = str(data.get("time") or self.state.engine.config.schedule.daily_discovery_time)
        if not _TIME.match(at):
            raise Problem("Use hours and minutes, like 08:30.")
        hour, minute = at.split(":")
        on = bool(data.get("on"))
        if on and not self.state.prefs.get("daily", False):
            # Turned on after today's time: the first one is tomorrow, not right now.
            now = self.state.now()
            if (now.hour, now.minute) >= (int(hour), int(minute)):
                self.state.prefs.set(last_auto=now.date().isoformat())
        self.state.prefs.set(daily=on)
        self.state.change_config({"schedule.daily_discovery_time": f"{int(hour):02d}:{minute}"})
        return views.boot(self.state)

    def set_looks(self, data: dict[str, Any]) -> Any:
        theme = data.get("theme")
        if theme is not None:
            if theme not in ("light", "dark", "system"):
                raise Problem("That look is not known.")
            self.state.prefs.set(theme=theme)
        if "calm" in data:
            self.state.prefs.set(calm=bool(data["calm"]))
        return {}

    def open_folder(self, _data: dict[str, Any]) -> Any:
        if self.state.web:
            raise Problem("This only works on the computer that runs cv-flow.")
        if sys.platform == "win32":
            os.startfile(self.state.home)  # noqa: S606 (our own folder)
        else:
            subprocess.Popen(  # noqa: S603
                ["xdg-open", str(self.state.home)], start_new_session=True)  # noqa: S607
        return {}

    def quit(self, _data: dict[str, Any]) -> Any:
        if not self.state.in_browser:
            raise Problem("Close the window to quit.")
        self.state.quit.set()
        return {}

    def export(self) -> Response:
        """Everything the person made, as one zip, without keys and passwords."""
        buf, home = io.BytesIO(), self.state.home
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for top in ("profile", "resume", "data"):
                for path in sorted((home / top).rglob("*")):
                    if path.is_file() and not path.is_symlink():
                        zf.write(path, path.relative_to(home).as_posix())
            config = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8")) or {}
            for role in (config.get("llm") or {}).values():
                if isinstance(role, dict) and "api_key" in role:
                    role["api_key"] = ""
            for part in ("discovery", "preferences", "schedule", "llm"):
                if part in config:
                    zf.writestr(f"settings/{part}.yaml", yaml.safe_dump(
                        config[part], sort_keys=False, allow_unicode=True))
        return _download("cv-flow-data.zip", buf.getvalue(), "application/zip")

    def start_over(self, data: dict[str, Any]) -> Any:
        if str(data.get("confirm", "")).strip().lower() != "start over":
            raise Problem("Type start over exactly.")
        if left := self.state.start_over():
            raise Problem(f"Not everything was deleted. Close anything that uses "
                          f"{', '.join(left)} in {self.state.home} and delete it yourself.", 500)
        return {}

    # setup

    def take_file(self, name: str, data: bytes) -> Any:
        """Read a résumé on this computer and say what is in it. No AI service is used."""
        name = re.sub(r"[\x00-\x1f]", "", name.replace("\\", "/").rsplit("/", 1)[-1])[:120]
        suffix = Path(name).suffix.lower()
        if suffix not in _TYPES:
            raise Problem("That file type is not supported. Use a PDF, DOCX or TXT file.")
        if not data:
            raise Problem("That file is empty.")
        if self.state.setup.running:
            raise Problem(self.state.BUSY, 409)
        stem = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(name).stem).strip(".-")[:40] or "resume"
        folder = self.state.home / "data" / "upload"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (stem + suffix)
        path.write_bytes(data)
        try:
            text = parse_resume(path).text
        except ResumeParseError as exc:
            path.unlink(missing_ok=True)
            message = str(exc)
            raise Problem(message[:1].upper() + message[1:].rstrip(".") + ".") from exc
        if len(text.split()) < 12:
            path.unlink(missing_ok=True)
            raise Problem("There is almost no text in that file. If it is a scan or a picture, "
                          "use the original PDF or Word file.")
        seen = glance(text)
        found = dataclasses.asdict(seen)
        found["ideas"] = list(dict.fromkeys(
            [*seen.roles, *(i for r in seen.roles[:2] for i in role_ideas(r))]))[:6]
        self.state.setup = SetupRun(file_name=name, path=str(path), found=found)
        self.state.changed()
        return views.setup(self.state)

    def take_words(self, data: dict[str, Any]) -> Any:
        """No résumé: the person's own words become the file the rest starts from."""
        name = " ".join(str(data.get("name") or "").split())[:80]
        about = str(data.get("about") or "").strip()[:8000]
        fields = {}
        if len(name) < 2:
            fields["name"] = "Add your name."
        if len(about.split()) < 12:
            fields["about"] = "Write a little more: your work or studies, and what you can do."
        if fields:
            raise Problem(next(iter(fields.values())), fields=fields)
        contact = " ".join(str(data.get("contact") or "").split())[:200]
        text = f"{name}\n{contact}\n\n{about}\n"
        return self.take_file("My own words.txt", text.encode())

    def build(self, data: dict[str, Any]) -> Any:
        answers = _answers(data)
        if not self.state.setup.path or not Path(self.state.setup.path).is_file():
            raise Problem("Choose your résumé file first.", fields={"file": "Choose a file."})
        if not views.boot(self.state)["ai_ok"]:
            raise Problem("Connect an AI service first.", 409)
        self.state.start_setup(answers)
        return views.setup(self.state)

    # Pro

    def activate(self, data: dict[str, Any]) -> Any:
        payment, email = (str(data.get(k) or "").strip() for k in ("payment", "email"))
        if not payment or not email:
            raise Problem("Enter your payment ID and the email you paid with.")
        home = self.state.home
        token = licence.activate(payment, email, licence.device_id(home))
        licence.verify(token)
        licence.save(home, token)
        extensions.install_bundle(_fetch("/bundle", token), _fetch("/bundle.sig", token), home)
        self.state.reload()
        return views.boot(self.state)

    def remove_pro(self, _data: dict[str, Any]) -> Any:
        import shutil

        (self.state.home / "licence.token").unlink(missing_ok=True)
        shutil.rmtree(self.state.home / "pro", ignore_errors=True)
        self.state.reload()
        return views.boot(self.state)

    def addon(self, method: str, path: str, data: dict[str, Any]) -> Any:
        handle = getattr(self.state.ext, "handle", None)
        if handle is None:
            raise Problem("This needs Pro.", 404)
        return handle(self.state, method, path, data)


def _fetch(path: str, token: str) -> bytes:
    req = UrlRequest(  # noqa: S310 (the address is set by the app, not the user)
        licence.SERVER_URL.rstrip("/") + path, headers={"Authorization": f"Bearer {token}"})
    try:
        with urlopen(req, timeout=60) as resp:  # noqa: S310
            return bytes(resp.read())
    except (URLError, HTTPError, OSError) as exc:
        raise licence.LicenceError(
            "Could not download Pro. Check your internet connection and try again.") from exc


# ---------------------------------------------------------------- live updates


async def _events(state: State, allowed: Callable[[], bool]) -> AsyncIterator[str]:
    """A ``changed`` line when anything changed, and ``search`` while one is running.

    Changes that come quickly are sent together, so a fast search does not flood the page.
    """
    loop, bell = asyncio.get_running_loop(), asyncio.Event()

    def ring() -> None:
        loop.call_soon_threadsafe(bell.set)

    state.listen(ring)
    was_running = False
    try:
        yield "retry: 2000\n\n"
        while await run_in_threadpool(allowed):  # a sign-out elsewhere ends this stream too
            if state.search.running:
                was_running = True
                yield f"event: search\ndata: {json.dumps(views.search(state))}\n\n"
            elif was_running:
                was_running = False
                yield 'event: search\ndata: {"running": false}\n\n'
            yield "event: changed\ndata: 1\n\n"
            while True:
                try:
                    await asyncio.wait_for(bell.wait(), 15)
                    break
                except TimeoutError:
                    yield ": still here\n\n"
            await asyncio.sleep(0.12)
            bell.clear()
    finally:
        state.unlisten(ring)


# ---------------------------------------------------------------- who may come in


class Gate:
    """Checks every request before it reaches a handler, and adds the safety headers."""

    OPEN = ("/api/hello", "/api/login")

    def __init__(self, app: Any, state: State, key: str | None) -> None:
        self.app, self.state, self.key = app, state, key

    def known(self, request: Request) -> bool:
        token = request.cookies.get(COOKIE, "")
        if self.key is not None:
            return hmac.compare_digest(token.encode(), self.key.encode())
        return self.state.auth is not None and self.state.auth.valid(token)

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)

        async def out(message: Any) -> None:
            if message["type"] == "http.response.start":
                extra = [(k.lower().encode(), v.encode()) for k, v in _HEADERS.items()]
                message["headers"] = [*message.get("headers", []), *extra]
            await send(message)

        refused = await self._refuse(request)
        await (refused or self.app)(scope, receive, out)

    async def _refuse(self, request: Request) -> Response | None:
        path = request.url.path
        if self.key is not None and not _own_host(request.headers.get("host", "")):
            return JSONResponse({"error": "Wrong address."}, 421)
        if path.startswith("/api/") and request.method != "GET" and (
            request.headers.get("x-cv-flow") != "1"
        ):
            return JSONResponse({"error": "The request was refused."}, 403)
        private = path.startswith(("/api/", "/ext/")) and path not in self.OPEN
        if private and not await run_in_threadpool(self.known, request):
            return JSONResponse({"error": "Sign in first.", "signin": True}, 401)
        return None


def _own_host(host: str) -> bool:
    """True for this computer's own names. Stops a web page that points its name at us."""
    return re.fullmatch(r"(127\.0\.0\.1|localhost|\[::1\])(:\d+)?", host) is not None


# ---------------------------------------------------------------- the application


def make_app(state: State, key: str | None = None) -> Starlette:
    """The app for one data folder. ``key`` turns on desktop mode: one browser, no password."""
    api = Api(state)

    async def answer(fn: Callable[..., Any], *args: Any) -> Response:
        try:
            result = await run_in_threadpool(fn, *args)
        except Problem as exc:
            return JSONResponse({"error": str(exc), "fields": exc.fields or {}, **exc.more},
                                exc.status)
        except LimitReached as exc:
            return JSONResponse({"error": str(exc), "limit": True}, 429)
        except Busy as exc:
            return JSONResponse({"error": str(exc)}, 409)
        except IllegalTransition:
            return JSONResponse({"error": "That job was already changed."}, 409)
        except UnknownJob:
            return JSONResponse({"error": "That job is no longer here."}, 404)
        except (licence.LicenceError, extensions.BundleError, ConfigError) as exc:
            return JSONResponse({"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001 (every failure must reach the user)
            log.exception("request failed")
            return JSONResponse({"error": f"Something went wrong: {str(exc)[:160]}"}, 500)
        if isinstance(result, Reply):
            return _download(result.name, result.data, result.type)
        return result if isinstance(result, Response) else JSONResponse(result)

    def get(fn: Callable[..., Any]) -> Callable[[Request], Any]:
        async def run(request: Request) -> Response:
            return await answer(fn, *request.path_params.values())
        return run

    def post(fn: Callable[..., Any]) -> Callable[[Request], Any]:
        async def run(request: Request) -> Response:
            try:
                data = await _json(request)
            except Problem as exc:
                return JSONResponse({"error": str(exc)}, exc.status)
            except ClientDisconnect:
                return Response(status_code=400)
            return await answer(fn, *request.path_params.values(), data)
        return run

    async def hello(request: Request) -> Response:
        """The only thing a stranger can ask: whether a password is needed."""
        gate = Gate(None, state, key)
        return JSONResponse({"in": await run_in_threadpool(gate.known, request),
                             "web": state.web})

    def cookie(request: Request, response: Response, value: str, age: int | None) -> Response:
        safe = request.url.scheme == "https" or (
            request.headers.get("x-forwarded-proto", "") == "https")
        response.set_cookie(COOKIE, value, max_age=age, httponly=True, samesite="strict",
                            secure=safe, path="/")
        return response

    async def login(request: Request) -> Response:
        if state.auth is None:
            return JSONResponse({"error": "No password is needed here."}, 400)
        try:
            data = await _json(request)
        except Problem as exc:
            return JSONResponse({"error": str(exc)}, exc.status)
        ok, wait = await run_in_threadpool(state.auth.check, str(data.get("password") or ""))
        if not ok:
            message = (f"Too many tries. Wait {wait} seconds." if wait
                       else "That password is not right.")
            return JSONResponse({"error": message, "wait": wait}, 429 if wait else 403)
        token = await run_in_threadpool(state.auth.new_session)
        return cookie(request, JSONResponse({}), token, 7 * 86400)

    async def logout(request: Request) -> Response:
        if state.auth is not None:
            await run_in_threadpool(state.auth.end_session, request.cookies.get(COOKIE))
        response = JSONResponse({})
        response.delete_cookie(COOKIE, path="/")
        return response

    async def events(request: Request) -> Response:
        gate = Gate(None, state, key)
        return StreamingResponse(
            _events(state, lambda: gate.known(request)), media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    async def upload(request: Request) -> Response:
        name = unquote(request.headers.get("x-file-name", "resume"))
        try:
            data = await _body(request, MAX_BYTES)
        except Problem:
            return JSONResponse(
                {"error": "That file is bigger than 5 MB. Use a smaller one."}, 413)
        except ClientDisconnect:
            return Response(status_code=400)
        return await answer(api.take_file, name, data)

    async def addon(request: Request) -> Response:
        try:
            data = await _json(request) if request.method != "GET" else dict(request.query_params)
        except Problem as exc:
            return JSONResponse({"error": str(exc)}, exc.status)
        return await answer(api.addon, request.method, request.path_params["path"], data)

    async def addon_file(request: Request) -> Response:
        folder = getattr(state.ext, "web_dir", None)
        return _static(Path(folder), request.path_params["path"]) if folder else _missing()

    async def pages(request: Request) -> Response:
        path = request.path_params["path"]
        given = request.query_params.get("key")
        if key is not None and not path and given:
            # The first address holds the key. Swap it for a cookie, so it leaves the address bar.
            if not hmac.compare_digest(given.encode(), key.encode()):
                return _missing()
            response = Response(status_code=303, headers={"Location": "/"})
            return cookie(request, response, key, None)
        if path and "." in path.rsplit("/", 1)[-1]:
            return _static(STATIC, path)
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})

    P = ["POST"]
    job = "/api/jobs/{id}"
    routes = [
        Route("/api/hello", hello), Route("/api/login", login, methods=P),
        Route("/api/logout", logout, methods=P), Route("/api/events", events),
        Route("/api/boot", get(lambda: views.boot(state))),
        Route("/api/jobs", get(lambda: views.jobs(state))),
        Route("/api/search", post(api.search), methods=P),
        Route(job, get(api.job)), Route(job + "/skip", post(api.skip), methods=P),
        Route(job + "/keep", post(api.keep), methods=P),
        Route(job + "/tailor", post(api.tailor), methods=P),
        Route(job + "/open", post(api.still_open), methods=P),
        Route("/api/resumes", get(lambda: views.resumes(state))),
        Route("/api/resumes/{id}/page", get(api.page)),
        Route("/api/resumes/{id}/pdf", get(api.pdf)),
        Route("/api/settings", get(lambda: views.settings(state))),
        Route("/api/settings/look", post(api.set_look), methods=P),
        Route("/api/settings/site", post(api.set_site), methods=P),
        Route("/api/settings/ai", post(api.set_ai), methods=P),
        Route("/api/settings/ai/check", post(api.check_ai), methods=P),
        Route("/api/settings/daily", post(api.set_daily), methods=P),
        Route("/api/settings/looks", post(api.set_looks), methods=P),
        Route("/api/setup", get(lambda: views.setup(state))),
        Route("/api/setup/file", upload, methods=P),
        Route("/api/setup/words", post(api.take_words), methods=P),
        Route("/api/setup/build", post(api.build), methods=P),
        Route("/api/export", get(api.export)),
        Route("/api/open-folder", post(api.open_folder), methods=P),
        Route("/api/quit", post(api.quit), methods=P),
        Route("/api/start-over", post(api.start_over), methods=P),
        Route("/api/pro/activate", post(api.activate), methods=P),
        Route("/api/pro/remove", post(api.remove_pro), methods=P),
        Route("/api/ext/{path:path}", addon, methods=["GET", "POST", "DELETE"]),
        Route("/api/{path:path}", lambda _r: JSONResponse({"error": "Not found."}, 404)),
        Route("/ext/{path:path}", addon_file), Route("/{path:path}", pages),
    ]
    return Starlette(routes=routes, middleware=[Middleware(Gate, state=state, key=key)])


def _missing() -> Response:
    return Response("Not found", 404, media_type="text/plain")


def _static(folder: Path, name: str) -> Response:
    """A file from ``folder``, and nothing outside it."""
    path = (folder / name).resolve()
    if folder.resolve() not in path.parents or not path.is_file():
        return _missing()
    # Vite puts a hash in the names under assets/, so those can be kept for good.
    keep = "public, max-age=31536000, immutable" if name.startswith("assets/") else "no-cache"
    kind = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
            ".woff2": "font/woff2", ".webmanifest": "application/manifest+json"}.get(path.suffix)
    return FileResponse(path, media_type=kind, headers={"Cache-Control": keep})
