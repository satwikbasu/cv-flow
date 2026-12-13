"""The add-on interface, and the loader for the signed Pro bundle.

A bundle is ``cvflow_pro-<version>.zip`` plus a signature over its bytes. It is checked with the
same public key as licences, unpacked to ``<home>/pro/<version>/`` and imported from there.
"""

from __future__ import annotations

import base64
import binascii
import importlib
import io
import logging
import re
import shutil
import sys
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Protocol

from Crypto.Signature import eddsa

from cvflow import licence
from cvflow.plan import Limits

if TYPE_CHECKING:  # flet is only needed once the UI runs
    import flet as ft

__all__ = ["BundleError", "Extension", "Page", "install_bundle", "load", "load_error"]

log = logging.getLogger("cvflow.extensions")

# Why the last load() found a bundle but could not use it (None when all is well).
load_error: str | None = None

_VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.+_-]*$")


class BundleError(Exception):
    """``str(exc)`` is a sentence that is ready to show."""


@dataclass(frozen=True)
class Page:
    id: str
    label: str
    icon: str
    build: Callable[[Any], ft.Control]


class Extension(Protocol):
    name: str
    limits: Limits

    def pages(self, app: Any) -> list[Page]: ...
    def job_actions(self, app: Any, job: Any) -> list[ft.Control]: ...
    def resume_actions(self, app: Any) -> list[ft.Control]: ...
    def tick(self, state: Any) -> None: ...  # hourly, with the shared ui State
    # ``cruxes`` maps job_id to the stored facts about that job.
    def group(
        self, jobs: list[Any], cruxes: dict[str, dict[str, Any]]
    ) -> list[tuple[str, list[Any]]]: ...


def _signature_bytes(sig: bytes) -> bytes:
    if len(sig) == 64:
        return sig
    try:
        return base64.urlsafe_b64decode(sig.strip() + b"=" * (-len(sig.strip()) % 4))
    except (binascii.Error, ValueError) as exc:
        raise BundleError("The Pro download is damaged. Download it again.") from exc


def _safe_name(name: str) -> bool:
    p = PurePosixPath(name)
    return not (
        "\\" in name or p.is_absolute() or ".." in p.parts or re.match(r"^[A-Za-z]:", name)
    )


def install_bundle(
    zip_bytes: bytes, sig: bytes, home: Path, public_key: str | None = None
) -> Path:
    """Verify, then unpack to ``<home>/pro/<version>/``. Nothing is written if the check fails."""
    try:
        key = eddsa.import_public_key(base64.urlsafe_b64decode(public_key or licence.PUBLIC_KEY))
        eddsa.new(key, "rfc8032").verify(zip_bytes, _signature_bytes(sig))
    except (ValueError, TypeError) as exc:
        raise BundleError(
            "The Pro download could not be verified, so it was not installed."
        ) from exc
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise BundleError("The Pro download is damaged. Download it again.") from exc
    with zf:
        names = zf.namelist()
        if not all(_safe_name(n) for n in names):
            raise BundleError("The Pro download has unsafe file names, so it was not installed.")
        try:
            version = zf.read("cvflow_pro/VERSION").decode("utf-8").strip()
        except KeyError as exc:
            raise BundleError("The Pro download has no version, so it was not installed.") from exc
        if not _VERSION_RE.match(version):
            raise BundleError("The Pro download has a bad version, so it was not installed.")
        pro = Path(home) / "pro"
        pro.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(dir=pro, prefix=".unpack-"))
        try:
            zf.extractall(tmp)
            dest = pro / version
            if dest.exists():
                shutil.rmtree(dest)
            tmp.replace(dest)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    return dest


def _version_key(path: Path) -> tuple[Any, ...]:
    return tuple(int(x) if x.isdigit() else -1 for x in re.split(r"[.+_-]", path.name))


def load(home: Path) -> Extension | None:
    """The installed add-on, or None without a valid licence or bundle. Never raises."""
    global load_error
    load_error = None
    token = licence.load_saved(home)
    if token is None:
        return None
    try:
        licence.verify(token)
    except licence.LicenceError as exc:
        load_error = str(exc)
        return None
    pro = Path(home) / "pro"
    found = pro.iterdir() if pro.is_dir() else []
    bundles = [p for p in found if p.is_dir() and not p.name.startswith(".")]
    if not bundles:
        return None
    newest = max(bundles, key=_version_key)
    path = str(newest)
    if path not in sys.path:
        sys.path.insert(0, path)
    try:
        sys.modules.pop("cvflow_pro", None)
        module = importlib.import_module("cvflow_pro")
        ext: Extension = module.extension()
        return ext
    except Exception as exc:  # noqa: BLE001 (a broken add-on must not stop the app)
        log.warning("could not load the Pro add-on from %s: %s", newest, exc)
        load_error = "Pro is installed but could not start. Try installing it again."
        return None
