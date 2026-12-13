"""Entry point of the packaged cv-flow app (the bundle runs this file).

    cv-flow                      open the app window
    cv-flow --smoke-test [FILE]  check the bundle works, print OK and exit 0
    cv-flow --smoke-window FILE  open the real window (Windows), write its first heading to FILE

The Windows build has no console, so --smoke-test can write its result to FILE.
"""

import importlib
import multiprocessing
import os
import pkgutil
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

# Modules the bundle must hold even if the public app does not import them: the
# Pro add-on is loaded from a folder at run time and may use any of these.
EXTRA_MODULES = (
    "docx", "sqlite3", "csv", "statistics", "zipfile", "jobspy", "certifi",
    "starlette", "uvicorn", "Crypto.Signature.eddsa",
)

ONE_LINE_TEX = r"\documentclass{article}\begin{document}cv-flow smoke test\end{document}"


def _import_everything() -> list[str]:
    import cvflow

    names = list(EXTRA_MODULES) + ["cvflow.ui.main", "cvflow.discovery.feeds"]
    names += [m.name for m in pkgutil.walk_packages(cvflow.__path__, "cvflow.")]
    failed = []
    for name in dict.fromkeys(names):
        try:
            importlib.import_module(name)
        except Exception as exc:  # noqa: BLE001 - report every failure, not just the first
            failed.append(f"{name}: {exc!r}")
    return failed


def _check_signatures() -> None:
    import base64
    import json
    from datetime import date

    from Crypto.PublicKey import ECC
    from Crypto.Signature import eddsa

    from cvflow import licence

    key = ECC.generate(curve="ed25519")
    payload = json.dumps(
        {"v": 1, "id": "smoke", "plan": "pro", "issued": date.today().isoformat(), "expires": None}
    ).encode()
    sig = eddsa.new(key, "rfc8032").sign(payload)

    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    public = b64(key.public_key().export_key(format="raw"))
    if licence.verify(f"{b64(payload)}.{b64(sig)}", public_key=public).id != "smoke":
        raise RuntimeError("a signed licence was read back wrongly")
    try:
        licence.verify(f"{b64(payload + b' ')}.{b64(sig)}", public_key=public)
    except licence.LicenceError:
        return
    raise RuntimeError("a changed licence was accepted")


def _compile_tex(home: Path) -> None:
    exe = shutil.which("tectonic")
    if not exe:
        raise RuntimeError("tectonic is not on PATH")
    work = home / "smoke"
    work.mkdir()
    (work / "smoke.tex").write_text(ONE_LINE_TEX, encoding="utf-8")
    run = subprocess.run(  # noqa: S603 - our own bundled tool
        [exe, "-X", "compile", "--untrusted", "smoke.tex"],
        cwd=work, capture_output=True, text=True, timeout=600, check=False,
    )
    if run.returncode or not (work / "smoke.pdf").is_file():
        raise RuntimeError(f"tectonic failed: {run.stderr[-500:]}")


def _check_pages(home: Path) -> None:
    """The local server starts and sends the built pages."""
    from urllib.request import urlopen

    from cvflow.ui import window
    from cvflow.ui.state import State

    state = State(home, web=False)
    server, base = window._start(state, "smoke")
    try:
        with urlopen(f"{base}api/hello", timeout=10) as resp:  # noqa: S310 - our own server
            if b'"in"' not in resp.read():
                raise RuntimeError("the local server gave a strange answer")
        with urlopen(base, timeout=10) as resp:  # noqa: S310
            page = resp.read().decode()
        script = page.split('src="/')[1].split('"')[0]
        with urlopen(base + script, timeout=10) as resp:  # noqa: S310
            if len(resp.read()) < 10_000:
                raise RuntimeError("the pages are not complete")
    finally:
        state.stop()
        state.engine.store.close()
        server.should_exit = True


def smoke_window(out: str) -> int:
    """Open the window for real. Kept apart, because it needs a desktop."""
    from cvflow import home as home_mod
    from cvflow.ui import window
    from cvflow.ui.state import State

    tmp = tempfile.mkdtemp(prefix="cvflow-window-")
    os.environ["CVFLOW_HOME"] = tmp
    seen = window.self_test(State(home_mod.prepare(Path(tmp)), web=False))
    Path(out).write_text(seen + "\n", encoding="utf-8")
    return 0 if seen == "Fewer, better applications." else 1


def smoke_test() -> list[str]:
    """Return the problems found; an empty list means the bundle is fine."""
    from cvflow import home as home_mod

    problems: list[str] = []
    with tempfile.TemporaryDirectory(prefix="cvflow-smoke-") as tmp:
        os.environ["CVFLOW_HOME"] = tmp
        home = home_mod.prepare(Path(tmp))
        if not (home / "config.yaml").is_file():
            problems.append("home.prepare did not create config.yaml")
        problems += _import_everything()
        for step in (_check_signatures, lambda: _compile_tex(home), lambda: _check_pages(home)):
            try:
                step()
            except Exception:  # noqa: BLE001
                problems.append(traceback.format_exc())
        os.chdir(tempfile.gettempdir())  # the temp home cannot be removed while we sit in it
    return problems


def main() -> int:
    multiprocessing.freeze_support()
    if "--smoke-window" in sys.argv:
        return smoke_window(os.path.abspath(sys.argv[sys.argv.index("--smoke-window") + 1]))
    if "--smoke-test" in sys.argv:
        rest = sys.argv[sys.argv.index("--smoke-test") + 1:]
        problems = smoke_test()
        text = "\n".join(problems) if problems else "OK"
        if rest:
            Path(rest[0]).write_text(text + "\n", encoding="utf-8")
        elif sys.stdout:
            print(text)
        return 1 if problems else 0
    from cvflow.ui.main import desktop

    desktop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
