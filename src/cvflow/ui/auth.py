"""The server password: a scrypt hash, a global throttle and 7-day browser sessions.

Only hashes are stored, in ``<home>/server.json`` (mode 0600). A browser keeps a random token;
the server keeps its SHA-256.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import json
import os
import secrets
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

__all__ = ["MAX_TRIES", "SESSION_DAYS", "WAIT_SECONDS", "ServerAuth", "hash_password"]

MAX_TRIES = 5
WAIT_SECONDS = 60
SESSION_DAYS = 7
_N, _R, _P = 2**14, 8, 1


def hash_password(password: str, salt: bytes | None = None) -> str:
    """``scrypt$salt$hash`` (both base64)."""
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def _matches(password: str, stored: str) -> bool:
    try:
        _, salt, _digest = stored.split("$")
        again = hash_password(password, base64.b64decode(salt))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(again.encode(), stored.encode())


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class ServerAuth:
    """Password check with one throttle for the whole server, and browser session tokens."""

    def __init__(self, home: Path, clock: Callable[[], float] = time.time) -> None:
        self._path = Path(home) / "server.json"
        self._clock = clock
        self._lock = threading.Lock()
        self._fails = 0
        self._locked_until = 0.0

    def _read(self) -> dict[str, Any]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write(self, data: dict[str, Any]) -> None:
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix="server.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        with contextlib.suppress(OSError):
            Path(tmp).chmod(0o600)
        os.replace(tmp, self._path)

    def has_password(self) -> bool:
        return bool(self._read().get("password"))

    def set_password(self, password: str) -> None:
        """Store a new password and sign every browser out."""
        with self._lock:
            self._write({"password": hash_password(password), "sessions": {}})

    def create_first_password(self) -> str | None:
        """On the first start: make a password, store its hash, return it once. Else None."""
        if self.has_password():
            return None
        password = secrets.token_urlsafe(12)
        self.set_password(password)
        return password

    def wait_left(self) -> int:
        """Seconds until another try is allowed, 0 when open."""
        return max(0, int(self._locked_until - self._clock() + 0.999))

    def check(self, password: str) -> tuple[bool, int]:
        """(ok, seconds to wait). Five wrong tries lock everyone out for a minute."""
        with self._lock:
            if (wait := self.wait_left()) > 0:
                return False, wait
            stored = self._read().get("password", "")
            if stored and _matches(password, stored):
                self._fails = 0
                return True, 0
            self._fails += 1
            if self._fails >= MAX_TRIES:
                self._fails = 0
                self._locked_until = self._clock() + WAIT_SECONDS
                return False, WAIT_SECONDS
            return False, 0

    def new_session(self) -> str:
        """A token for the browser to keep. Only its hash is stored."""
        token = secrets.token_urlsafe(32)
        with self._lock:
            data = self._read()
            now = self._clock()
            live = {h: t for h, t in data.get("sessions", {}).items() if t > now}
            live[_token_hash(token)] = now + SESSION_DAYS * 86400
            data["sessions"] = live
            self._write(data)
        return token

    def valid(self, token: str | None) -> bool:
        if not token:
            return False
        expires = self._read().get("sessions", {}).get(_token_hash(token), 0)
        return bool(expires > self._clock())

    def end_session(self, token: str | None) -> None:
        with self._lock:
            data = self._read()
            if token and data.get("sessions", {}).pop(_token_hash(token), None) is not None:
                self._write(data)
