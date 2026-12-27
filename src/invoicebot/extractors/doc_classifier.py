"""Multi-class document classification (8 types)."""

from __future__ import annotations

import re
from typing import Literal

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

# Signal patterns per doc type (English keywords).
# Each doc type gets its own set – classification counts how many
# patterns of each set match the text. Highest count wins.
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

# Tie-break priority: built-ins first (safest defaults), then new v1.4 types.
_TIE_BREAK_ORDER: tuple[DocType, ...] = (
    "invoice",
    "contract",
    "quote",
    "receipt",
    "credit_note",
    "purchase_order",
    "delivery_note",
    "proforma_invoice",
)


def classify_document(text: str) -> tuple[DocType, dict[str, int]]:
    """Classify a document into one of 8 types based on text signals.

    Algorithm:
      1. Count matches for each doc type's signal set
      2. Pick the doc type with the highest count
      3. On tie, use ``_TIE_BREAK_ORDER`` priority (invoice first)
      4. On all-zero, default to ``invoice`` (safe default)

    Args:
        text: Raw document text (from PDF extraction or OCR).

    Returns:
        ``(doc_type, signals_dict)`` where ``signals_dict`` has all 8
        counts keyed as ``{doc_type}_signals``:
        ``{"invoice_signals": int, "contract_signals": int,
           "quote_signals": int, "receipt_signals": int,
           "credit_note_signals": int, "purchase_order_signals": int,
           "delivery_note_signals": int, "proforma_invoice_signals": int}``.
    """
    counts = {
        dt: _count_signals(text, patterns)
        for dt, patterns in DOC_TYPE_SIGNALS.items()
    }
    signals_dict = {f"{dt}_signals": c for dt, c in counts.items()}

    max_count = max(counts.values())
    if max_count == 0:
        return "invoice", signals_dict

    # Tie-break using priority order
    for dt in _TIE_BREAK_ORDER:
        if counts[dt] == max_count:
            return dt, signals_dict

    # Fallback (should not happen – max_count >= 1 always has a match)
    return "invoice", signals_dict


def _count_signals(text: str, patterns: tuple[str, ...]) -> int:
    """Count how many of the given regex patterns match the text."""
    lowered = text.lower()
    return sum(1 for pat in patterns if re.search(pat, lowered))
