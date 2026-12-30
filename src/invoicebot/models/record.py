"""Extraction audit record – wraps any document type with pipeline metadata."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .contract import Contract
from .credit_note import CreditNote
from .delivery_note import DeliveryNote
from .invoice import Invoice
from .proforma_invoice import ProformaInvoice
from .purchase_order import PurchaseOrder
from .quote import Quote
from .receipt import Receipt


# Documentation type alias – the 8 built-in types (v1.4).
# Custom types are strings validated at runtime against the registry.
#
# NOT used as a field type anymore (v1.5+) – the field accepts any string
# and validates against the registry in a field_validator.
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


# The 8 payload fields (used by `is_custom` and `payload` properties)
_BUILTIN_PAYLOAD_FIELDS: tuple[str, ...] = (
    "invoice",
    "contract",
    "quote",
    "receipt",
    "credit_note",
    "purchase_order",
    "delivery_note",
    "proforma_invoice",
)


class ExtractionRecord(BaseModel):
    """Full audit record for one processed document.

    ``doc_type`` accepts any string but is validated at runtime against the
    document type registry (built-in + custom). Unknown types → ValidationError.

    Backwards compat:
      - v1.1–v1.4 records without ``doc_type`` → treated as ``doc_type="invoice"``.
      - Records without the v1.5 field (``custom``) → default to ``None``.

    For built-in doc_type, exactly one of the 8 payload fields is populated
    (``invoice``, ``contract``, ``quote``, ``receipt``, ``credit_note``,
    ``purchase_order``, ``delivery_note``, ``proforma_invoice``).

    For custom doc_type, ``custom`` holds a dict of the extracted fields
    (serialized from the dynamically-generated Pydantic model).
    """

    # ---- Identity ----------------------------------------------------------
    doc_id: str
    source_path: str
    processed_at: datetime

    # ---- Document type -----------------------------------------------------
    # v1.5: plain string + runtime validator (previously a Literal)
    doc_type: str = "invoice"

    # ---- Pipeline info -----------------------------------------------------
    text_method: Literal["digital", "ocr"]
    text_length: int
    model: str
    prompt_version: str

    # ---- Extracted data – built-in types (exactly one populated) -----------
    invoice: Invoice | None = None
    contract: Contract | None = None
    quote: Quote | None = None
    receipt: Receipt | None = None
    credit_note: CreditNote | None = None
    purchase_order: PurchaseOrder | None = None
    delivery_note: DeliveryNote | None = None
    proforma_invoice: ProformaInvoice | None = None

    # ---- Extracted data – custom types (v1.5) ------------------------------
    # Dict of fields serialized from the dynamically-generated Pydantic model
    # (see models/dynamic.py). Populated only when doc_type is a custom type.
    custom: dict[str, Any] | None = None

    # ---- Quality -----------------------------------------------------------
    confidence: float = Field(ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    needs_review: bool = False

    # ---- Audit -------------------------------------------------------------
    raw_llm_response: str = ""
    duration_ms: int = 0

    # ---- Config ------------------------------------------------------------
    model_config = ConfigDict(extra="ignore")

    # ---- Validators --------------------------------------------------------

    @field_validator("doc_type")
    @classmethod
    def _validate_doc_type(cls, v: str) -> str:
        """Validate doc_type against the document type registry.

        Accepts any registered type: the 8 built-ins + any custom types
        loaded from ``config/custom_types/*.yaml``.

        Defensive: if the registry fails to bootstrap (e.g. config not
        available in some unit test environment), falls back to the
        built-in type names so built-in tests still pass.

        Raises:
            ValueError: if ``v`` is not a registered doc type.
        """
        try:
            from invoicebot.models.registry import (
                BUILTIN_TYPE_NAMES,
                get_registry,
            )

            registry = get_registry()
            if registry.has(v):
                return v
            known = sorted(registry.known_types())
            raise ValueError(
                f"Unknown doc_type: {v!r}. Known: {known}"
            )
        except ValueError:
            # Our own "unknown doc_type" error – re-raise
            raise
        except Exception as exc:
            # Registry failed to bootstrap (missing config in tests?):
            # fall back to built-in type names so built-in tests pass.
            from invoicebot.models.registry import BUILTIN_TYPE_NAMES

            if v in BUILTIN_TYPE_NAMES:
                return v
            raise ValueError(
                f"Unknown doc_type: {v!r} "
                f"(registry unavailable: {type(exc).__name__}; "
                f"built-in types: {sorted(BUILTIN_TYPE_NAMES)})"
            ) from exc

    # ---- Convenience properties --------------------------------------------

    @property
    def is_custom(self) -> bool:
        """True if doc_type is a custom (YAML-defined) type."""
        try:
            from invoicebot.models.registry import get_registry

            registry = get_registry()
            if registry.has(self.doc_type):
                return not registry.get(self.doc_type).is_builtin
        except Exception:
            pass
        # Fallback: if doc_type is not one of the 8 built-ins → treat as custom
        return self.doc_type not in _BUILTIN_PAYLOAD_FIELDS

    @property
    def payload(self) -> BaseModel | dict[str, Any] | None:
        """Return the populated payload (Pydantic model or dict).

        For built-in doc_type: returns the Pydantic model instance
        (``invoice``, ``contract``, …).

        For custom doc_type: returns the ``custom`` dict.

        Returns None if nothing is populated.
        """
        if self.doc_type in _BUILTIN_PAYLOAD_FIELDS:
            return getattr(self, self.doc_type, None)
        return self.custom
