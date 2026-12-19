"""Document classification: invoice vs contract."""

from __future__ import annotations

import re
from typing import Literal

INVOICE_SIGNALS: tuple[str, ...] = (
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
)

CONTRACT_SIGNALS: tuple[str, ...] = (
    r"\bcontract\b",
    r"\bparties\b",
    r"\bparty\b",
    r"\bvalidity\b",
    r"\bsign\w*",       # sign, signed, signature(s), signing
    r"\barticle\s+\d+",
    r"\bobligations\b",
    r"\btermination\b",
    r"\bduration\b",
    r"\bcontract number\b",
    r"\beffective date\b",
)


def classify_document(
    text: str,
) -> tuple[Literal["invoice", "contract"], dict]:
    """Classify a document as invoice or contract based on text signals.

    Tie-break: ``invoice`` (safer default – invoices are the primary use case).

    Returns:
        (doc_type, signals_dict) where signals_dict has counts for debugging:
        ``{"invoice_signals": int, "contract_signals": int}``.
    """
    invoice_hits = _count_signals(text, INVOICE_SIGNALS)
    contract_hits = _count_signals(text, CONTRACT_SIGNALS)

    if contract_hits > invoice_hits:
        doc_type: Literal["invoice", "contract"] = "contract"
    else:
        doc_type = "invoice"

    return doc_type, {
        "invoice_signals": invoice_hits,
        "contract_signals": contract_hits,
    }


def _count_signals(text: str, patterns: tuple[str, ...]) -> int:
    lowered = text.lower()
    return sum(1 for pat in patterns if re.search(pat, lowered))