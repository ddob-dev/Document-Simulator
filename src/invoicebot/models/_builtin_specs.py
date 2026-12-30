"""Built-in document type specs (unified representation for registry)."""

from __future__ import annotations

from pathlib import Path

from .contract import Contract
from .credit_note import CreditNote
from .delivery_note import DeliveryNote
from .invoice import Invoice
from .proforma_invoice import ProformaInvoice
from .purchase_order import PurchaseOrder
from .quote import Quote
from .receipt import Receipt
from .registry import DocumentTypeSpec


def build_builtin_specs() -> list[DocumentTypeSpec]:
    """Return one DocumentTypeSpec per built-in type (8 total).

    Note: built-in validators / exporters still use hardcoded dicts in
    cli.py. The spec here is used for:
      - `invoicebot types` listing
      - classifier signal lookup (Step 4)
      - comparison critical field lookup
    """
    return [
        DocumentTypeSpec(
            name="invoice",
            display_name="Invoice",
            description="",
            number_field="invoice_number",
            number_prefix="RAC-",
            number_format="RAC-YYYY-NNNN",
            fields=[],  # built-ins don't use YAML field spec
            critical_fields=(
                "invoice_number", "invoice_date",
                "vendor_name", "amount_gross",
            ),
            rules=[],
            detection_signals=(
                r"\binvoice\b", r"\bVAT\b", r"\btotal due\b",
                r"\bdue date\b", r"\breference\b", r"\bline items\b",
                r"\bnet\b", r"\bsubtotal\b",
                r"\binvoice number\b", r"\binvoice date\b",
            ),
            prompt_path=Path("config/prompts/invoice_v1.0.txt"),
            fallback_prompt_path=Path("config/prompts/invoice_simple.txt"),
            simulator_hints={},
            is_builtin=True,
            model_class=Invoice,
        ),
        DocumentTypeSpec(
            name="contract",
            display_name="Contract",
            description="",
            number_field="contract_number",
            number_prefix="CON-",
            number_format="CON-YYYY-NNNN",
            fields=[],
            critical_fields=(
                "contract_number", "effective_date",
                "party_a_name", "party_b_name", "contract_value",
            ),
            rules=[],
            detection_signals=(
                r"\bcontract\b", r"\bparties\b", r"\bparty\b",
                r"\bvalidity\b", r"\bsign\w*", r"\barticle\s+\d+",
                r"\bobligations\b", r"\btermination\b",
                r"\bduration\b", r"\bcontract number\b",
                r"\beffective date\b",
            ),
            prompt_path=Path("config/prompts/contract_v1.0.txt"),
            fallback_prompt_path=Path("config/prompts/contract_simple.txt"),
            simulator_hints={},
            is_builtin=True,
            model_class=Contract,
        ),
        DocumentTypeSpec(
            name="quote",
            display_name="Quote",
            description="",
            number_field="quote_number",
            number_prefix="QTE-",
            number_format="QTE-YYYY-NNNN",
            fields=[],
            critical_fields=(
                "quote_number", "quote_date",
                "vendor_name", "customer_name", "amount_gross",
            ),
            rules=[],
            detection_signals=(
                r"\bquote\b", r"\bquotation\b", r"\bproposal\b",
                r"\bvalid until\b", r"\bvalidity\b",
                r"\bquote number\b", r"\bquote date\b",
            ),
            prompt_path=Path("config/prompts/quote_v1.0.txt"),
            fallback_prompt_path=Path("config/prompts/quote_simple.txt"),
            simulator_hints={},
            is_builtin=True,
            model_class=Quote,
        ),
        DocumentTypeSpec(
            name="receipt",
            display_name="Receipt",
            description="",
            number_field="receipt_number",
            number_prefix="RCP-",
            number_format="RCP-YYYY-NNNN",
            fields=[],
            critical_fields=(
                "receipt_date", "payer_name", "payee_name", "amount",
            ),
            rules=[],
            detection_signals=(
                r"\breceipt\b", r"\bpaid\b", r"\bpayment method\b",
                r"\bpayer\b", r"\bpayee\b", r"\breceived from\b",
                r"\breceipt number\b", r"\breceipt date\b",
            ),
            prompt_path=Path("config/prompts/receipt_v1.0.txt"),
            fallback_prompt_path=Path("config/prompts/receipt_simple.txt"),
            simulator_hints={},
            is_builtin=True,
            model_class=Receipt,
        ),
        DocumentTypeSpec(
            name="credit_note",
            display_name="Credit Note",
            description="",
            number_field="credit_number",
            number_prefix="CRN-",
            number_format="CRN-YYYY-NNNN",
            fields=[],
            critical_fields=(
                "credit_number", "credit_date",
                "vendor_name", "customer_name", "amount_gross",
            ),
            rules=[],
            detection_signals=(
                r"\bcredit note\b", r"\bcredit memo\b",
                r"\bcredit number\b", r"\brefund\b",
                r"\breturn\b", r"\bcorrection\b",
                r"\boriginal invoice\b",
            ),
            prompt_path=Path("config/prompts/credit_note_v1.0.txt"),
            fallback_prompt_path=Path("config/prompts/credit_note_simple.txt"),
            simulator_hints={},
            is_builtin=True,
            model_class=CreditNote,
        ),
        DocumentTypeSpec(
            name="purchase_order",
            display_name="Purchase Order",
            description="",
            number_field="po_number",
            number_prefix="PO-",
            number_format="PO-YYYY-NNNN",
            fields=[],
            critical_fields=(
                "po_number", "po_date",
                "supplier_name", "buyer_name", "amount_gross",
            ),
            rules=[],
            detection_signals=(
                r"\bpurchase order\b", r"\bPO number\b", r"\bPO date\b",
                r"\bsupplier\b", r"\bbuyer\b", r"\bPO-\d{4}-\d{4}\b",
            ),
            prompt_path=Path("config/prompts/purchase_order_v1.0.txt"),
            fallback_prompt_path=Path("config/prompts/purchase_order_simple.txt"),
            simulator_hints={},
            is_builtin=True,
            model_class=PurchaseOrder,
        ),
        DocumentTypeSpec(
            name="delivery_note",
            display_name="Delivery Note",
            description="",
            number_field="dn_number",
            number_prefix="DN-",
            number_format="DN-YYYY-NNNN",
            fields=[],
            critical_fields=(
                "dn_number", "dn_date", "vendor_name", "customer_name",
            ),
            rules=[],
            detection_signals=(
                r"\bdelivery note\b", r"\bDN number\b", r"\bDN date\b",
                r"\bships\b", r"\breceives\b",
                r"\bshipped\b", r"\bdelivered\b",
                r"\bdispatch\b", r"\bDN-\d{4}-\d{4}\b",
            ),
            prompt_path=Path("config/prompts/delivery_note_v1.0.txt"),
            fallback_prompt_path=Path("config/prompts/delivery_note_simple.txt"),
            simulator_hints={},
            is_builtin=True,
            model_class=DeliveryNote,
        ),
        DocumentTypeSpec(
            name="proforma_invoice",
            display_name="Pro-forma Invoice",
            description="",
            number_field="proforma_number",
            number_prefix="PF-",
            number_format="PF-YYYY-NNNN",
            fields=[],
            critical_fields=(
                "proforma_number", "proforma_date",
                "vendor_name", "customer_name", "amount_gross",
            ),
            rules=[],
            detection_signals=(
                r"\bpro-?forma\b", r"\bpro-?forma invoice\b",
                r"\bpro-?forma number\b", r"\bpro-?forma date\b",
                r"\bpayment purpose\b", r"\badvance payment\b",
                r"\bpayment request\b",
            ),
            prompt_path=Path("config/prompts/proforma_invoice_v1.0.txt"),
            fallback_prompt_path=Path("config/prompts/proforma_invoice_simple.txt"),
            simulator_hints={},
            is_builtin=True,
            model_class=ProformaInvoice,
        ),
    ]