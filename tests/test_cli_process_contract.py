"""CLI tests for `invoicebot process --doc-type contract`."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from invoicebot.cli import app
from invoicebot.extractors import DocumentResult
from invoicebot.models import Contract
from invoicebot.simulator import generate

runner = CliRunner()


# ---------------------------------------------------------------- helpers


def _make_contract_result(gt: dict) -> DocumentResult:
    """Wrap a ground-truth dict into a fake DocumentResult for mocking."""
    contract = Contract(**gt)
    return DocumentResult(
        document=contract,
        doc_type="contract",
        raw_response=json.dumps(gt),
        model="fake",
        prompt_version="contract_v1.0",
        duration_ms=100,
        retries=0,
        fallback_used=False,
        temperature=0.0,
    )


def _prepare_inbox(tmp_path: Path) -> tuple[Path, dict]:
    """Generate one contract, copy to inbox, return (pdf_path, gt_dict)."""
    generate(count=1, out_dir=tmp_path / "sim", seed=42, doc_type="contract")
    pdf = next((tmp_path / "sim" / "pdf").glob("CON-*.pdf"))
    gt = json.loads(
        (tmp_path / "sim" / "ground_truth" / f"{pdf.stem}.json").read_text(
            encoding="utf-8"
        )
    )
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    shutil.copy(pdf, inbox / pdf.name)
    return inbox / pdf.name, gt


# ---------------------------------------------------------------- tests


def test_process_contract_explicit(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pdf_path, gt = _prepare_inbox(tmp_path)

    with patch(
        "invoicebot.cli.extract_document",
        return_value=_make_contract_result(gt),
    ) as mock_extract:
        result = runner.invoke(
            app, ["process", "inbox", "--doc-type", "contract"]
        )

    assert result.exit_code == 0, result.output
    processed = list((tmp_path / "processed").glob("*.json"))
    assert len(processed) == 1

    data = json.loads(processed[0].read_text(encoding="utf-8"))
    assert data["doc_type"] == "contract"
    assert data["contract"] is not None
    assert data["invoice"] is None
    assert data["contract"]["contract_number"] == gt["contract_number"]
    assert data["contract"]["party_a_name"] == gt["party_a_name"]
    assert data["stage"] == "validated"
    assert data["validation"]["confidence"] == 1.0

    # Verify extract_document was called with doc_type="contract"
    mock_extract.assert_called_once()
    assert mock_extract.call_args.args[1] == "contract"


def test_process_default_auto_detects_contract(tmp_path: Path, monkeypatch):
    """Default doc_type=auto → classifier detects contract and calls extract_contract."""
    monkeypatch.chdir(tmp_path)
    pdf_path, gt = _prepare_inbox(tmp_path)

    with patch(
        "invoicebot.cli.extract_document",
        return_value=_make_contract_result(gt),
    ) as mock_extract:
        result = runner.invoke(app, ["process", "inbox"])

    assert result.exit_code == 0, result.output
    #mock_extract.assert_called_once()

    processed = list((tmp_path / "processed").glob("*.json"))
    assert len(processed) == 1
    data = json.loads(processed[0].read_text(encoding="utf-8"))
    assert data["doc_type"] == "contract"
    assert data["doc_type_source"] == "auto"
    assert data["contract"] is not None
    assert data["invoice"] is None
    assert "doc_type_signals" in data
    assert data["doc_type_signals"]["contract_signals"] > 0
    mock_extract.assert_called_once()
    assert mock_extract.call_args.args[1] == "contract"


def test_process_default_auto_detects_invoice(tmp_path: Path, monkeypatch):
    """Default doc_type=auto → classifier detects invoice on invoice PDFs."""
    monkeypatch.chdir(tmp_path)

    generate(count=1, out_dir=tmp_path / "sim", seed=42)  # default invoice
    pdf = next((tmp_path / "sim" / "pdf").glob("RAC-*.pdf"))
    gt = json.loads(
        (tmp_path / "sim" / "ground_truth" / f"{pdf.stem}.json").read_text(
            encoding="utf-8"
        )
    )
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    shutil.copy(pdf, inbox / pdf.name)

    from invoicebot.extractors import DocumentResult
    from invoicebot.models import Invoice

    fake_result = DocumentResult(
        document=Invoice(**gt),
        doc_type="invoice",
        raw_response=json.dumps(gt),
        model="fake",
        prompt_version="invoice_v1.0",
        duration_ms=100,
        retries=0,
        fallback_used=False,
        temperature=0.0,
    )

    with patch(
        "invoicebot.cli.extract_document",
        return_value=fake_result,
    ) as mock_extract:
        result = runner.invoke(app, ["process", "inbox"])

    assert result.exit_code == 0, result.output

    processed = list((tmp_path / "processed").glob("*.json"))
    data = json.loads(processed[0].read_text(encoding="utf-8"))
    assert data["doc_type"] == "invoice"
    assert data["doc_type_source"] == "auto"
    assert data["invoice"] is not None
    assert data["contract"] is None

    mock_extract.assert_called_once()
    assert mock_extract.call_args.args[1] == "invoice"


def test_process_explicit_overrides_auto(tmp_path: Path, monkeypatch):
    """Explicit --doc-type invoice overrides auto-detection.

    Even though the PDF is a contract, we force `--doc-type invoice`.
    The mock raises LLMExtractionError so we can verify which doc_type
    was passed to extract_document – invoice path must be taken.
    """
    monkeypatch.chdir(tmp_path)
    pdf_path, gt = _prepare_inbox(tmp_path)  # contract PDF

    from invoicebot.extractors import LLMExtractionError

    with patch(
        "invoicebot.cli.extract_document",
        side_effect=LLMExtractionError("forced failure for test"),
    ) as mock_extract:
        result = runner.invoke(
            app, ["process", "inbox", "--doc-type", "invoice"]
        )

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()
    # Critical check: extract_document was called with doc_type="invoice"
    # (not "contract" – explicit flag overrides auto-detection)
    assert mock_extract.call_args.args[1] == "invoice"


def test_process_contract_low_confidence_goes_to_review(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pdf_path, gt = _prepare_inbox(tmp_path)

    # Corrupt the ground truth: empty party name → -0.30 penalty → conf 0.70
    bad_gt = dict(gt)
    bad_gt["party_a_name"] = ""
    bad_gt["key_obligations"] = []  # -0.05

    with patch(
        "invoicebot.cli.extract_document",
        return_value=_make_contract_result(bad_gt),
    ):
        result = runner.invoke(
            app,
            ["process", "inbox", "--doc-type", "contract",
             "--review-threshold", "0.80"],
        )

    assert result.exit_code == 0, result.output
    review = list((tmp_path / "review").glob("*.json"))
    assert len(review) == 1
    data = json.loads(review[0].read_text(encoding="utf-8"))
    assert data["stage"] == "needs_review"
    assert data["validation"]["needs_review"] is True
    assert "party_a_name" in data["validation"]["critical_missing"]


def test_process_invalid_doc_type(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "inbox").mkdir()
    result = runner.invoke(
        app, ["process", "inbox", "--doc-type", "bogus"]
    )
    assert result.exit_code == 2
    assert "invoice" in result.output.lower() or "contract" in result.output.lower()


def test_show_displays_contract(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pdf_path, gt = _prepare_inbox(tmp_path)

    with patch(
        "invoicebot.cli.extract_document",
        return_value=_make_contract_result(gt),
    ):
        result_proc = runner.invoke(
            app, ["process", "inbox", "--doc-type", "contract"]
        )
    assert result_proc.exit_code == 0

    # Find doc_id
    processed = list((tmp_path / "processed").glob("*.json"))
    doc_id = processed[0].stem

    result_show = runner.invoke(app, ["show", doc_id])
    assert result_show.exit_code == 0, result_show.output
    assert gt["contract_number"] in result_show.output
    assert gt["party_a_name"] in result_show.output
    assert gt["party_b_name"] in result_show.output
    assert "contract" in result_show.output.lower()


def test_summary_includes_doc_type_column(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pdf_path, gt = _prepare_inbox(tmp_path)

    with patch(
        "invoicebot.cli.extract_document",
        return_value=_make_contract_result(gt),
    ):
        result = runner.invoke(
            app, ["process", "inbox", "--doc-type", "contract"]
        )

    assert result.exit_code == 0, result.output
    # Type column should show "contract"
    assert "contract" in result.output.lower()
    # Number should be the contract number
    assert gt["contract_number"] in result.output
