"""Compare predicted invoices against ground truth for benchmark metrics."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

# Tolerances
AMOUNT_TOLERANCE = Decimal("0.01")

# Fields compared as exact strings
STRING_FIELDS: tuple[str, ...] = (
    "invoice_number",
    "invoice_date",
    "due_date",
    "vendor_name",
    "vendor_vat_id",
    "vendor_address",
    "vendor_iban",
    "customer_name",
    "customer_vat_id",
    "currency",
    "reference",
)

# Fields compared as numbers (Decimal with tolerance)
AMOUNT_FIELDS: tuple[str, ...] = (
    "amount_net",
    "amount_vat",
    "amount_gross",
    "vat_rate",
)

# Critical fields – used by benchmark to decide pass/fail
CRITICAL_FIELDS: tuple[str, ...] = (
    "invoice_number",
    "invoice_date",
    "vendor_name",
    "amount_gross",
)


# ---------------------------------------------------------------- helpers


def _to_decimal(value: Any) -> Decimal | None:
    """Coerce a value to Decimal. Returns None for empty/invalid."""
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _amounts_equal(a: Any, b: Any, tol: Decimal = AMOUNT_TOLERANCE) -> bool:
    """Compare two numeric values with tolerance. Both None → True."""
    da, db = _to_decimal(a), _to_decimal(b)
    if da is None and db is None:
        return True
    if da is None or db is None:
        return False
    return abs(da - db) <= tol


def _strings_equal(a: Any, b: Any) -> bool:
    """Compare strings, treating None and '' as equal."""
    sa = "" if a is None else str(a).strip()
    sb = "" if b is None else str(b).strip()
    return sa == sb


# ---------------------------------------------------------------- public API


def compare_invoice(
    predicted: dict,
    expected: dict,
    *,
    amount_tolerance: Decimal = AMOUNT_TOLERANCE,
) -> dict[str, float]:
    """Compare one predicted invoice to its ground truth.

    Args:
        predicted: Predicted invoice dict (from ``Invoice.model_dump(mode="json")``).
        expected: Ground-truth invoice dict (from simulator).
        amount_tolerance: Absolute tolerance for numeric fields.

    Returns:
        Dictionary ``{field_name: accuracy}`` where accuracy is:
        - ``1.0`` (match) or ``0.0`` (no match) for scalar fields
        - partial fraction in ``[0.0, 1.0]`` for line-level aggregate fields
    """
    results: dict[str, float] = {}

    # --- scalar strings
    for field in STRING_FIELDS:
        results[field] = 1.0 if _strings_equal(predicted.get(field), expected.get(field)) else 0.0

    # --- scalar amounts
    for field in AMOUNT_FIELDS:
        results[field] = 1.0 if _amounts_equal(predicted.get(field), expected.get(field), amount_tolerance) else 0.0

    # --- lines count
    plines = predicted.get("lines") or []
    elines = expected.get("lines") or []
    results["lines_count"] = 1.0 if len(plines) == len(elines) else 0.0

    # --- line-level partial accuracy (against expected line count)
    if elines:
        n = len(elines)
        desc_matches = 0
        total_matches = 0
        for i in range(min(len(plines), n)):
            pl, el = plines[i], elines[i]
            if _strings_equal(pl.get("description"), el.get("description")):
                desc_matches += 1
            if _amounts_equal(pl.get("total"), el.get("total"), amount_tolerance):
                total_matches += 1
        results["line_description"] = desc_matches / n
        results["line_total"] = total_matches / n
    else:
        # Both empty → perfect
        results["line_description"] = 1.0
        results["line_total"] = 1.0

    return results


def aggregate_accuracy(
    per_record: list[dict[str, float]],
) -> dict[str, float]:
    """Aggregate per-record field accuracies into mean per field.

    Handles mixed doc types: each field is averaged only over records that
    actually contain it. This means invoice fields are averaged only over
    invoice records and contract fields only over contract records – no
    cross-type penalization.

    Args:
        per_record: List of dicts (each returned by compare_invoice or
            compare_contract). Records may have different field sets.

    Returns:
        Dictionary ``{field_name: mean_accuracy}`` (0.0–1.0). Empty if no
        records. Each field appears if at least one record contains it.
    """
    if not per_record:
        return {}

    # Union of all fields across all records
    all_fields: set[str] = set()
    for r in per_record:
        all_fields.update(r.keys())

    result: dict[str, float] = {}
    for field in all_fields:
        # Average only over records that HAVE this field
        values = [r[field] for r in per_record if field in r]
        if values:
            result[field] = sum(values) / len(values)
            
    return result


def overall_accuracy(aggregated: dict[str, float]) -> float:
    """Mean of all per-field accuracies."""
    if not aggregated:
        return 0.0
    return sum(aggregated.values()) / len(aggregated)


def critical_accuracy(aggregated: dict[str, float]) -> dict[str, float]:
    """Subset of aggregated accuracies for critical fields."""
    return {f: aggregated.get(f, 0.0) for f in CRITICAL_FIELDS}



# ====================================================================
# Contract comparison (v1.2)
# ====================================================================

# Fields compared as exact strings
CONTRACT_STRING_FIELDS: tuple[str, ...] = (
    "contract_number",
    "contract_date",
    "effective_date",
    "end_date",
    "party_a_name",
    "party_a_vat_id",
    "party_a_address",
    "party_b_name",
    "party_b_vat_id",
    "party_b_address",
    "currency",
    "contract_type",
    "termination_terms",
)

# Fields compared as numbers (Decimal with tolerance)
CONTRACT_AMOUNT_FIELDS: tuple[str, ...] = (
    "contract_value",
)

# Integer fields compared exactly
CONTRACT_INT_FIELDS: tuple[str, ...] = (
    "payment_terms",
)

# Critical fields – used by benchmark to decide pass/fail
CONTRACT_CRITICAL_FIELDS: tuple[str, ...] = (
    "contract_number",
    "effective_date",
    "party_a_name",
    "party_b_name",
    "contract_value",
)


def compare_contract(
    predicted: dict,
    expected: dict,
    *,
    amount_tolerance: Decimal = AMOUNT_TOLERANCE,
) -> dict[str, float]:
    """Compare one predicted contract to its ground truth.

    Args:
        predicted: Predicted contract dict (from ``Contract.model_dump(mode="json")``).
        expected: Ground-truth contract dict (from simulator).
        amount_tolerance: Absolute tolerance for numeric fields.

    Returns:
        Dictionary ``{field_name: accuracy}`` where accuracy is:
        - ``1.0`` (match) or ``0.0`` (no match) for scalar fields
        - partial fraction in ``[0.0, 1.0]`` for obligation-level aggregate
    """
    results: dict[str, float] = {}

    # --- scalar strings
    for field in CONTRACT_STRING_FIELDS:
        results[field] = 1.0 if _strings_equal(
            predicted.get(field), expected.get(field)
        ) else 0.0

    # --- scalar amounts
    for field in CONTRACT_AMOUNT_FIELDS:
        results[field] = 1.0 if _amounts_equal(
            predicted.get(field), expected.get(field), amount_tolerance
        ) else 0.0

    # --- integer fields (payment_terms)
    for field in CONTRACT_INT_FIELDS:
        pv = predicted.get(field)
        ev = expected.get(field)
        # Treat None and None as equal; different types as mismatch
        if pv is None and ev is None:
            results[field] = 1.0
        else:
            try:
                results[field] = 1.0 if int(pv) == int(ev) else 0.0
            except (TypeError, ValueError):
                results[field] = 0.0

    # --- obligations count
    pobls = predicted.get("key_obligations") or []
    eobls = expected.get("key_obligations") or []
    results["obligations_count"] = (
        1.0 if len(pobls) == len(eobls) else 0.0
    )

    # --- obligation-level partial accuracy (against expected count)
    if eobls:
        n = len(eobls)
        matches = 0
        for i in range(min(len(pobls), n)):
            if _strings_equal(pobls[i], eobls[i]):
                matches += 1
        results["obligations_match"] = matches / n
    else:
        results["obligations_match"] = 1.0

    return results


def contract_critical_accuracy(
    aggregated: dict[str, float],
) -> dict[str, float]:
    """Subset of aggregated accuracies for contract critical fields."""
    return {f: aggregated.get(f, 0.0) for f in CONTRACT_CRITICAL_FIELDS}



# ====================================================================
# Quote comparison (v1.3)
# ====================================================================

QUOTE_STRING_FIELDS: tuple[str, ...] = (
    "quote_number",
    "quote_date",
    "valid_until",
    "vendor_name",
    "vendor_vat_id",
    "vendor_address",
    "customer_name",
    "customer_vat_id",
    "customer_address",
    "currency",
    "terms",
)

QUOTE_AMOUNT_FIELDS: tuple[str, ...] = (
    "amount_net", "amount_vat", "amount_gross", "vat_rate",
)

QUOTE_CRITICAL_FIELDS: tuple[str, ...] = (
    "quote_number",
    "quote_date",
    "vendor_name",
    "customer_name",
    "amount_gross",
)


def compare_quote(
    predicted: dict,
    expected: dict,
    *,
    amount_tolerance: Decimal = AMOUNT_TOLERANCE,
) -> dict[str, float]:
    """Compare one predicted quote to its ground truth."""
    results: dict[str, float] = {}

    for field in QUOTE_STRING_FIELDS:
        results[field] = 1.0 if _strings_equal(
            predicted.get(field), expected.get(field)
        ) else 0.0

    for field in QUOTE_AMOUNT_FIELDS:
        results[field] = 1.0 if _amounts_equal(
            predicted.get(field), expected.get(field), amount_tolerance
        ) else 0.0

    # --- lines
    plines = predicted.get("lines") or []
    elines = expected.get("lines") or []
    results["lines_count"] = 1.0 if len(plines) == len(elines) else 0.0

    if elines:
        n = len(elines)
        desc_matches = 0
        total_matches = 0
        for i in range(min(len(plines), n)):
            pl, el = plines[i], elines[i]
            if _strings_equal(pl.get("description"), el.get("description")):
                desc_matches += 1
            if _amounts_equal(pl.get("total"), el.get("total"), amount_tolerance):
                total_matches += 1
        results["line_description"] = desc_matches / n
        results["line_total"] = total_matches / n
    else:
        results["line_description"] = 1.0
        results["line_total"] = 1.0

    return results


def quote_critical_accuracy(
    aggregated: dict[str, float],
) -> dict[str, float]:
    """Subset of aggregated accuracies for quote critical fields."""
    return {f: aggregated.get(f, 0.0) for f in QUOTE_CRITICAL_FIELDS}


# ====================================================================
# Receipt comparison (v1.3)
# ====================================================================

RECEIPT_STRING_FIELDS: tuple[str, ...] = (
    "receipt_number",
    "receipt_date",
    "payer_name",
    "payee_name",
    "payee_vat_id",
    "currency",
    "payment_method",
    "reference",
)

RECEIPT_AMOUNT_FIELDS: tuple[str, ...] = ("amount",)

RECEIPT_CRITICAL_FIELDS: tuple[str, ...] = (
    "receipt_date",
    "payer_name",
    "payee_name",
    "amount",
)


def compare_receipt(
    predicted: dict,
    expected: dict,
    *,
    amount_tolerance: Decimal = AMOUNT_TOLERANCE,
) -> dict[str, float]:
    """Compare one predicted receipt to its ground truth.

    Receipts have no line items – no lines_count / line_description fields.
    """
    results: dict[str, float] = {}

    for field in RECEIPT_STRING_FIELDS:
        results[field] = 1.0 if _strings_equal(
            predicted.get(field), expected.get(field)
        ) else 0.0

    for field in RECEIPT_AMOUNT_FIELDS:
        results[field] = 1.0 if _amounts_equal(
            predicted.get(field), expected.get(field), amount_tolerance
        ) else 0.0

    return results


def receipt_critical_accuracy(
    aggregated: dict[str, float],
) -> dict[str, float]:
    """Subset of aggregated accuracies for receipt critical fields."""
    return {f: aggregated.get(f, 0.0) for f in RECEIPT_CRITICAL_FIELDS}


# ====================================================================
# Credit Note comparison (v1.3)
# ====================================================================

CREDIT_NOTE_STRING_FIELDS: tuple[str, ...] = (
    "credit_number",
    "credit_date",
    "vendor_name",
    "vendor_vat_id",
    "vendor_address",
    "customer_name",
    "customer_vat_id",
    "customer_address",
    "currency",
    "original_invoice_number",
    "reason",
)

CREDIT_NOTE_AMOUNT_FIELDS: tuple[str, ...] = (
    "amount_net", "amount_vat", "amount_gross", "vat_rate",
)

CREDIT_NOTE_CRITICAL_FIELDS: tuple[str, ...] = (
    "credit_number",
    "credit_date",
    "vendor_name",
    "customer_name",
    "amount_gross",
)


def compare_credit_note(
    predicted: dict,
    expected: dict,
    *,
    amount_tolerance: Decimal = AMOUNT_TOLERANCE,
) -> dict[str, float]:
    """Compare one predicted credit note to its ground truth."""
    results: dict[str, float] = {}

    for field in CREDIT_NOTE_STRING_FIELDS:
        results[field] = 1.0 if _strings_equal(
            predicted.get(field), expected.get(field)
        ) else 0.0

    for field in CREDIT_NOTE_AMOUNT_FIELDS:
        results[field] = 1.0 if _amounts_equal(
            predicted.get(field), expected.get(field), amount_tolerance
        ) else 0.0

    # --- lines
    plines = predicted.get("lines") or []
    elines = expected.get("lines") or []
    results["lines_count"] = 1.0 if len(plines) == len(elines) else 0.0

    if elines:
        n = len(elines)
        desc_matches = 0
        total_matches = 0
        for i in range(min(len(plines), n)):
            pl, el = plines[i], elines[i]
            if _strings_equal(pl.get("description"), el.get("description")):
                desc_matches += 1
            if _amounts_equal(pl.get("total"), el.get("total"), amount_tolerance):
                total_matches += 1
        results["line_description"] = desc_matches / n
        results["line_total"] = total_matches / n
    else:
        results["line_description"] = 1.0
        results["line_total"] = 1.0

    return results


def credit_note_critical_accuracy(
    aggregated: dict[str, float],
) -> dict[str, float]:
    """Subset of aggregated accuracies for credit note critical fields."""
    return {f: aggregated.get(f, 0.0) for f in CREDIT_NOTE_CRITICAL_FIELDS}



# ====================================================================
# Purchase Order comparison (v1.4)
# ====================================================================

PO_STRING_FIELDS: tuple[str, ...] = (
    "po_number", "po_date", "delivery_date",
    "supplier_name", "supplier_vat_id", "supplier_address",
    "buyer_name", "buyer_vat_id", "buyer_address",
    "currency", "terms", "reference",
)

PO_AMOUNT_FIELDS: tuple[str, ...] = (
    "amount_net", "amount_vat", "amount_gross", "vat_rate",
)

PO_CRITICAL_FIELDS: tuple[str, ...] = (
    "po_number", "po_date", "supplier_name", "buyer_name", "amount_gross",
)


def compare_purchase_order(
    predicted: dict,
    expected: dict,
    *,
    amount_tolerance: Decimal = AMOUNT_TOLERANCE,
) -> dict[str, float]:
    """Compare one predicted PO to its ground truth."""
    results: dict[str, float] = {}

    for field in PO_STRING_FIELDS:
        results[field] = 1.0 if _strings_equal(
            predicted.get(field), expected.get(field)
        ) else 0.0

    for field in PO_AMOUNT_FIELDS:
        results[field] = 1.0 if _amounts_equal(
            predicted.get(field), expected.get(field), amount_tolerance
        ) else 0.0

    plines = predicted.get("lines") or []
    elines = expected.get("lines") or []
    results["lines_count"] = 1.0 if len(plines) == len(elines) else 0.0

    if elines:
        n = len(elines)
        desc_matches = 0
        total_matches = 0
        for i in range(min(len(plines), n)):
            pl, el = plines[i], elines[i]
            if _strings_equal(pl.get("description"), el.get("description")):
                desc_matches += 1
            if _amounts_equal(pl.get("total"), el.get("total"), amount_tolerance):
                total_matches += 1
        results["line_description"] = desc_matches / n
        results["line_total"] = total_matches / n
    else:
        results["line_description"] = 1.0
        results["line_total"] = 1.0

    return results


def purchase_order_critical_accuracy(
    aggregated: dict[str, float],
) -> dict[str, float]:
    """Subset of aggregated accuracies for PO critical fields."""
    return {f: aggregated.get(f, 0.0) for f in PO_CRITICAL_FIELDS}


# ====================================================================
# Delivery Note comparison (v1.4 – NO PRICES, NO line_total)
# ====================================================================

DN_STRING_FIELDS: tuple[str, ...] = (
    "dn_number", "dn_date", "delivery_date",
    "vendor_name", "vendor_vat_id", "vendor_address",
    "customer_name", "customer_vat_id", "customer_address",
    "reference", "notes",
)

DN_CRITICAL_FIELDS: tuple[str, ...] = (
    "dn_number", "dn_date", "vendor_name", "customer_name",
)


def compare_delivery_note(
    predicted: dict,
    expected: dict,
    *,
    amount_tolerance: Decimal = AMOUNT_TOLERANCE,
) -> dict[str, float]:
    """Compare one predicted DN to its ground truth.

    DN has NO prices:
    - No amount_* fields (no amount sum check)
    - Line comparison: description, quantity, unit (NO line_total)
    """
    results: dict[str, float] = {}

    for field in DN_STRING_FIELDS:
        results[field] = 1.0 if _strings_equal(
            predicted.get(field), expected.get(field)
        ) else 0.0

    plines = predicted.get("lines") or []
    elines = expected.get("lines") or []
    results["lines_count"] = 1.0 if len(plines) == len(elines) else 0.0

    if elines:
        n = len(elines)
        desc_matches = 0
        qty_matches = 0
        unit_matches = 0
        for i in range(min(len(plines), n)):
            pl, el = plines[i], elines[i]
            if _strings_equal(pl.get("description"), el.get("description")):
                desc_matches += 1
            if _amounts_equal(pl.get("quantity"), el.get("quantity"), amount_tolerance):
                qty_matches += 1
            if _strings_equal(pl.get("unit"), el.get("unit")):
                unit_matches += 1
        results["line_description"] = desc_matches / n
        results["line_quantity"] = qty_matches / n
        results["line_unit"] = unit_matches / n
    else:
        results["line_description"] = 1.0
        results["line_quantity"] = 1.0
        results["line_unit"] = 1.0

    return results


def delivery_note_critical_accuracy(
    aggregated: dict[str, float],
) -> dict[str, float]:
    """Subset of aggregated accuracies for DN critical fields."""
    return {f: aggregated.get(f, 0.0) for f in DN_CRITICAL_FIELDS}


# ====================================================================
# Pro-forma Invoice comparison (v1.4)
# ====================================================================

PF_STRING_FIELDS: tuple[str, ...] = (
    "proforma_number", "proforma_date", "valid_until",
    "vendor_name", "vendor_vat_id", "vendor_address", "vendor_iban",
    "customer_name", "customer_vat_id", "customer_address",
    "currency", "reference", "payment_purpose", "notes",
)

PF_AMOUNT_FIELDS: tuple[str, ...] = (
    "amount_net", "amount_vat", "amount_gross", "vat_rate",
)

PF_CRITICAL_FIELDS: tuple[str, ...] = (
    "proforma_number", "proforma_date",
    "vendor_name", "customer_name", "amount_gross",
)


def compare_proforma_invoice(
    predicted: dict,
    expected: dict,
    *,
    amount_tolerance: Decimal = AMOUNT_TOLERANCE,
) -> dict[str, float]:
    """Compare one predicted PF to its ground truth."""
    results: dict[str, float] = {}

    for field in PF_STRING_FIELDS:
        results[field] = 1.0 if _strings_equal(
            predicted.get(field), expected.get(field)
        ) else 0.0

    for field in PF_AMOUNT_FIELDS:
        results[field] = 1.0 if _amounts_equal(
            predicted.get(field), expected.get(field), amount_tolerance
        ) else 0.0

    plines = predicted.get("lines") or []
    elines = expected.get("lines") or []
    results["lines_count"] = 1.0 if len(plines) == len(elines) else 0.0

    if elines:
        n = len(elines)
        desc_matches = 0
        total_matches = 0
        for i in range(min(len(plines), n)):
            pl, el = plines[i], elines[i]
            if _strings_equal(pl.get("description"), el.get("description")):
                desc_matches += 1
            if _amounts_equal(pl.get("total"), el.get("total"), amount_tolerance):
                total_matches += 1
        results["line_description"] = desc_matches / n
        results["line_total"] = total_matches / n
    else:
        results["line_description"] = 1.0
        results["line_total"] = 1.0

    return results


def proforma_invoice_critical_accuracy(
    aggregated: dict[str, float],
) -> dict[str, float]:
    """Subset of aggregated accuracies for PF critical fields."""
    return {f: aggregated.get(f, 0.0) for f in PF_CRITICAL_FIELDS}



# ====================================================================
# Custom type comparison (v1.5)
# ====================================================================


def compare_custom(
    predicted: dict,
    expected: dict,
    spec,  # DocumentTypeSpec
    *,
    amount_tolerance: Decimal = AMOUNT_TOLERANCE,
) -> dict[str, float]:
    """Compare custom type documents using spec.fields as guide.

    For ``list`` fields:
      - ``{field}_count`` – exact count match
      - ``{field}_match`` – fraction of items matched by first field (usually description)

    For ``decimal``: amount tolerance.
    For ``int``: exact equality (both None → 1.0).
    For ``str``/``date``: string equality (after strip).
    """
    results: dict[str, float] = {}

    for field in spec.fields:
        name = field.name
        ftype = field.type

        if ftype == "list":
            pv = predicted.get(name) or []
            ev = expected.get(name) or []
            results[f"{name}_count"] = 1.0 if len(pv) == len(ev) else 0.0
            if ev:
                n = len(ev)
                matched = 0
                key_field = (
                    field.item_fields[0] if field.item_fields else "description"
                )
                for i in range(min(len(pv), n)):
                    pl = pv[i] if isinstance(pv[i], dict) else pv[i].model_dump()
                    el = ev[i] if isinstance(ev[i], dict) else ev[i].model_dump()
                    if _strings_equal(pl.get(key_field), el.get(key_field)):
                        matched += 1
                results[f"{name}_match"] = matched / n
            else:
                results[f"{name}_match"] = 1.0

        elif ftype == "decimal":
            results[name] = 1.0 if _amounts_equal(
                predicted.get(name), expected.get(name), amount_tolerance
            ) else 0.0

        elif ftype == "int":
            pv = predicted.get(name)
            ev = expected.get(name)
            if pv is None and ev is None:
                results[name] = 1.0
            else:
                try:
                    results[name] = 1.0 if int(pv) == int(ev) else 0.0
                except (TypeError, ValueError):
                    results[name] = 0.0

        else:
            # str / date
            results[name] = 1.0 if _strings_equal(
                predicted.get(name), expected.get(name)
            ) else 0.0

    return results


def custom_critical_accuracy(
    aggregated: dict[str, float],
    spec,  # DocumentTypeSpec
) -> dict[str, float]:
    """Subset of aggregated accuracies for custom type critical fields."""
    return {f: aggregated.get(f, 0.0) for f in spec.critical_fields}
