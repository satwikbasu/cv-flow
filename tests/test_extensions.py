import base64
import io
import json
import sys
import zipfile
from datetime import date
from pathlib import Path

import pytest
from Crypto.PublicKey import ECC
from Crypto.Signature import eddsa

from cvflow import extensions, licence
from cvflow.extensions import BundleError, install_bundle

KEY = ECC.generate(curve="Ed25519")
PUB = base64.urlsafe_b64encode(KEY.public_key().export_key(format="raw")).decode()


def _sign(data: bytes) -> bytes:
    return eddsa.new(KEY, "rfc8032").sign(data)


def _zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, body in files.items():
            zf.writestr(name, body)
    return buf.getvalue()


GOOD = {
    "cvflow_pro/VERSION": "1.2.0",
    "cvflow_pro/__init__.py": "def extension():\n    return 'EXT'\n",
}


def test_install_unpacks_to_versioned_folder(tmp_path: Path) -> None:
    z = _zip(GOOD)
    dest = install_bundle(z, _sign(z), tmp_path, public_key=PUB)
    assert dest == tmp_path / "pro" / "1.2.0" and (dest / "cvflow_pro" / "VERSION").exists()
    assert [p.name for p in (tmp_path / "pro").iterdir()] == ["1.2.0"]


def test_bad_signature_touches_nothing(tmp_path: Path) -> None:
    z = _zip(GOOD)
    with pytest.raises(BundleError):
        install_bundle(z + b"x", _sign(z), tmp_path, public_key=PUB)
    assert not (tmp_path / "pro").exists()


@pytest.mark.parametrize("bad", ["../evil.py", "/abs.py", "a/../../b.py", "C:/x.py"])
def test_unsafe_paths_are_refused(tmp_path: Path, bad: str) -> None:
    z = _zip({**GOOD, bad: "x"})
    with pytest.raises(BundleError, match="unsafe"):
        install_bundle(z, _sign(z), tmp_path, public_key=PUB)
    assert not (tmp_path / "pro").exists()


def _licence(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raw = json.dumps({"v": 1, "id": "p", "plan": "pro", "issued": "2026-01-01", "expires": None})
    b = lambda x: base64.urlsafe_b64encode(x).decode().rstrip("=")  # noqa: E731
    licence.save(home, f"{b(raw.encode())}.{b(_sign(raw.encode()))}")
    monkeypatch.setattr(licence, "PUBLIC_KEY", PUB)
    monkeypatch.setattr(
        licence, "verify",
        lambda t, _v=licence.verify: _v(t, public_key=PUB, today=lambda: date(2026, 12, 13)),
    )


def test_load_needs_licence_and_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert extensions.load(tmp_path) is None
    _licence(tmp_path, monkeypatch)
    assert extensions.load(tmp_path) is None  # licence but no bundle
    for version in ("1.2.0", "1.10.0"):
        z = _zip({**GOOD, "cvflow_pro/VERSION": version,
                  "cvflow_pro/__init__.py": f"def extension():\n    return {version!r}\n"})
        install_bundle(z, _sign(z), tmp_path, public_key=PUB)
    try:
        assert extensions.load(tmp_path) == "1.10.0"  # highest version wins, not "1.2.0"
    finally:
        sys.modules.pop("cvflow_pro", None)


def test_broken_bundle_is_reported_not_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _licence(tmp_path, monkeypatch)
    z = _zip({**GOOD, "cvflow_pro/__init__.py": "raise RuntimeError('boom')\n"})
    install_bundle(z, _sign(z), tmp_path, public_key=PUB)
    try:
        assert extensions.load(tmp_path) is None
        assert extensions.load_error
    finally:
        sys.modules.pop("cvflow_pro", None)


def test_expired_licence_sets_the_reason(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _licence(tmp_path, monkeypatch)

    def expired(_t: str) -> None:
        raise licence.LicenceError("This licence ended on 01 Jan 2026.")

    monkeypatch.setattr(licence, "verify", expired)
    assert extensions.load(tmp_path) is None
    assert extensions.load_error == "This licence ended on 01 Jan 2026."
