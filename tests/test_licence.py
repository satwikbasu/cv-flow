import base64
import json
from datetime import date
from pathlib import Path

import pytest
from Crypto.PublicKey import ECC
from Crypto.Signature import eddsa

from cvflow import licence
from cvflow.licence import LicenceError, verify


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _make(payload: dict[str, object], key: ECC.EccKey | None = None) -> tuple[str, str]:
    key = key or ECC.generate(curve="Ed25519")
    raw = json.dumps(payload).encode()
    sig = eddsa.new(key, "rfc8032").sign(raw)
    pub = _b64(key.public_key().export_key(format="raw"))
    return f"{_b64(raw)}.{_b64(sig)}", pub


GOOD = {"v": 1, "id": "p1", "plan": "pro", "issued": "2026-12-01", "expires": None}
TODAY = lambda: date(2026, 12, 13)  # noqa: E731


def test_valid_token() -> None:
    token, pub = _make(GOOD)
    lic = verify(token, public_key=pub, today=TODAY)
    assert (lic.id, lic.plan, lic.expires) == ("p1", "pro", None)


def test_expired_and_bad_tokens_are_refused() -> None:
    token, pub = _make({**GOOD, "expires": "2026-12-12"})
    with pytest.raises(LicenceError, match="ended"):
        verify(token, public_key=pub, today=TODAY)
    token, pub = _make({**GOOD, "v": 2})
    with pytest.raises(LicenceError, match="newer"):
        verify(token, public_key=pub, today=TODAY)
    token, _ = _make(GOOD)
    _, other = _make(GOOD)
    with pytest.raises(LicenceError, match="not valid"):  # signed by someone else
        verify(token, public_key=other, today=TODAY)
    for junk in ("", "abc", "a.b", "!!!.???"):
        with pytest.raises(LicenceError):
            verify(junk, public_key=other, today=TODAY)


def test_built_in_key_is_a_real_ed25519_key() -> None:
    token, _ = _make(GOOD)
    with pytest.raises(LicenceError, match="not valid"):
        verify(token, today=TODAY)  # signed with a different key than the built-in one


def test_device_id_and_saved_token_persist(tmp_path: Path) -> None:
    assert licence.load_saved(tmp_path) is None
    d = licence.device_id(tmp_path)
    assert d and licence.device_id(tmp_path) == d
    licence.save(tmp_path, " tok ")
    assert licence.load_saved(tmp_path) == "tok"


def test_activate(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(LicenceError, match="coming soon"):
        licence.activate("p", "a@b.test", "d")
    monkeypatch.setattr(licence, "SERVER_URL", "https://lic.example.test")
    seen: list[tuple[str, dict[str, str]]] = []

    def post(url: str, body: dict[str, str]) -> dict[str, object]:
        seen.append((url, body))
        return {"token": "T"}

    assert licence.activate("p", "a@b.test", "d", post=post) == "T"
    assert seen[0][0] == "https://lic.example.test/activate"
    with pytest.raises(LicenceError, match="refunded"):
        licence.activate("p", "a@b.test", "d", post=lambda *_: {"error": "refunded"})
