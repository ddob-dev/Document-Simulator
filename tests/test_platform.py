"""Tests for platform-specific behavior (Linux/macOS support – v1.2 B)."""

from __future__ import annotations

import platform as platform_module
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from invoicebot.cli import app, _install_hint, _platform_name

runner = CliRunner()


# ---------------------------------------------------------------- _platform_name


def test_platform_name_windows():
    with patch("invoicebot.cli.platform.system", return_value="Windows"):
        name = _platform_name()
    assert "Windows" in name


def test_platform_name_macos():
    with patch("invoicebot.cli.platform.system", return_value="Darwin"), \
         patch("invoicebot.cli.platform.mac_ver", return_value=("14.4.0", "", "")):
        name = _platform_name()
    assert "macOS" in name
    assert "14.4" in name


def test_platform_name_linux():
    class FakeDistro(dict):
        pass

    with patch("invoicebot.cli.platform.system", return_value="Linux"), \
         patch(
             "invoicebot.cli.platform.freedesktop_os_release",
             return_value={"PRETTY_NAME": "Ubuntu 22.04 LTS"},
             create=True,
         ):
        name = _platform_name()
    assert "Ubuntu" in name


def test_platform_name_linux_without_freedesktop():
    """Older Python / non-systemd systems – fallback to 'Linux'."""
    def _raise():
        raise OSError("not a Linux desktop")

    with patch("invoicebot.cli.platform.system", return_value="Linux"), \
         patch(
             "invoicebot.cli.platform.freedesktop_os_release",
             side_effect=_raise,
             create=True,
         ):
        name = _platform_name()
    assert name == "Linux"


def test_platform_name_unknown():
    with patch("invoicebot.cli.platform.system", return_value="FreeBSD"):
        assert _platform_name() == "FreeBSD"


# ---------------------------------------------------------------- _install_hint


def test_install_hint_tesseract_per_platform():
    with patch("invoicebot.cli.platform.system", return_value="Windows"):
        assert "UB-Mannheim" in _install_hint("tesseract")
    with patch("invoicebot.cli.platform.system", return_value="Linux"):
        assert "apt install tesseract" in _install_hint("tesseract")
    with patch("invoicebot.cli.platform.system", return_value="Darwin"):
        assert "brew install tesseract" in _install_hint("tesseract")


def test_install_hint_poppler_per_platform():
    with patch("invoicebot.cli.platform.system", return_value="Windows"):
        assert "poppler-windows" in _install_hint("poppler")
    with patch("invoicebot.cli.platform.system", return_value="Linux"):
        assert "apt install poppler-utils" in _install_hint("poppler")
    with patch("invoicebot.cli.platform.system", return_value="Darwin"):
        assert "brew install poppler" in _install_hint("poppler")


def test_install_hint_ollama_per_platform():
    with patch("invoicebot.cli.platform.system", return_value="Windows"):
        assert "ollama.com/download/windows" in _install_hint("ollama")
    with patch("invoicebot.cli.platform.system", return_value="Linux"):
        assert "ollama.com/install.sh" in _install_hint("ollama")
    with patch("invoicebot.cli.platform.system", return_value="Darwin"):
        assert "brew install ollama" in _install_hint("ollama")


def test_install_hint_unknown_tool():
    with patch("invoicebot.cli.platform.system", return_value="Linux"):
        hint = _install_hint("nonexistent-tool")
    assert "TROUBLESHOOTING" in hint


# ---------------------------------------------------------------- doctor integration


def test_doctor_banner_contains_platform(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch("invoicebot.cli.platform.system", return_value="Linux"), \
         patch(
             "invoicebot.cli.platform.freedesktop_os_release",
             return_value={"PRETTY_NAME": "Ubuntu 22.04"},
             create=True,
         ):
        result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "Ubuntu" in result.output


def test_doctor_tesseract_hint_linux(tmp_path: Path, monkeypatch):
    """When Tesseract is missing on Linux, hint shows apt install."""
    monkeypatch.chdir(tmp_path)
    with patch("invoicebot.cli.platform.system", return_value="Linux"), \
         patch(
             "invoicebot.cli.platform.freedesktop_os_release",
             return_value={"PRETTY_NAME": "Ubuntu"},
             create=True,
         ), \
         patch("invoicebot.cli.is_tesseract_available", return_value=False):
        result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "apt install tesseract" in result.output


def test_doctor_tesseract_hint_windows(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch("invoicebot.cli.platform.system", return_value="Windows"), \
         patch("invoicebot.cli.platform.release", return_value="10"), \
         patch("invoicebot.cli.is_tesseract_available", return_value=False):
        result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "UB-Mannheim" in result.output


def test_doctor_poppler_hint_macos(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch("invoicebot.cli.platform.system", return_value="Darwin"), \
         patch("invoicebot.cli.platform.mac_ver", return_value=("14.4", "", "")), \
         patch("invoicebot.cli.is_poppler_available", return_value=False):
        result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "brew install poppler" in result.output


# ---------------------------------------------------------------- run.sh sanity


def test_run_sh_exists():
    """run.sh must be present in the repo root."""
    repo_root = Path(__file__).resolve().parent.parent
    run_sh = repo_root / "run.sh"
    assert run_sh.exists(), f"run.sh not found at {run_sh}"


def test_run_sh_has_shebang():
    """run.sh must start with #!/usr/bin/env bash."""
    repo_root = Path(__file__).resolve().parent.parent
    content = (repo_root / "run.sh").read_text(encoding="utf-8")
    assert content.startswith("#!/usr/bin/env bash"), (
        "run.sh must have '#!/usr/bin/env bash' shebang on the first line"
    )


def test_run_sh_mentions_invoicebot():
    """run.sh must invoke the invoicebot command."""
    repo_root = Path(__file__).resolve().parent.parent
    content = (repo_root / "run.sh").read_text(encoding="utf-8")
    assert "invoicebot" in content