"""Tests for invoicebot.exporters.gsheets."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from invoicebot.config import AppConfig
from invoicebot.exporters import GSheetsError, export_to_gsheets


# ---------------------------------------------------------------- fixtures


def _record(
    doc_id: str = "aaa111",
    invoice_number: str = "RAC-2025-0001",
    *,
    n_lines: int = 2,
    confidence: float = 1.0,
    needs_review: bool = False,
    warnings: list[str] | None = None,
) -> dict:
    lines = [
        {
            "description": f"Service {i}",
            "quantity": "1",
            "unit_price": "50.00",
            "total": "50.00",
        }
        for i in range(1, n_lines + 1)
    ]
    net = f"{50.0 * n_lines:.2f}"
    return {
        "stage": "validated" if not needs_review else "needs_review",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{invoice_number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "page_count": 1,
        "char_count": 500,
        "ocr_required": False,
        "text": "...",
        "invoice": {
            "invoice_number": invoice_number,
            "invoice_date": "2025-03-15",
            "due_date": "2025-04-15",
            "vendor_name": "ACME d.o.o.",
            "vendor_vat_id": "TI12345679",
            "vendor_address": "Slovenska 1, 1000 Ljubljana",
            "vendor_iban": "TI56200001234567891",
            "customer_name": "Kupec d.d.",
            "customer_vat_id": "TI87654321",
            "amount_net": net,
            "amount_vat": "22.00",
            "amount_gross": "122.00",
            "vat_rate": "22.0",
            "currency": "EUR",
            "lines": lines,
            "reference": "TI00 999999",
            "payment_purpose": None,
            "notes": None,
        },
        "llm": {
            "model": "qwen2.5:7b",
            "prompt_version": "invoice_v1.0",
            "temperature": 0.0,
            "retries": 0,
            "fallback_used": False,
            "duration_ms": 1234,
            "raw_response": "{}",
        },
        "validation": {
            "confidence": confidence,
            "warnings": warnings or [],
            "needs_review": needs_review,
            "critical_missing": [],
        },
    }


def _config(tmp_path: Path, with_creds: bool = True) -> AppConfig:
    cfg = AppConfig()
    cfg.gsheets.spreadsheet_id = "FAKE_SPREADSHEET_ID"
    creds = tmp_path / "creds.json"
    if with_creds:
        creds.write_text(
            json.dumps({
                "type": "service_account",
                "client_email": "test@project.iam.gserviceaccount.com",
                "private_key": "fake",
            }),
            encoding="utf-8",
        )
    cfg.gsheets.credentials_path = creds
    return cfg


# ---------------------------------------------------------------- pre-flight


def test_missing_gspread_raises(tmp_path: Path):
    with patch("invoicebot.exporters.gsheets.gspread", None):
        with pytest.raises(GSheetsError, match="gspread"):
            export_to_gsheets([], _config(tmp_path))


def test_no_spreadsheet_id_raises(tmp_path: Path):
    cfg = AppConfig()
    cfg.gsheets.spreadsheet_id = ""
    with pytest.raises(GSheetsError, match="not configured"):
        export_to_gsheets([], cfg)


def test_missing_credentials_file_raises(tmp_path: Path):
    cfg = _config(tmp_path, with_creds=False)
    with pytest.raises(GSheetsError, match="not found"):
        export_to_gsheets([_record()], cfg)


# ---------------------------------------------------------------- dry run


def test_dry_run_no_api_call(tmp_path: Path):
    cfg = _config(tmp_path)
    records = [_record("a", "RAC-1", n_lines=2), _record("b", "RAC-2", n_lines=3)]

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials"
    ) as mock_creds, patch(
        "invoicebot.exporters.gsheets.gspread"
    ) as mock_gs:
        result = export_to_gsheets(records, cfg, dry_run=True)

    # No API calls happened
    mock_creds.from_service_account_file.assert_not_called()
    mock_gs.authorize.assert_not_called()

    assert result.invoices_written == 2
    assert result.lines_written == 5
    assert "FAKE_SPREADSHEET_ID" in result.spreadsheet_url


# ---------------------------------------------------------------- live (mocked)


def test_writes_to_worksheets(tmp_path: Path):
    cfg = _config(tmp_path)
    records = [_record("a", "RAC-1"), _record("b", "RAC-2")]

    mock_ws_invoices = MagicMock()
    mock_ws_lines = MagicMock()
    mock_sh = MagicMock()
    mock_sh.worksheet.side_effect = [mock_ws_invoices, mock_ws_lines]

    mock_client = MagicMock()
    mock_client.open_by_key.return_value = mock_sh

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        return_value=MagicMock(),
    ), patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
        return_value=mock_client,
    ):
        result = export_to_gsheets(records, cfg)

    assert result.invoices_written == 2
    # Both worksheets should be written
    mock_ws_invoices.clear.assert_called_once()
    mock_ws_invoices.update.assert_called_once()
    mock_ws_lines.clear.assert_called_once()
    mock_ws_lines.update.assert_called_once()

    # First update should include header + 2 rows
    invoices_update = mock_ws_invoices.update.call_args
    values = invoices_update.kwargs.get("values") or invoices_update.args[0]
    assert len(values) == 3  # header + 2 records


def test_get_or_create_worksheet_when_missing(tmp_path: Path):
    import gspread as real_gspread
    cfg = _config(tmp_path)
    records = [_record()]

    mock_ws = MagicMock()
    mock_sh = MagicMock()
    mock_sh.worksheet.side_effect = real_gspread.WorksheetNotFound("Invoices")
    mock_sh.add_worksheet.return_value = mock_ws

    mock_client = MagicMock()
    mock_client.open_by_key.return_value = mock_sh

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        return_value=MagicMock(),
    ), patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
        return_value=mock_client,
    ):
        export_to_gsheets(records, cfg)

    # add_worksheet was called for both sheets
    assert mock_sh.add_worksheet.call_count == 2


def test_append_mode(tmp_path: Path):
    cfg = _config(tmp_path)
    records = [_record("a", "RAC-1"), _record("b", "RAC-2")]

    mock_ws_invoices = MagicMock()
    mock_ws_lines = MagicMock()
    mock_sh = MagicMock()
    mock_sh.worksheet.side_effect = [mock_ws_invoices, mock_ws_lines]

    mock_client = MagicMock()
    mock_client.open_by_key.return_value = mock_sh

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        return_value=MagicMock(),
    ), patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
        return_value=mock_client,
    ):
        export_to_gsheets(records, cfg, append=True)

    # In append mode, clear() should NOT be called
    mock_ws_invoices.clear.assert_not_called()
    mock_ws_lines.clear.assert_not_called()
    # append_rows should be called
    mock_ws_invoices.append_rows.assert_called_once()
    mock_ws_lines.append_rows.assert_called_once()


def test_api_failure_wrapped(tmp_path: Path):
    cfg = _config(tmp_path)

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        side_effect=RuntimeError("bad creds"),
    ):
        with pytest.raises(GSheetsError, match="Cannot connect"):
            export_to_gsheets([_record()], cfg)


def test_skips_records_without_invoice(tmp_path: Path):
    cfg = _config(tmp_path)
    records = [
        {"doc_id": "a", "invoice": {"invoice_number": "RAC-1", "lines": []}},
        {"doc_id": "b"},  # no invoice
    ]

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        return_value=MagicMock(),
    ), patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
    ) as mock_auth:
        mock_ws = MagicMock()
        mock_sh = MagicMock()
        mock_sh.worksheet.side_effect = [mock_ws, mock_ws]
        mock_client = MagicMock()
        mock_client.open_by_key.return_value = mock_sh
        mock_auth.return_value = mock_client

        result = export_to_gsheets(records, cfg)

    assert result.invoices_written == 1  # only record with invoice

# ---------------------------------------------------------------- contract gsheets (V 1.2)


def _contract_record(
    doc_id: str = "con111",
    contract_number: str = "CON-2025-0042",
) -> dict:
    return {
        "stage": "validated",
        "doc_type": "contract",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{contract_number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "page_count": 1,
        "char_count": 500,
        "ocr_required": False,
        "text": "...",
        "invoice": None,
        "contract": {
            "contract_number": contract_number,
            "contract_date": "2025-03-15",
            "effective_date": "2025-04-01",
            "end_date": "2026-03-31",
            "party_a_name": "ACME Ltd.",
            "party_a_vat_id": "TI12345678",
            "party_a_address": "Slovenska 1, 1000 Ljubljana",
            "party_b_name": "Customer Inc.",
            "party_b_vat_id": "TI87654321",
            "party_b_address": "Prešernova 5, 2000 Maribor",
            "contract_value": "12000.00",
            "currency": "EUR",
            "payment_terms": 30,
            "contract_type": "service",
            "key_obligations": ["Obligation 1", "Obligation 2"],
            "termination_terms": "30 days written notice",
        },
        "llm": {
            "model": "qwen2.5:7b",
            "prompt_version": "contract_v1.0",
            "temperature": 0.0,
            "retries": 0,
            "fallback_used": False,
            "duration_ms": 1234,
            "raw_response": "{}",
        },
        "validation": {
            "confidence": 1.0,
            "warnings": [],
            "needs_review": False,
            "critical_missing": [],
        },
    }


def test_gsheets_contract_dry_run(tmp_path: Path):
    cfg = _config(tmp_path)
    records = [_contract_record("a"), _contract_record("b", "CON-2025-0043")]

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials"
    ) as mock_creds, patch(
        "invoicebot.exporters.gsheets.gspread"
    ) as mock_gs:
        result = export_to_gsheets(records, cfg, dry_run=True, doc_type="contract")

    mock_creds.from_service_account_file.assert_not_called()
    mock_gs.authorize.assert_not_called()

    assert result.invoices_written == 2
    assert result.lines_written == 4  # 2 obligations per contract
    assert "FAKE_SPREADSHEET_ID" in result.spreadsheet_url


def test_gsheets_contract_writes_correct_tabs(tmp_path: Path):
    cfg = _config(tmp_path)
    records = [_contract_record()]

    mock_ws_contracts = MagicMock()
    mock_ws_items = MagicMock()
    mock_sh = MagicMock()
    mock_sh.worksheet.side_effect = [mock_ws_contracts, mock_ws_items]

    mock_client = MagicMock()
    mock_client.open_by_key.return_value = mock_sh

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        return_value=MagicMock(),
    ), patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
        return_value=mock_client,
    ):
        result = export_to_gsheets(records, cfg, doc_type="contract")

    assert result.invoices_written == 1
    # Both contract worksheets written
    mock_ws_contracts.update.assert_called_once()
    mock_ws_items.update.assert_called_once()

    # Header row check
    contracts_update = mock_ws_contracts.update.call_args
    values = contracts_update.kwargs.get("values") or contracts_update.args[0]
    header = values[0]
    assert "contract_number" in header
    assert "party_a_name" in header
    assert "contract_value" in header


def test_gsheets_contract_worksheet_not_found_creates(tmp_path: Path):
    import gspread as real_gspread
    cfg = _config(tmp_path)
    records = [_contract_record()]

    mock_ws = MagicMock()
    mock_sh = MagicMock()
    mock_sh.worksheet.side_effect = real_gspread.WorksheetNotFound("Contracts")
    mock_sh.add_worksheet.return_value = mock_ws

    mock_client = MagicMock()
    mock_client.open_by_key.return_value = mock_sh

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        return_value=MagicMock(),
    ), patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
        return_value=mock_client,
    ):
        export_to_gsheets(records, cfg, doc_type="contract")

    assert mock_sh.add_worksheet.call_count == 2


def test_gsheets_invalid_doc_type(tmp_path: Path):
    cfg = _config(tmp_path)
    with pytest.raises(GSheetsError, match="Invalid doc_type"):
        export_to_gsheets([], cfg, doc_type="bogus")



# ---------------------------------------------------------------- quote/receipt/credit_note (v1.3)


def _quote_gsheets_record(doc_id: str = "qte111") -> dict:
    return {
        "stage": "validated",
        "doc_type": "quote",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/QTE-2025-{doc_id[-3:]}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": None, "contract": None, "receipt": None, "credit_note": None,
        "quote": {
            "quote_number": "QTE-2025-0001",
            "quote_date": "2025-03-15",
            "valid_until": "2025-04-15",
            "vendor_name": "ACME Ltd.",
            "customer_name": "Customer Inc.",
            "amount_net": "100.00", "amount_vat": "22.00",
            "amount_gross": "122.00", "vat_rate": "22.0",
            "currency": "EUR",
            "lines": [{"description": "Service", "quantity": "1",
                       "unit_price": "100.00", "total": "100.00"}],
            "terms": "Net 30",
        },
        "llm": {"model": "qwen2.5:7b", "prompt_version": "quote_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }


def _receipt_gsheets_record(doc_id: str = "rcp111") -> dict:
    return {
        "stage": "validated",
        "doc_type": "receipt",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/RCP-2025-{doc_id[-3:]}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": None, "contract": None, "quote": None, "credit_note": None,
        "receipt": {
            "receipt_number": "RCP-2025-0001",
            "receipt_date": "2025-03-15",
            "payer_name": "John Doe",
            "payee_name": "ACME Ltd.",
            "payee_vat_id": "TI12345678",
            "amount": "122.00", "currency": "EUR",
            "payment_method": "card", "reference": "RAC-2024-0042",
        },
        "llm": {"model": "qwen2.5:7b", "prompt_version": "receipt_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }


def test_gsheets_quote_dry_run(tmp_path: Path):
    cfg = _config(tmp_path)
    result = export_to_gsheets(
        [_quote_gsheets_record()], cfg, dry_run=True, doc_type="quote"
    )
    assert result.invoices_written == 1
    assert result.lines_written == 1


def test_gsheets_quote_uses_quote_tabs(tmp_path: Path):
    cfg = _config(tmp_path)
    mock_ws_q = MagicMock()
    mock_ws_qi = MagicMock()
    mock_sh = MagicMock()
    mock_sh.worksheet.side_effect = [mock_ws_q, mock_ws_qi]
    mock_client = MagicMock()
    mock_client.open_by_key.return_value = mock_sh

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        return_value=MagicMock(),
    ), patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
        return_value=mock_client,
    ):
        export_to_gsheets([_quote_gsheets_record()], cfg, doc_type="quote")

    # Two tabs written
    mock_ws_q.update.assert_called_once()
    mock_ws_qi.update.assert_called_once()


def test_gsheets_receipt_single_tab(tmp_path: Path):
    """Receipt uses ONLY ONE tab (no items tab)."""
    cfg = _config(tmp_path)
    mock_ws_r = MagicMock()
    mock_sh = MagicMock()
    mock_sh.worksheet.side_effect = [mock_ws_r]  # only one call!
    mock_client = MagicMock()
    mock_client.open_by_key.return_value = mock_sh

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        return_value=MagicMock(),
    ), patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
        return_value=mock_client,
    ):
        result = export_to_gsheets(
            [_receipt_gsheets_record()], cfg, doc_type="receipt"
        )

    assert result.invoices_written == 1
    assert result.lines_written == 0  # no items
    mock_ws_r.update.assert_called_once()


def test_gsheets_receipt_dry_run(tmp_path: Path):
    cfg = _config(tmp_path)
    result = export_to_gsheets(
        [_receipt_gsheets_record()], cfg, dry_run=True, doc_type="receipt"
    )
    assert result.invoices_written == 1
    assert result.lines_written == 0


def test_gsheets_invalid_doc_type(tmp_path: Path):
    cfg = _config(tmp_path)
    with pytest.raises(GSheetsError, match="Invalid doc_type"):
        export_to_gsheets([], cfg, doc_type="bogus")
