"""CLI tests for `invoicebot fetch`."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from invoicebot.cli import app
from invoicebot.fetchers import FetchResult

runner = CliRunner()


def test_fetch_no_config_exits_3(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["fetch"])
    assert result.exit_code == 3
    assert "IMAP required" in result.output or "not configured" in result.output


def test_fetch_dry_run_summary(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")

    fake = FetchResult(
        downloaded=[Path("a.pdf"), Path("b.pdf")],
        skipped=[("c.pdf", "already processed")],
        emails_scanned=3,
        emails_matched=2,
    )
    with patch("invoicebot.cli.fetch_invoices", return_value=fake):
        # Need imap.user set; patch get_config
        with patch("invoicebot.cli.get_config") as mock_cfg:
            from invoicebot.config import AppConfig
            cfg = AppConfig()
            cfg.imap.user = "x@example.com"
            mock_cfg.return_value = cfg

            result = runner.invoke(app, ["fetch", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert "Emails scanned" in result.output
    assert "3" in result.output


def test_fetch_error_exit_code(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")

    with patch(
        "invoicebot.cli.fetch_invoices",
        side_effect=__import__(
            "invoicebot.fetchers", fromlist=["FetchError"]
        ).FetchError("boom"),
    ):
        with patch("invoicebot.cli.get_config") as mock_cfg:
            from invoicebot.config import AppConfig
            cfg = AppConfig()
            cfg.imap.user = "x@example.com"
            mock_cfg.return_value = cfg

            result = runner.invoke(app, ["fetch"])

    assert result.exit_code == 3