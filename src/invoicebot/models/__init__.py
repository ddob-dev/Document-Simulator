"""Pydantic data models for SmartDoc."""

from .contract import Contract
from .credit_note import CreditLine, CreditNote
from .delivery_note import DeliveryNote, DNLine
from .invoice import Invoice, InvoiceLine
from .proforma_invoice import PFLine, ProformaInvoice
from .purchase_order import POLine, PurchaseOrder
from .quote import Quote, QuoteLine
from .receipt import Receipt
from .record import DocType, ExtractionRecord
from .registry import (
    BUILTIN_TYPE_NAMES,
    DocumentTypeRegistry,
    DocumentTypeSpec,
    FieldSpec,
    get_registry,
    reset_registry,
)

__all__ = [
    # Invoice
    "Invoice",
    "InvoiceLine",
    # Contract
    "Contract",
    # Quote
    "Quote",
    "QuoteLine",
    # Receipt
    "Receipt",
    # Credit Note
    "CreditNote",
    "CreditLine",
    # Purchase Order (v1.4)
    "PurchaseOrder",
    "POLine",
    # Delivery Note (v1.4)
    "DeliveryNote",
    "DNLine",
    # Pro-forma Invoice (v1.4)
    "ProformaInvoice",
    "PFLine",
    # Record
    "ExtractionRecord",
    "DocType",
    # Registry (v1.5)
    "DocumentTypeRegistry",
    "DocumentTypeSpec",
    "FieldSpec",
    "get_registry",
    "reset_registry",
    "BUILTIN_TYPE_NAMES",
]
