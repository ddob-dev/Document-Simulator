"""Tests for invoicebot.fetchers.imap_fetcher."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from invoicebot.config import AppConfig
from invoicebot.fetchers import FetchError, fetch_invoices


# ---------------------------------------------------------------- helpers


class MockAttachment:
    def __init__(self, filename: str, payload: bytes):
        self.filename = filename
        self.payload = payload


class MockMessage:
    def __init__(self, uid: str, subject: str, from_: str, attachments):
        self.uid = uid
        self.subject = subject
        self.from_ = from_
        self.attachments = attachments


def _cfg(user: str = "test@example.com") -> AppConfig:
    cfg = AppConfig()
    cfg.imap.user = user
    cfg.imap.host = "imap.example.com"
    cfg.imap.port = 993
    cfg.imap.processed_folder = "Processed"
    return cfg


@pytest.fixture()
def fake_pdf() -> bytes:
    return b"%PDF-1.4 fake invoice content \x00\x01\x02"


# ---------------------------------------------------------------- pre-flight


def test_not_installed_raises(tmp_path: Path):
    with patch("invoicebot.fetchers.imap_fetcher.MailBox", None):
        with pytest.raises(FetchError, match="imap-tools"):
            fetch_invoices(_cfg(), tmp_path)


def test_no_user_raises(tmp_path: Path):
    cfg = AppConfig()  # imap.user == ""
    with pytest.raises(FetchError, match="not configured"):
        fetch_invoices(cfg, tmp_path)


def test_no_password_raises(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("SMARTDOC_IMAP__PASSWORD", raising=False)
    with pytest.raises(FetchError, match="password not found"):
        fetch_invoices(_cfg(), tmp_path, )


# ---------------------------------------------------------------- happy path


def test_downloads_pdf(tmp_path: Path, fake_pdf: bytes, monkeypatch):
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")

    msg = MockMessage(
        uid="101",
        subject="Invoice for March",
        from_="supplier@example.com",
        attachments=[MockAttachment("invoice.pdf", fake_pdf)],
    )

    mock_mb = MagicMock()
    mock_mb.fetch.return_value = [msg]
    mock_mb.folder.list.return_value = []

    with patch("invoicebot.fetchers.imap_fetcher.MailBox") as MockMB:
        MockMB.return_value.login.return_value.__enter__.return_value = mock_mb
        result = fetch_invoices(_cfg(), tmp_path)

    assert len(result.downloaded) == 1
    saved = result.downloaded[0]
    assert saved.exists()
    assert saved.read_bytes() == fake_pdf
    assert result.emails_scanned == 1
    assert result.emails_matched == 1
    assert result.errors == []


def test_skips_already_processed(tmp_path: Path, fake_pdf: bytes, monkeypatch):
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")
    monkeypatch.chdir(tmp_path)

    # Simulate a doc_id already in processed/
    doc_id = hashlib.sha256(fake_pdf).hexdigest()[:16]
    processed = tmp_path / "processed"
    processed.mkdir()
    (processed / f"{doc_id}.json").write_text("{}", encoding="utf-8")

    msg = MockMessage(
        uid="101",
        subject="Invoice",
        from_="supplier@example.com",
        attachments=[MockAttachment("invoice.pdf", fake_pdf)],
    )
    mock_mb = MagicMock()
    mock_mb.fetch.return_value = [msg]

    with patch("invoicebot.fetchers.imap_fetcher.MailBox") as MockMB:
        MockMB.return_value.login.return_value.__enter__.return_value = mock_mb
        result = fetch_invoices(_cfg(), tmp_path / "inbox")

    assert result.downloaded == []
    assert any("already processed" in reason for _, reason in result.skipped)
    assert result.emails_matched == 1


def test_sender_filter(tmp_path: Path, fake_pdf: bytes, monkeypatch):
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")

    msg = MockMessage(
        uid="101",
        subject="Invoice",
        from_="spam@bad.com",
        attachments=[MockAttachment("invoice.pdf", fake_pdf)],
    )
    mock_mb = MagicMock()
    mock_mb.fetch.return_value = [msg]

    cfg = _cfg()
    cfg.imap.filter_from = ["supplier@example.com"]

    with patch("invoicebot.fetchers.imap_fetcher.MailBox") as MockMB:
        MockMB.return_value.login.return_value.__enter__.return_value = mock_mb
        result = fetch_invoices(cfg, tmp_path)

    assert result.downloaded == []
    assert any("sender" in reason for _, reason in result.skipped)
    assert result.emails_matched == 0


def test_no_pdf_attachments(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")

    msg = MockMessage(
        uid="101",
        subject="Invoice",
        from_="supplier@example.com",
        attachments=[MockAttachment("photo.jpg", b"jpegdata")],
    )
    mock_mb = MagicMock()
    mock_mb.fetch.return_value = [msg]

    with patch("invoicebot.fetchers.imap_fetcher.MailBox") as MockMB:
        MockMB.return_value.login.return_value.__enter__.return_value = mock_mb
        result = fetch_invoices(_cfg(), tmp_path)

    assert result.downloaded == []
    assert any("no PDF" in reason for _, reason in result.skipped)


def test_dry_run_does_not_write(tmp_path: Path, fake_pdf: bytes, monkeypatch):
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")

    msg = MockMessage(
        uid="101", subject="Invoice", from_="supplier@example.com",
        attachments=[MockAttachment("invoice.pdf", fake_pdf)],
    )
    mock_mb = MagicMock()
    mock_mb.fetch.return_value = [msg]

    with patch("invoicebot.fetchers.imap_fetcher.MailBox") as MockMB:
        MockMB.return_value.login.return_value.__enter__.return_value = mock_mb
        result = fetch_invoices(_cfg(), tmp_path, dry_run=True)

    assert len(result.downloaded) == 1
    # File must NOT be written
    assert list((tmp_path).glob("*.pdf")) == []
    # No mark_seen, no move
    mock_mb.flag.assert_not_called()
    mock_mb.move.assert_not_called()


def test_marks_read_and_moves(tmp_path: Path, fake_pdf: bytes, monkeypatch):
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")

    msg = MockMessage(
        uid="101", subject="Invoice", from_="supplier@example.com",
        attachments=[MockAttachment("invoice.pdf", fake_pdf)],
    )
    mock_mb = MagicMock()
    mock_mb.fetch.return_value = [msg]

    with patch("invoicebot.fetchers.imap_fetcher.MailBox") as MockMB:
        MockMB.return_value.login.return_value.__enter__.return_value = mock_mb
        fetch_invoices(_cfg(), tmp_path)

    mock_mb.flag.assert_called_once_with(["101"], "\\Seen", True)
    mock_mb.move.assert_called_once_with(["101"], "Processed")


def test_no_mark_read_no_move(tmp_path: Path, fake_pdf: bytes, monkeypatch):
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")

    msg = MockMessage(
        uid="101", subject="Invoice", from_="supplier@example.com",
        attachments=[MockAttachment("invoice.pdf", fake_pdf)],
    )
    mock_mb = MagicMock()
    mock_mb.fetch.return_value = [msg]

    with patch("invoicebot.fetchers.imap_fetcher.MailBox") as MockMB:
        MockMB.return_value.login.return_value.__enter__.return_value = mock_mb
        fetch_invoices(_cfg(), tmp_path, mark_as_read=False, move_to_processed=False)

    mock_mb.flag.assert_not_called()
    mock_mb.move.assert_not_called()


def test_multiple_attachments_per_email(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")
    pdf1 = b"%PDF-1.4 content A"
    pdf2 = b"%PDF-1.4 content B"

    msg = MockMessage(
        uid="101", subject="Invoices batch", from_="supplier@example.com",
        attachments=[
            MockAttachment("a.pdf", pdf1),
            MockAttachment("b.pdf", pdf2),
        ],
    )
    mock_mb = MagicMock()
    mock_mb.fetch.return_value = [msg]

    with patch("invoicebot.fetchers.imap_fetcher.MailBox") as MockMB:
        MockMB.return_value.login.return_value.__enter__.return_value = mock_mb
        result = fetch_invoices(_cfg(), tmp_path)

    assert len(result.downloaded) == 2


def test_filename_collision_gets_suffix(tmp_path: Path, fake_pdf: bytes, monkeypatch):
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")
    # Pre-create a file with same name
    (tmp_path / "invoice.pdf").write_bytes(b"other content")
    msg = MockMessage(
        uid="101", subject="Invoice", from_="supplier@example.com",
        attachments=[MockAttachment("invoice.pdf", fake_pdf)],
    )
    mock_mb = MagicMock()
    mock_mb.fetch.return_value = [msg]

    with patch("invoicebot.fetchers.imap_fetcher.MailBox") as MockMB:
        MockMB.return_value.login.return_value.__enter__.return_value = mock_mb
        result = fetch_invoices(_cfg(), tmp_path)

    assert len(result.downloaded) == 1
    assert result.downloaded[0].name == "invoice_1.pdf"


def test_connection_failure_raises(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SMARTDOC_IMAP__PASSWORD", "secret")

    with patch("invoicebot.fetchers.imap_fetcher.MailBox") as MockMB:
        MockMB.return_value.login.side_effect = RuntimeError("auth failed")
        with pytest.raises(FetchError, match="connection/login failed"):
            fetch_invoices(_cfg(), tmp_path)