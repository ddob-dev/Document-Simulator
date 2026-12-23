"""Unit tests for invoicebot.utils.comparison (fast, no Ollama)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from invoicebot.utils import (
    CONTRACT_CRITICAL_FIELDS,
    CREDIT_NOTE_CRITICAL_FIELDS,
    CRITICAL_FIELDS,
    QUOTE_CRITICAL_FIELDS,
    RECEIPT_CRITICAL_FIELDS,
    aggregate_accuracy,
    compare_contract,
    compare_credit_note,
    compare_invoice,
    compare_quote,
    compare_receipt,
    contract_critical_accuracy,
    credit_note_critical_accuracy,
    critical_accuracy,
    overall_accuracy,
    quote_critical_accuracy,
    receipt_critical_accuracy,
)


# ---------------------------------------------------------------- fixtures


def _invoice(
    invoice_number: str = "RAC-2025-0001",
    *,
    net: str = "100.00",
    vat: str = "22.00",
    gross: str = "122.00",
    lines: list[dict] | None = None,
    vendor_name: str = "ACME d.o.o.",
    invoice_date: str = "2025-03-15",
) -> dict:
    if lines is None:
        lines = [
            {"description": "Service", "quantity": "1",
             "unit_price": "100.00", "total": "100.00"},
        ]
    return {
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "due_date": "2025-04-15",
        "vendor_name": vendor_name,
        "vendor_vat_id": "TI12345679",
        "vendor_address": "Slovenska 1, 1000 Ljubljana",
        "vendor_iban": "TI56200001234567891",
        "customer_name": "Kupec d.d.",
        "customer_vat_id": "TI87654321",
        "amount_net": net,
        "amount_vat": vat,
        "amount_gross": gross,
        "vat_rate": "22.0",
        "currency": "EUR",
        "reference": "SI00 123456",
        "lines": lines,
    }


# ---------------------------------------------------------------- scalar matching


def test_perfect_match():
    inv = _invoice()
    result = compare_invoice(inv, inv)
    assert all(v == 1.0 for v in result.values()), result


def test_invoice_number_mismatch():
    result = compare_invoice(_invoice("RAC-2025-0001"), _invoice("RAC-2025-0002"))
    assert result["invoice_number"] == 0.0
    assert result["vendor_name"] == 1.0


def test_vendor_name_mismatch():
    result = compare_invoice(_invoice(vendor_name="ACME"), _invoice(vendor_name="OTHER"))
    assert result["vendor_name"] == 0.0


def test_amount_within_tolerance():
    p = _invoice(gross="122.00")
    e = _invoice(gross="122.01")
    result = compare_invoice(p, e)
    assert result["amount_gross"] == 1.0  # within 0.01


def test_amount_outside_tolerance():
    p = _invoice(gross="122.00")
    e = _invoice(gross="122.10")
    result = compare_invoice(p, e)
    assert result["amount_gross"] == 0.0


def test_amount_format_differences_ok():
    """'122.00' vs '122.0' vs 122 must all be equal."""
    p = _invoice(gross="122.00")
    e = _invoice(gross="122.0")
    assert compare_invoice(p, e)["amount_gross"] == 1.0

    p2 = _invoice(gross="122.00")
    e2 = _invoice(gross=122)  # int
    assert compare_invoice(p2, e2)["amount_gross"] == 1.0


def test_none_and_empty_string_equivalent():
    p = _invoice()
    p["vendor_vat_id"] = None
    e = _invoice()
    e["vendor_vat_id"] = ""
    assert compare_invoice(p, e)["vendor_vat_id"] == 1.0


def test_missing_field_is_mismatch():
    p = _invoice()
    e = _invoice()
    del p["vendor_name"]
    e["vendor_name"] = "X"
    assert compare_invoice(p, e)["vendor_name"] == 0.0


# ---------------------------------------------------------------- line-level


def test_lines_count_match():
    assert compare_invoice(_invoice(), _invoice())["lines_count"] == 1.0


def test_lines_count_mismatch():
    p = _invoice(lines=[
        {"description": "A", "quantity": "1", "unit_price": "50.00", "total": "50.00"},
    ])
    e = _invoice(lines=[
        {"description": "A", "quantity": "1", "unit_price": "50.00", "total": "50.00"},
        {"description": "B", "quantity": "1", "unit_price": "50.00", "total": "50.00"},
    ])
    assert compare_invoice(p, e)["lines_count"] == 0.0


def test_line_description_partial_accuracy():
    p = _invoice(lines=[
        {"description": "A", "quantity": "1", "unit_price": "10.00", "total": "10.00"},
        {"description": "X", "quantity": "1", "unit_price": "10.00", "total": "10.00"},
        {"description": "C", "quantity": "1", "unit_price": "10.00", "total": "10.00"},
    ])
    e = _invoice(lines=[
        {"description": "A", "quantity": "1", "unit_price": "10.00", "total": "10.00"},
        {"description": "B", "quantity": "1", "unit_price": "10.00", "total": "10.00"},
        {"description": "C", "quantity": "1", "unit_price": "10.00", "total": "10.00"},
    ])
    result = compare_invoice(p, e)
    assert result["line_description"] == pytest.approx(2 / 3)


def test_line_total_partial_accuracy():
    p = _invoice(lines=[
        {"description": "A", "quantity": "1", "unit_price": "10.00", "total": "10.00"},
        {"description": "B", "quantity": "1", "unit_price": "10.00", "total": "20.00"},  # wrong
    ])
    e = _invoice(lines=[
        {"description": "A", "quantity": "1", "unit_price": "10.00", "total": "10.00"},
        {"description": "B", "quantity": "1", "unit_price": "10.00", "total": "10.00"},
    ])
    assert compare_invoice(p, e)["line_total"] == pytest.approx(0.5)


def test_empty_lines_both_sides():
    p = _invoice(lines=[])
    p["amount_net"] = "0.00"
    p["amount_vat"] = "0.00"
    p["amount_gross"] = "0.00"
    e = _invoice(lines=[])
    e["amount_net"] = "0.00"
    e["amount_vat"] = "0.00"
    e["amount_gross"] = "0.00"
    result = compare_invoice(p, e)
    assert result["line_description"] == 1.0
    assert result["line_total"] == 1.0
    assert result["lines_count"] == 1.0


def test_extra_predicted_lines_hurt_accuracy():
    """Predicted has more lines than expected."""
    p = _invoice(lines=[
        {"description": "A", "quantity": "1", "unit_price": "50.00", "total": "50.00"},
        {"description": "B", "quantity": "1", "unit_price": "50.00", "total": "50.00"},
    ])
    e = _invoice(lines=[
        {"description": "A", "quantity": "1", "unit_price": "50.00", "total": "50.00"},
    ])
    result = compare_invoice(p, e)
    assert result["lines_count"] == 0.0
    assert result["line_description"] == 1.0  # the one common line matches
    assert result["line_total"] == 1.0


# ---------------------------------------------------------------- aggregation


def test_aggregate_mean():
    r1 = {"a": 1.0, "b": 1.0}
    r2 = {"a": 0.0, "b": 1.0}
    agg = aggregate_accuracy([r1, r2])
    assert agg["a"] == 0.5
    assert agg["b"] == 1.0


def test_aggregate_empty():
    assert aggregate_accuracy([]) == {}


def test_overall_accuracy():
    agg = {"a": 1.0, "b": 0.5, "c": 0.0}
    assert overall_accuracy(agg) == pytest.approx(0.5)


def test_overall_accuracy_empty():
    assert overall_accuracy({}) == 0.0


def test_critical_accuracy_subset():
    agg = {
        "invoice_number": 0.9,
        "invoice_date": 0.85,
        "vendor_name": 0.95,
        "amount_gross": 1.0,
        "vendor_iban": 0.0,  # not critical
    }
    crit = critical_accuracy(agg)
    assert set(crit.keys()) == set(CRITICAL_FIELDS)
    assert crit["invoice_number"] == 0.9
    assert crit["amount_gross"] == 1.0
    assert "vendor_iban" not in crit


def test_critical_accuracy_missing_field_defaults_to_zero():
    agg = {"invoice_number": 1.0}  # missing other criticals
    crit = critical_accuracy(agg)
    assert crit["invoice_number"] == 1.0
    assert crit["amount_gross"] == 0.0


# ---------------------------------------------------------------- end-to-end on one record


def test_realistic_imperfect_extraction():
    """Simulate a case where LLM got most fields right but not all.

    Three fields corrupted in the prediction (vs pristine ground truth):
      - vendor_iban       (None vs actual IBAN)     → mismatch
      - reference         (None vs actual reference) → mismatch
      - line[0].description ("popačeno" vs "Service") → mismatch
    """
    predicted = _invoice(
        invoice_number="RAC-2025-0001",
        vendor_name="ACME d.o.o.",
        net="100.00",
        vat="22.00",
        gross="122.00",
    )
    expected = _invoice(
        invoice_number="RAC-2025-0001",
        vendor_name="ACME d.o.o.",
        net="100.00",
        vat="22.00",
        gross="122.00",
    )

    # Corrupt 3 fields in the prediction only
    predicted["vendor_iban"] = None
    predicted["reference"] = None
    predicted["lines"][0]["description"] = "popačeno"

    result = compare_invoice(predicted, expected)

    # Fields the LLM "got right"
    assert result["invoice_number"] == 1.0
    assert result["vendor_name"] == 1.0
    assert result["amount_gross"] == 1.0
    assert result["lines_count"] == 1.0

    # Fields the LLM "missed" → should be mismatches
    assert result["vendor_iban"] == 0.0
    assert result["reference"] == 0.0
    assert result["line_description"] == 0.0

    # Sanity check: overall still strong (most fields correct)
    overall = sum(result.values()) / len(result)
    assert overall >= 0.80



# ====================================================================
# Contract comparison (1.2)
# ====================================================================


def _contract(
    contract_number: str = "CON-2025-0042",
    *,
    value: str = "12000.00",
    party_a: str = "ACME Ltd.",
    party_b: str = "Customer Inc.",
    effective_date: str = "2025-04-01",
    obligations: list[str] | None = None,
    payment_terms: int = 30,
) -> dict:
    if obligations is None:
        obligations = ["Monthly reporting", "24/7 availability"]
    return {
        "contract_number": contract_number,
        "contract_date": "2025-03-15",
        "effective_date": effective_date,
        "end_date": "2026-03-31",
        "party_a_name": party_a,
        "party_a_vat_id": "TI12345678",
        "party_a_address": "Slovenska 1, 1000 Ljubljana",
        "party_b_name": party_b,
        "party_b_vat_id": "TI87654321",
        "party_b_address": "Prešernova 5, 2000 Maribor",
        "contract_value": value,
        "currency": "EUR",
        "payment_terms": payment_terms,
        "contract_type": "service",
        "key_obligations": obligations,
        "termination_terms": "30 days written notice",
    }


def test_contract_perfect_match():
    c = _contract()
    result = compare_contract(c, c)
    assert all(v == 1.0 for v in result.values()), result


def test_contract_number_mismatch():
    result = compare_contract(
        _contract("CON-2025-0042"), _contract("CON-2025-0099")
    )
    assert result["contract_number"] == 0.0
    assert result["party_a_name"] == 1.0


def test_contract_value_within_tolerance():
    result = compare_contract(
        _contract(value="12000.00"), _contract(value="12000.01")
    )
    assert result["contract_value"] == 1.0


def test_contract_value_outside_tolerance():
    result = compare_contract(
        _contract(value="12000.00"), _contract(value="12010.00")
    )
    assert result["contract_value"] == 0.0


def test_contract_payment_terms_match():
    result = compare_contract(
        _contract(payment_terms=30), _contract(payment_terms=30)
    )
    assert result["payment_terms"] == 1.0


def test_contract_payment_terms_mismatch():
    result = compare_contract(
        _contract(payment_terms=30), _contract(payment_terms=60)
    )
    assert result["payment_terms"] == 0.0


def test_contract_payment_terms_string_coerced():
    """If LLM returns '30' (string), comparator should still match int 30."""
    predicted = _contract(payment_terms=30)
    expected = _contract(payment_terms=30)
    predicted["payment_terms"] = "30"  # string
    result = compare_contract(predicted, expected)
    assert result["payment_terms"] == 1.0


def test_contract_obligations_count():
    result = compare_contract(
        _contract(obligations=["a", "b", "c"]),
        _contract(obligations=["a", "b", "c"]),
    )
    assert result["obligations_count"] == 1.0
    assert result["obligations_match"] == 1.0


def test_contract_obligations_count_mismatch():
    result = compare_contract(
        _contract(obligations=["a", "b"]),
        _contract(obligations=["a", "b", "c"]),
    )
    assert result["obligations_count"] == 0.0


def test_contract_obligations_partial_match():
    result = compare_contract(
        _contract(obligations=["a", "wrong", "c"]),
        _contract(obligations=["a", "b", "c"]),
    )
    # 2 out of 3 match
    assert abs(result["obligations_match"] - 2 / 3) < 0.01


def test_contract_critical_fields_set():
    agg = {
        "contract_number": 1.0,
        "effective_date": 0.9,
        "party_a_name": 1.0,
        "party_b_name": 1.0,
        "contract_value": 0.95,
        "party_a_address": 0.5,  # not critical
    }
    crit = contract_critical_accuracy(agg)
    assert set(crit.keys()) == set(CONTRACT_CRITICAL_FIELDS)
    assert crit["contract_number"] == 1.0
    assert crit["effective_date"] == 0.9
    assert "party_a_address" not in crit


def test_contract_critical_missing_defaults_to_zero():
    agg = {"contract_number": 1.0}
    crit = contract_critical_accuracy(agg)
    assert crit["contract_number"] == 1.0
    assert crit["contract_value"] == 0.0



# ====================================================================
# Quote comparison (v1.3)
# ====================================================================


def _quote(
    quote_number: str = "QTE-2025-0001",
    *,
    net: str = "100.00",
    vat: str = "22.00",
    gross: str = "122.00",
    lines: list[dict] | None = None,
    vendor_name: str = "ACME Ltd.",
    customer_name: str = "Customer Inc.",
) -> dict:
    if lines is None:
        lines = [
            {"description": "Service", "quantity": "1",
             "unit_price": "100.00", "total": "100.00"}
        ]
    return {
        "quote_number": quote_number,
        "quote_date": "2025-03-15",
        "valid_until": "2025-04-15",
        "vendor_name": vendor_name,
        "vendor_vat_id": "TI12345679",
        "vendor_address": "Slovenska 1, 1000 Ljubljana",
        "customer_name": customer_name,
        "customer_vat_id": "TI87654321",
        "customer_address": "Prešernova 5, 2000 Maribor",
        "amount_net": net,
        "amount_vat": vat,
        "amount_gross": gross,
        "vat_rate": "22.0",
        "currency": "EUR",
        "lines": lines,
        "terms": "Payment within 30 days",
    }


def test_quote_perfect_match():
    q = _quote()
    result = compare_quote(q, q)
    assert all(v == 1.0 for v in result.values()), result


def test_quote_number_mismatch():
    result = compare_quote(_quote("QTE-2025-0001"), _quote("QTE-2025-0002"))
    assert result["quote_number"] == 0.0
    assert result["vendor_name"] == 1.0


def test_quote_amount_within_tolerance():
    result = compare_quote(_quote(gross="122.00"), _quote(gross="122.01"))
    assert result["amount_gross"] == 1.0


def test_quote_amount_outside_tolerance():
    result = compare_quote(_quote(gross="122.00"), _quote(gross="122.10"))
    assert result["amount_gross"] == 0.0


def test_quote_lines_count():
    assert compare_quote(_quote(), _quote())["lines_count"] == 1.0


def test_quote_critical_fields_set():
    agg = {
        "quote_number": 1.0,
        "quote_date": 0.9,
        "vendor_name": 1.0,
        "customer_name": 1.0,
        "amount_gross": 0.95,
        "vendor_address": 0.5,
    }
    crit = quote_critical_accuracy(agg)
    assert set(crit.keys()) == set(QUOTE_CRITICAL_FIELDS)
    assert crit["quote_number"] == 1.0
    assert "vendor_address" not in crit


# ====================================================================
# Receipt comparison (v1.3)
# ====================================================================


def _receipt(
    receipt_number: str = "RCP-2025-0001",
    *,
    amount: str = "122.00",
    payer_name: str = "John Doe",
    payee_name: str = "ACME Ltd.",
) -> dict:
    return {
        "receipt_number": receipt_number,
        "receipt_date": "2025-03-15",
        "payer_name": payer_name,
        "payee_name": payee_name,
        "payee_vat_id": "TI12345679",
        "amount": amount,
        "currency": "EUR",
        "payment_method": "card",
        "reference": "RAC-2024-0042",
    }


def test_receipt_perfect_match():
    r = _receipt()
    result = compare_receipt(r, r)
    assert all(v == 1.0 for v in result.values()), result


def test_receipt_number_mismatch():
    result = compare_receipt(_receipt("RCP-1"), _receipt("RCP-2"))
    assert result["receipt_number"] == 0.0
    assert result["payer_name"] == 1.0


def test_receipt_amount_within_tolerance():
    result = compare_receipt(_receipt(amount="122.00"), _receipt(amount="122.01"))
    assert result["amount"] == 1.0


def test_receipt_amount_outside_tolerance():
    result = compare_receipt(_receipt(amount="122.00"), _receipt(amount="122.10"))
    assert result["amount"] == 0.0


def test_receipt_no_lines_fields():
    """Receipt comparator must not include line-related keys."""
    result = compare_receipt(_receipt(), _receipt())
    assert "lines_count" not in result
    assert "line_description" not in result
    assert "line_total" not in result


def test_receipt_critical_fields_set():
    agg = {
        "receipt_number": 1.0,
        "receipt_date": 1.0,
        "payer_name": 1.0,
        "payee_name": 1.0,
        "amount": 1.0,
        "currency": 1.0,  # not critical
    }
    crit = receipt_critical_accuracy(agg)
    assert set(crit.keys()) == set(RECEIPT_CRITICAL_FIELDS)
    assert crit["amount"] == 1.0
    assert "currency" not in crit


# ====================================================================
# Credit Note comparison (v1.3)
# ====================================================================


def _credit_note(
    credit_number: str = "CRN-2025-0001",
    *,
    net: str = "100.00",
    vat: str = "22.00",
    gross: str = "122.00",
    lines: list[dict] | None = None,
) -> dict:
    if lines is None:
        lines = [
            {"description": "Returned goods", "quantity": "1",
             "unit_price": "100.00", "total": "100.00"}
        ]
    return {
        "credit_number": credit_number,
        "credit_date": "2025-03-15",
        "vendor_name": "ACME Ltd.",
        "vendor_vat_id": "TI12345679",
        "vendor_address": "Slovenska 1, 1000 Ljubljana",
        "customer_name": "Customer Inc.",
        "customer_vat_id": "TI87654321",
        "customer_address": "Prešernova 5, 2000 Maribor",
        "amount_net": net,
        "amount_vat": vat,
        "amount_gross": gross,
        "vat_rate": "22.0",
        "currency": "EUR",
        "original_invoice_number": "RAC-2024-0042",
        "reason": "return",
        "lines": lines,
    }


def test_credit_note_perfect_match():
    cn = _credit_note()
    result = compare_credit_note(cn, cn)
    assert all(v == 1.0 for v in result.values()), result


def test_credit_note_number_mismatch():
    result = compare_credit_note(_credit_note("CRN-1"), _credit_note("CRN-2"))
    assert result["credit_number"] == 0.0
    assert result["vendor_name"] == 1.0


def test_credit_note_amount_within_tolerance():
    result = compare_credit_note(
        _credit_note(gross="122.00"), _credit_note(gross="122.01")
    )
    assert result["amount_gross"] == 1.0


def test_credit_note_reason_mismatch():
    p = _credit_note()
    e = _credit_note()
    p["reason"] = "return"
    e["reason"] = "discount"
    result = compare_credit_note(p, e)
    assert result["reason"] == 0.0


def test_credit_note_critical_fields_set():
    agg = {
        "credit_number": 1.0,
        "credit_date": 0.9,
        "vendor_name": 1.0,
        "customer_name": 1.0,
        "amount_gross": 0.95,
        "reason": 0.5,  # not critical
    }
    crit = credit_note_critical_accuracy(agg)
    assert set(crit.keys()) == set(CREDIT_NOTE_CRITICAL_FIELDS)
    assert crit["credit_number"] == 1.0
    assert "reason" not in crit
