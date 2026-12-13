import os
import stat
import sys
from pathlib import Path

import pytest

from cvflow.config import load_config
from cvflow.home import data_home, prepare


def test_env_wins(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CVFLOW_HOME", str(tmp_path / "h"))
    assert data_home() == tmp_path / "h"


@pytest.mark.skipif(sys.platform != "linux", reason="XDG rules")
def test_linux_xdg(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("CVFLOW_HOME", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert data_home() == tmp_path / "cv-flow"
    monkeypatch.delenv("XDG_DATA_HOME")
    assert data_home() == Path.home() / ".local" / "share" / "cv-flow"


def test_prepare_seeds_once_and_never_overwrites(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CVFLOW_TECTONIC_DIR", str(tmp_path / "bin"))
    monkeypatch.setenv("PATH", "/usr/bin")
    home = prepare(tmp_path / "home")
    assert Path.cwd() == home.resolve()
    assert os.environ["PATH"].startswith(str(tmp_path / "bin") + os.pathsep)
    cfg = load_config(home / "config.yaml")
    assert cfg.telegram is None and cfg.discovery.sites == ["feeds"]
    assert cfg.discovery.max_distill_per_cohort == 20
    assert (home / "resume.template" / "master.tex").exists()
    assert (home / "config.example.yaml").exists()
    if sys.platform != "win32":
        assert stat.S_IMODE((home / "config.yaml").stat().st_mode) == 0o600
        assert stat.S_IMODE(home.stat().st_mode) == 0o700
    (home / "config.yaml").write_text("mine", encoding="utf-8")
    (home / "resume.template" / "master.tex").write_text("mine", encoding="utf-8")
    prepare(home)
    assert (home / "config.yaml").read_text(encoding="utf-8") == "mine"
    assert (home / "resume.template" / "master.tex").read_text(encoding="utf-8") == "mine"
