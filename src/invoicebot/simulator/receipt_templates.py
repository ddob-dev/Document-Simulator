"""ReportLab template for receipt PDFs (no line items)."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .fonts import register_fonts
from .templates import _make_styles, format_date_si, format_eur


def render_receipt(data: dict, output: Path) -> None:
    """Render a receipt dict to a PDF at ``output``."""
    regular, bold = register_fonts()
    _render_receipt(data, output, regular, bold)


def _render_receipt(data: dict, output: Path, regular: str, bold: str) -> None:
    st = _make_styles(regular, bold)
    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=25 * mm, rightMargin=25 * mm,
        topMargin=25 * mm, bottomMargin=25 * mm,
        title=f"Receipt {data.get('receipt_number', '')}",
        author=data.get("payee_name", ""),
    )
    story = []

    # --- header
    story.append(Paragraph("RECEIPT", st["title"]))
    story.append(Spacer(1, 6 * mm))

    # --- receipt meta (sequential, clear labels)
    meta_rows = [
        ["Receipt number:", data["receipt_number"]],
        ["Receipt date:",   format_date_si(data["receipt_date"])],
    ]
    meta = Table(meta_rows, colWidths=[45 * mm, 60 * mm], hAlign="LEFT")
    meta.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 10.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(meta)
    story.append(Spacer(1, 10 * mm))

    # --- parties (sequential, labeled)
    story.append(Paragraph("Received from:", st["h2"]))
    story.append(Paragraph(data["payer_name"], st["normal"]))
    story.append(Spacer(1, 6 * mm))

    story.append(Paragraph("Paid to:", st["h2"]))
    payee_block = f"<b>{data['payee_name']}</b>"
    if data.get("payee_vat_id"):
        payee_block += f"<br/>VAT ID: {data['payee_vat_id']}"
    story.append(Paragraph(payee_block, st["normal"]))
    story.append(Spacer(1, 10 * mm))

    # --- amount (prominent box)
    amount_table = Table(
        [[Paragraph(
            f"<font size='20'><b>{format_eur(data['amount'])}</b></font>",
            st["normal"],
        )]],
        colWidths=[160 * mm], rowHeights=[20 * mm],
    )
    amount_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ecf0f1")),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#2c3e50")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))
    story.append(amount_table)
    story.append(Spacer(1, 8 * mm))

    # --- payment info
    info_rows = [
        ["Currency:",       data.get("currency", "EUR")],
        ["Payment method:", data.get("payment_method") or "–"],
    ]
    if data.get("reference"):
        info_rows.append(["Reference:", data["reference"]])

    info = Table(info_rows, colWidths=[45 * mm, 100 * mm], hAlign="LEFT")
    info.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(info)
    story.append(Spacer(1, 15 * mm))

    # --- signature
    story.append(Paragraph("Signature: _______________________", st["normal"]))
    story.append(Paragraph("Date: ______________", st["normal"]))

    doc.build(story)