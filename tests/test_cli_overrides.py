"""Tests for process CLI overrides (v1.2 C)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from invoicebot.cli import app
from invoicebot.extractors import DocumentResult, OCRResult
from invoicebot.models import Contract, Invoice
from invoicebot.simulator import generate

runner = CliRunner()


# ---------------------------------------------------------------- helpers


def _make_invoice_result(
    gt: dict,
    *,
    model: str = "fake-model",
    prompt_version: str = "invoice_v1.0",
    temperature: float = 0.0,
) -> DocumentResult:
    return DocumentResult(
        document=Invoice(**gt),
        doc_type="invoice",
        raw_response=json.dumps(gt),
        model=model,
        prompt_version=prompt_version,
        duration_ms=100,
        retries=0,
        fallback_used=False,
        temperature=temperature,
    )


def _prepare_invoice_inbox(tmp_path: Path) -> tuple[Path, dict]:
    """Generate 1 invoice, copy to inbox, return (pdf_path, gt)."""
    generate(count=1, out_dir=tmp_path / "sim", seed=42)
    pdf = next((tmp_path / "sim" / "pdf").glob("RAC-*.pdf"))
    gt = json.loads(
        (tmp_path / "sim" / "ground_truth" / f"{pdf.stem}.json").read_text(
            encoding="utf-8"
        )
    )
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    shutil.copy(pdf, inbox / pdf.name)
    return inbox / pdf.name, gt


def _common_llm_patches():
    """Context managers that make the test independent of a running Ollama."""
    return (
        patch("invoicebot.cli.is_ollama_available", return_value=True),
        patch("invoicebot.cli.has_model", return_value=True),
        patch("invoicebot.cli.warm_up_llm", return_value=0),
    )


# ---------------------------------------------------------------- --model


def test_model_override_passed_to_extract(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_invoice_inbox(tmp_path)

    p1, p2, p3 = _common_llm_patches()
    with p1, p2, p3, patch(
        "invoicebot.cli.extract_document",
        return_value=_make_invoice_result(gt, model="llama3.1:8b"),
    ) as mock_extract:
        result = runner.invoke(
            app,
            ["process", "inbox", "--doc-type", "invoice",
             "--model", "llama3.1:8b"],
        )

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()
    assert mock_extract.call_args.kwargs["model"] == "llama3.1:8b"


def test_model_override_recorded_in_json(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_invoice_inbox(tmp_path)

    p1, p2, p3 = _common_llm_patches()
    with p1, p2, p3, patch(
        "invoicebot.cli.extract_document",
        return_value=_make_invoice_result(gt, model="llama3.1:8b"),
    ):
        runner.invoke(
            app,
            ["process", "inbox", "--doc-type", "invoice",
             "--model", "llama3.1:8b"],
        )

    record = json.loads(
        next((tmp_path / "processed").glob("*.json")).read_text(encoding="utf-8")
    )
    assert record["llm"]["model"] == "llama3.1:8b"


# ---------------------------------------------------------------- --temperature


def test_temperature_override_passed_to_extract(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_invoice_inbox(tmp_path)

    p1, p2, p3 = _common_llm_patches()
    with p1, p2, p3, patch(
        "invoicebot.cli.extract_document",
        return_value=_make_invoice_result(gt, temperature=0.5),
    ) as mock_extract:
        result = runner.invoke(
            app,
            ["process", "inbox", "--doc-type", "invoice", "--temperature", "0.5"],
        )

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()
    assert mock_extract.call_args.kwargs["temperature"] == 0.5


def test_temperature_override_recorded_in_json(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_invoice_inbox(tmp_path)

    p1, p2, p3 = _common_llm_patches()
    with p1, p2, p3, patch(
        "invoicebot.cli.extract_document",
        return_value=_make_invoice_result(gt, temperature=0.5),
    ):
        runner.invoke(
            app,
            ["process", "inbox", "--doc-type", "invoice", "--temperature", "0.5"],
        )

    record = json.loads(
        next((tmp_path / "processed").glob("*.json")).read_text(encoding="utf-8")
    )
    assert record["llm"]["temperature"] == 0.5


# ---------------------------------------------------------------- --prompt-version


def test_prompt_version_override(tmp_path: Path, monkeypatch):
    """--prompt-version v2.0 → prompt_path = config/prompts/invoice_v2.0.txt."""
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_invoice_inbox(tmp_path)

    # Create the versioned prompt file (mock doesn't read it, but validation does)
    (tmp_path / "config" / "prompts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "prompts" / "invoice_v2.0.txt").write_text(
        "Custom prompt v2.0: {invoice_text}", encoding="utf-8"
    )

    p1, p2, p3 = _common_llm_patches()
    with p1, p2, p3, patch(
        "invoicebot.cli.extract_document",
        return_value=_make_invoice_result(gt, prompt_version="invoice_v2.0"),
    ) as mock_extract:
        result = runner.invoke(
            app,
            ["process", "inbox", "--doc-type", "invoice",
             "--prompt-version", "v2.0"],
        )

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()
    assert (
        mock_extract.call_args.kwargs["prompt_path"]
        == Path("config/prompts/invoice_v2.0.txt")
    )


def test_prompt_version_missing_explicit_doctype(tmp_path: Path, monkeypatch):
    """--prompt-version v99.0 (no file) → exit code 2 with clear message."""
    monkeypatch.chdir(tmp_path)
    _prepare_invoice_inbox(tmp_path)

    result = runner.invoke(
        app,
        ["process", "inbox", "--doc-type", "invoice",
         "--prompt-version", "v99.0"],
    )

    assert result.exit_code == 2
    assert "not found" in result.output.lower() or "no prompt" in result.output.lower()
    assert "invoice_v99.0.txt" in result.output


def test_prompt_version_missing_auto_doctype(tmp_path: Path, monkeypatch):
    """--doc-type auto + missing prompt files → exit code 2."""
    monkeypatch.chdir(tmp_path)
    _prepare_invoice_inbox(tmp_path)

    result = runner.invoke(
        app, ["process", "inbox", "--prompt-version", "v99.0"]
    )

    assert result.exit_code == 2
    assert "invoice_v99.0.txt" in result.output


def test_prompt_version_auto_proceeds_if_one_exists(tmp_path: Path, monkeypatch):
    """--doc-type auto + only invoice prompt exists → still works (no fail)."""
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_invoice_inbox(tmp_path)

    (tmp_path / "config" / "prompts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "prompts" / "invoice_v2.0.txt").write_text(
        "Custom prompt v2.0: {invoice_text}", encoding="utf-8"
    )

    p1, p2, p3 = _common_llm_patches()
    with p1, p2, p3, patch(
        "invoicebot.cli.extract_document",
        return_value=_make_invoice_result(gt, prompt_version="invoice_v2.0"),
    ) as mock_extract:
        result = runner.invoke(
            app, ["process", "inbox", "--prompt-version", "v2.0"]
        )

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()


# ---------------------------------------------------------------- --lang


def test_lang_override_passed_to_ocr(tmp_path: Path, monkeypatch):
    """--lang deu+eng → OCR is invoked with lang='deu+eng'."""
    monkeypatch.chdir(tmp_path)

    # Generate a scanned PDF (needs OCR)
    generate(count=1, out_dir=tmp_path / "sim", seed=42, with_scans=True)
    scanned = next((tmp_path / "sim" / "pdf_scanned").glob("RAC-*.pdf"))
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    shutil.copy(scanned, inbox / scanned.name)

    # Ground truth (for the mocked extract_invoice)
    gt = json.loads(
        (tmp_path / "sim" / "ground_truth" / f"{scanned.stem}.json").read_text(
            encoding="utf-8"
        )
    )

    fake_ocr = OCRResult(
        text="Some OCR text with enough characters to pass the minimum",
        page_count=1,
        char_count=54,
        method="ocr",
        dpi=300,
        lang="deu+eng",
        psm=6,
        avg_confidence=80.0,
        page_confidences=[80.0],
    )

    p1, p2, p3 = _common_llm_patches()
    with p1, p2, p3, \
         patch("invoicebot.cli.extract_text_ocr", return_value=fake_ocr) as mock_ocr, \
         patch(
             "invoicebot.cli.extract_document",
             return_value=_make_invoice_result(gt),
         ):
        result = runner.invoke(
            app,
            ["process", "inbox", "--doc-type", "invoice", "--lang", "deu+eng"],
        )

    assert result.exit_code == 0, result.output
    mock_ocr.assert_called_once()
    assert mock_ocr.call_args.kwargs["lang"] == "deu+eng"


def test_lang_override_beats_ocr_lang(tmp_path: Path, monkeypatch):
    """If both --lang and --ocr-lang are given, --lang wins."""
    monkeypatch.chdir(tmp_path)

    generate(count=1, out_dir=tmp_path / "sim", seed=42, with_scans=True)
    scanned = next((tmp_path / "sim" / "pdf_scanned").glob("RAC-*.pdf"))
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    shutil.copy(scanned, inbox / scanned.name)
    gt = json.loads(
        (tmp_path / "sim" / "ground_truth" / f"{scanned.stem}.json").read_text(
            encoding="utf-8"
        )
    )

    fake_ocr = OCRResult(
        text="Some OCR text with enough characters to pass the minimum",
        page_count=1,
        char_count=54,
        method="ocr",
        dpi=300,
        lang="ita+eng",
        psm=6,
        avg_confidence=80.0,
        page_confidences=[80.0],
    )

    p1, p2, p3 = _common_llm_patches()
    with p1, p2, p3, \
         patch("invoicebot.cli.extract_text_ocr", return_value=fake_ocr) as mock_ocr, \
         patch(
             "invoicebot.cli.extract_document",
             return_value=_make_invoice_result(gt),
         ):
        result = runner.invoke(
            app,
            ["process", "inbox", "--doc-type", "invoice",
             "--lang", "ita+eng", "--ocr-lang", "slv+eng"],
        )

    assert result.exit_code == 0, result.output
    mock_ocr.assert_called_once()
    assert mock_ocr.call_args.kwargs["lang"] == "ita+eng"


# ---------------------------------------------------------------- combined overrides


def test_all_overrides_together(tmp_path: Path, monkeypatch):
    """--model + --temperature + --prompt-version simultaneously."""
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_invoice_inbox(tmp_path)

    (tmp_path / "config" / "prompts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "prompts" / "invoice_v2.0.txt").write_text(
        "Custom prompt: {invoice_text}", encoding="utf-8"
    )

    p1, p2, p3 = _common_llm_patches()
    with p1, p2, p3, patch(
        "invoicebot.cli.extract_document",
        return_value=_make_invoice_result(
            gt,
            model="llama3.1:8b",
            prompt_version="invoice_v2.0",
            temperature=0.3,
        ),
    ) as mock_extract:
        result = runner.invoke(
            app,
            ["process", "inbox", "--doc-type", "invoice",
             "--model", "llama3.1:8b",
             "--temperature", "0.3",
             "--prompt-version", "v2.0"],
        )

    assert result.exit_code == 0, result.output
    kwargs = mock_extract.call_args.kwargs
    assert kwargs["model"] == "llama3.1:8b"
    assert kwargs["temperature"] == 0.3
    assert kwargs["prompt_path"] == Path("config/prompts/invoice_v2.0.txt")
