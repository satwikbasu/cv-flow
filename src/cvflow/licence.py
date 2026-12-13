"""Offline licence check for the optional Pro add-on.

A token is ``base64url(payload_json) + "." + base64url(ed25519_signature_over_payload_bytes)``.
The app only holds the public key, so it can check a token but never make one.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from Crypto.Signature import eddsa

__all__ = [
    "BUY_URL", "PUBLIC_KEY", "SERVER_URL", "Licence", "LicenceError",
    "activate", "device_id", "load_saved", "save", "verify",
]

PUBLIC_KEY = "RjWrg4mTyGVMND2Oq9mUT3ZmUg6uJ4DB4bj3J1u15vs="
SERVER_URL = ""  # empty means Pro is not on sale yet
BUY_URL = ""

_TOKEN_FILE = "licence.token"  # noqa: S105 (a file name)
_DEVICE_FILE = "device.id"


class LicenceError(Exception):
    """``str(exc)`` is a sentence that is ready to show."""


@dataclass(frozen=True)
class Licence:
    id: str
    plan: str
    issued: date
    expires: date | None


def _unb64(text: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError) as exc:
        raise LicenceError("This licence code is damaged. Copy it again in full.") from exc


def _date(value: Any) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise LicenceError("This licence code is damaged. Copy it again in full.") from exc


def verify(
    token: str, *, public_key: str | None = None, today: Callable[[], date] = date.today
) -> Licence:
    payload_b64, dot, sig_b64 = token.strip().partition(".")
    if not dot:
        raise LicenceError("This licence code is damaged. Copy it again in full.")
    payload, sig = _unb64(payload_b64), _unb64(sig_b64)
    try:
        key = eddsa.import_public_key(_unb64(public_key or PUBLIC_KEY))
        eddsa.new(key, "rfc8032").verify(payload, sig)
    except (ValueError, TypeError) as exc:
        raise LicenceError("This licence code is not valid.") from exc
    try:
        data = json.loads(payload)
    except ValueError as exc:
        raise LicenceError("This licence code is damaged. Copy it again in full.") from exc
    if not isinstance(data, dict) or data.get("v") != 1:
        raise LicenceError("This licence code is from a newer version. Update cv-flow.")
    lic = Licence(
        id=str(data.get("id", "")),
        plan=str(data.get("plan", "")),
        issued=_date(data.get("issued")),
        expires=None if data.get("expires") is None else _date(data["expires"]),
    )
    if lic.expires is not None and lic.expires < today():
        raise LicenceError(f"This licence ended on {lic.expires.isoformat()}.")
    return lic


def _write_private(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(0o600)  # a no-op on Windows
    os.replace(tmp, path)


def device_id(home: Path) -> str:
    path = Path(home) / _DEVICE_FILE
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    new = uuid.uuid4().hex
    _write_private(path, new)
    return new


def save(home: Path, token: str) -> None:
    _write_private(Path(home) / _TOKEN_FILE, token.strip())


def load_saved(home: Path) -> str | None:
    path = Path(home) / _TOKEN_FILE
    return path.read_text(encoding="utf-8").strip() or None if path.exists() else None


def _post_json(url: str, body: dict[str, str]) -> dict[str, Any]:
    from urllib.error import HTTPError, URLError
    from urllib.request import Request, urlopen

    from cvflow import __version__

    req = Request(  # noqa: S310 (https by config)
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": f"cv-flow/{__version__}"},
    )
    try:
        with urlopen(req, timeout=30) as resp:  # noqa: S310
            out = json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            message = str(json.loads(exc.read().decode("utf-8")).get("message", ""))
        except ValueError:
            message = ""
        raise LicenceError(
            message or f"The licence server answered with an error ({exc.code})."
        ) from exc
    except (URLError, OSError, ValueError) as exc:
        raise LicenceError(
            "Could not reach the licence server. Check your internet connection."
        ) from exc
    return out if isinstance(out, dict) else {}


def activate(
    payment_id: str,
    email: str,
    device: str,
    *,
    post: Callable[[str, dict[str, str]], dict[str, Any]] = _post_json,
) -> str:
    """Trade a payment id and email for a signed token. The caller saves it after verifying."""
    if not SERVER_URL:
        raise LicenceError("Pro is coming soon. It is not on sale yet.")
    reply = post(
        SERVER_URL.rstrip("/") + "/activate",
        {"payment_id": payment_id.strip(), "email": email.strip(), "device": device},
    )
    token = reply.get("token")
    if not isinstance(token, str) or not token:
        raise LicenceError("The licence server did not send a licence.")
    return token
