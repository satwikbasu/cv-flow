"""Where the app keeps its files, and first-run setup of that folder."""

from __future__ import annotations

import contextlib
import os
import sys
from importlib import resources
from pathlib import Path

__all__ = ["data_home", "prepare"]


def data_home() -> Path:
    if env := os.environ.get("CVFLOW_HOME"):
        return Path(env)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "cv-flow"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "cv-flow"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / "cv-flow"


def _copy_missing(src: object, dest: Path) -> None:
    """Copy a packaged file or folder, never overwriting what is already there."""
    if src.is_dir():  # type: ignore[attr-defined]
        dest.mkdir(exist_ok=True)
        for child in src.iterdir():  # type: ignore[attr-defined]
            _copy_missing(child, dest / child.name)
    elif not dest.exists():
        dest.write_bytes(src.read_bytes())  # type: ignore[attr-defined]


def _tectonic_dir() -> str | None:
    if env := os.environ.get("CVFLOW_TECTONIC_DIR"):
        return env
    bundle = getattr(sys, "_MEIPASS", None)
    return str(Path(bundle) / "bin") if getattr(sys, "frozen", False) and bundle else None


def prepare(home: Path) -> Path:
    """Create ``home``, seed it from the package without overwriting anything, and work in it."""
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        home.chmod(0o700)  # a no-op on Windows
    data = resources.files("cvflow") / "data"
    config = home / "config.yaml"
    if not config.exists():
        config.write_bytes((data / "app-config.yaml").read_bytes())
        config.chmod(0o600)
    _copy_missing(data / "resume.template", home / "resume.template")
    _copy_missing(data / "config.example.yaml", home / "config.example.yaml")
    os.chdir(home)
    if tectonic := _tectonic_dir():
        os.environ["PATH"] = tectonic + os.pathsep + os.environ.get("PATH", "")
    return home
