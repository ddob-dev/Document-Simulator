"""Multi-class document classification (built-in + custom types, v1.5)."""

from __future__ import annotations

import re
from typing import Literal

# Documentation type alias – the 8 built-in types (v1.4).
# Custom types are strings returned by classify_document.
DocType = Literal[
    "invoice",
    "contract",
    "quote",
    "receipt",
    "credit_note",
    "purchase_order",
    "delivery_note",
    "proforma_invoice",
]

# Built-in 8 signal sets (unchanged from v1.4)
DOC_TYPE_SIGNALS: dict[str, tuple[str, ...]] = {
    "invoice": (
        r"\binvoice\b",
        r"\bVAT\b",
        r"\btotal due\b",
        r"\bdue date\b",
        r"\breference\b",
        r"\bline items\b",
        r"\bnet\b",
        r"\bsubtotal\b",
        r"\binvoice number\b",
        r"\binvoice date\b",
    ),
    "contract": (
        r"\bcontract\b",
        r"\bparties\b",
        r"\bparty\b",
        r"\bvalidity\b",
        r"\bsign\w*",
        r"\barticle\s+\d+",
        r"\bobligations\b",
        r"\btermination\b",
        r"\bduration\b",
        r"\bcontract number\b",
        r"\beffective date\b",
    ),
    "quote": (
        r"\bquote\b",
        r"\bquotation\b",
        r"\bproposal\b",
        r"\bvalid until\b",
        r"\bvalidity\b",
        r"\bquote number\b",
        r"\bquote date\b",
    ),
    "receipt": (
        r"\breceipt\b",
        r"\bpaid\b",
        r"\bpayment method\b",
        r"\bpayer\b",
        r"\bpayee\b",
        r"\breceived from\b",
        r"\breceipt number\b",
        r"\breceipt date\b",
    ),
    "credit_note": (
        r"\bcredit note\b",
        r"\bcredit memo\b",
        r"\bcredit number\b",
        r"\brefund\b",
        r"\breturn\b",
        r"\bcorrection\b",
        r"\boriginal invoice\b",
    ),
    "purchase_order": (
        r"\bpurchase order\b",
        r"\bPO number\b",
        r"\bPO date\b",
        r"\bsupplier\b",
        r"\bbuyer\b",
        r"\bPO-\d{4}-\d{4}\b",
    ),
    "delivery_note": (
        r"\bdelivery note\b",
        r"\bDN number\b",
        r"\bDN date\b",
        r"\bships\b",
        r"\breceives\b",
        r"\bshipped\b",
        r"\bdelivered\b",
        r"\bdispatch\b",
        r"\bDN-\d{4}-\d{4}\b",
    ),
    "proforma_invoice": (
        r"\bpro-?forma\b",
        r"\bpro-?forma invoice\b",
        r"\bpro-?forma number\b",
        r"\bpro-?forma date\b",
        r"\bpayment purpose\b",
        r"\badvance payment\b",
        r"\bpayment request\b",
    ),
}

# Tie-break priority: built-in first (safest defaults), then custom in
# registry load order (alphabetical by filename).
_TIE_BREAK_ORDER: tuple[str, ...] = (
    "invoice",
    "contract",
    "quote",
    "receipt",
    "credit_note",
    "purchase_order",
    "delivery_note",
    "proforma_invoice",
)


def classify_document(text: str) -> tuple[str, dict[str, int]]:
    """Classify a document into a built-in or custom type.

    Algorithm:
      1. Count matches for each doc type's signal set (built-in + custom)
      2. Pick the doc type with the highest count
      3. On tie, use priority: built-in first (invoice > contract > ... >
         proforma_invoice), then custom types (in registry load order)
      4. On all-zero, default to ``invoice`` (safe default)

    Args:
        text: Raw document text (from PDF extraction or OCR).

    Returns:
        ``(doc_type, signals_dict)`` where ``signals_dict`` has one entry
        per registered type:
        ``{"invoice_signals": int, ..., "expense_report_signals": int}``.
    """
    all_signals: dict[str, tuple[str, ...]] = dict(DOC_TYPE_SIGNALS)
    custom_order: list[str] = []

    # Merge custom type signals (fail-soft: if registry cannot bootstrap,
    # we still have the built-in 8).
    try:
        from invoicebot.models.registry import get_registry

        registry = get_registry()
        for spec in registry.list_custom():
            if spec.detection_signals:
                all_signals[spec.name] = spec.detection_signals
                custom_order.append(spec.name)
    except Exception:
        # Registry unavailable (e.g. config not loadable) – use built-ins only
        pass

    # Count signals for each type
    counts = {
        dt: _count_signals(text, patterns)
        for dt, patterns in all_signals.items()
    }
    signals_dict = {f"{dt}_signals": c for dt, c in counts.items()}

    max_count = max(counts.values()) if counts else 0
    if max_count == 0:
        return "invoice", signals_dict

    # Tie-break: built-in first (safest default)
    for dt in _TIE_BREAK_ORDER:
        if counts.get(dt, 0) == max_count:
            return dt, signals_dict
    # Then custom types in registry load order
    for dt in custom_order:
        if counts.get(dt, 0) == max_count:
            return dt, signals_dict

    # Fallback (should not happen – max_count >= 1 always has a match)
    return "invoice", signals_dict


def _count_signals(text: str, patterns: tuple[str, ...]) -> int:
    """Count how many of the given regex patterns match the text.

    Invalid regex patterns (e.g. from a malformed custom type YAML) are
    skipped silently – the classifier still works with the remaining patterns.
    """
    lowered = text.lower()
    count = 0
    for pat in patterns:
        try:
            if re.search(pat, lowered):
                count += 1
        except re.error:
            # Invalid regex in custom type YAML – skip silently
            continue
    return count
