"""ReportLab template for credit note PDFs."""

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


def render_credit_note(data: dict, output: Path) -> None:
    """Render a credit note dict to a PDF at ``output``."""
    regular, bold = register_fonts()
    _render_credit_note(data, output, regular, bold)


def _render_credit_note(
    data: dict, output: Path, regular: str, bold: str
) -> None:
    st = _make_styles(regular, bold)
    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Credit Note {data.get('credit_number', '')}",
        author=data.get("vendor_name", ""),
    )
    story = []

    # --- header (red banner to distinguish from invoice)
    bar = Table(
        [[Paragraph(
            f"<font color='white' size='16'><b>CREDIT NOTE</b></font>"
            f"<font color='white' size='11'>   {data['credit_number']}</font>",
            st["normal"],
        )]],
        colWidths=[174 * mm], rowHeights=[14 * mm],
    )
    bar.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#8e44ad")),  # purple
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(bar)
    story.append(Spacer(1, 6 * mm))

    # --- meta
    meta_rows = [
        ["Credit number:",    data["credit_number"]],
        ["Credit date:",      format_date_si(data["credit_date"])],
        ["Original invoice:", data.get("original_invoice_number") or "–"],
        ["Reason:",           data.get("reason") or "–"],
    ]
    meta = Table(meta_rows, colWidths=[45 * mm, 60 * mm], hAlign="LEFT")
    meta.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(meta)
    story.append(Spacer(1, 6 * mm))

    # --- parties (sequential, labeled)
    story.append(Paragraph("Vendor (issuer of credit):", st["h2"]))
    vendor_block = f"<b>{data['vendor_name']}</b>"
    if data.get("vendor_vat_id"):
        vendor_block += f"<br/>VAT ID: {data['vendor_vat_id']}"
    if data.get("vendor_address"):
        vendor_block += f"<br/>{data['vendor_address']}"
    story.append(Paragraph(vendor_block, st["normal"]))
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("Customer (recipient of credit):", st["h2"]))
    customer_block = f"<b>{data['customer_name']}</b>"
    if data.get("customer_vat_id"):
        customer_block += f"<br/>VAT ID: {data['customer_vat_id']}"
    if data.get("customer_address"):
        customer_block += f"<br/>{data['customer_address']}"
    story.append(Paragraph(customer_block, st["normal"]))
    story.append(Spacer(1, 8 * mm))

    # --- items
    rows = [["Description", "Quantity", "Unit price", "Total"]]
    for line in data["lines"]:
        rows.append([
            line["description"],
            line["quantity"],
            format_eur(line["unit_price"]),
            format_eur(line["total"]),
        ])
    items = Table(rows, colWidths=[85 * mm, 20 * mm, 30 * mm, 35 * mm])
    items.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8e44ad")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("FONTNAME", (0, 1), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bdc3c7")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f5eef8")]),
    ]))
    story.append(items)
    story.append(Spacer(1, 5 * mm))

    # --- totals
    totals = Table(
        [
            ["Net credit:",                    format_eur(data["amount_net"])],
            [f"VAT ({data['vat_rate']}%):",    format_eur(data["amount_vat"])],
            ["Total credit:",                  format_eur(data["amount_gross"])],
        ],
        colWidths=[45 * mm, 35 * mm], hAlign="RIGHT",
    )
    totals.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 1), regular),
        ("FONTNAME", (0, 2), (-1, 2), bold),
        ("FONTSIZE", (0, 0), (-1, 1), 9.5),
        ("FONTSIZE", (0, 2), (-1, 2), 11),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("LINEABOVE", (0, 2), (-1, 2), 0.8, colors.HexColor("#8e44ad")),
        ("TOPPADDING", (0, 2), (-1, 2), 4),
    ]))
    story.append(totals)
    story.append(Spacer(1, 12 * mm))

    # --- signature
    story.append(Paragraph("<b>Signatures</b>", st["h2"]))
    story.append(Paragraph("Vendor: _______________________", st["normal"]))
    story.append(Paragraph("Date: ______________", st["normal"]))

    doc.build(story)