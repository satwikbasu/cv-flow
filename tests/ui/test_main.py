"""Starting up: one desktop per folder, logs without secrets, and the command line."""

from __future__ import annotations

import logging

import pytest

from cvflow import cli
from cvflow.app.logs import configure_logging
from cvflow.ui import main as ui


def test_a_second_start_for_the_same_folder_gets_a_clear_message(tmp_path):
    held = ui.hold_home(tmp_path)
    try:
        with pytest.raises(SystemExit) as exc:
            ui.hold_home(tmp_path)
        assert "already open" in str(exc.value)
        other = tmp_path / "other"
        other.mkdir()
        ui.hold_home(other).close()  # a different folder is fine
    finally:
        held.close()
    ui.hold_home(tmp_path).close()  # released once the first one is gone


def test_the_log_file_hides_secrets(tmp_path):
    root = logging.getLogger()
    saved, level = root.handlers[:], root.level
    log_file = tmp_path / "logs" / "app.log"
    configure_logging(["sk-secret-123"], file=log_file)
    logging.getLogger("cvflow.test").warning("calling with key sk-secret-123 now")
    for h in logging.getLogger().handlers:
        h.flush()
    text = log_file.read_text(encoding="utf-8")
    for h in root.handlers:
        h.close()
    root.handlers[:], root.level = saved, level
    assert "[redacted]" in text and "sk-secret-123" not in text


def test_loopback_hosts_are_not_warned_about():
    assert ui._is_loopback("127.0.0.1") and ui._is_loopback("localhost")
    assert not ui._is_loopback("0.0.0.0")  # noqa: S104


def test_cli_routes_app_and_serve(monkeypatch):
    seen: list[tuple] = []
    monkeypatch.setattr(ui, "serve", lambda host, port: seen.append(("serve", host, port)))
    monkeypatch.setattr(ui, "set_password", lambda: seen.append(("pw",)))
    cli.main(["serve", "--host", "0.0.0.0", "--port", "9000"])  # noqa: S104
    cli.main(["serve", "--set-password"])
    assert seen == [("serve", "0.0.0.0", 9000), ("pw",)]  # noqa: S104
