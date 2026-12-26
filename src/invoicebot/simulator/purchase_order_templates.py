"""ReportLab template for purchase order PDFs."""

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


def render_purchase_order(data: dict, output: Path) -> None:
    """Render a PO dict to a PDF at ``output``."""
    regular, bold = register_fonts()
    _render_po(data, output, regular, bold)


def _render_po(data: dict, output: Path, regular: str, bold: str) -> None:
    st = _make_styles(regular, bold)
    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Purchase Order {data.get('po_number', '')}",
        author=data.get("buyer_name", ""),
    )
    story = []

    # --- header (orange banner to distinguish from other doc types)
    bar = Table(
        [[Paragraph(
            f"<font color='white' size='16'><b>PURCHASE ORDER</b></font>"
            f"<font color='white' size='11'>   {data['po_number']}</font>",
            st["normal"],
        )]],
        colWidths=[174 * mm], rowHeights=[14 * mm],
    )
    bar.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#d35400")),  # orange
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(bar)
    story.append(Spacer(1, 6 * mm))

    # --- meta
    meta_rows = [
        ["PO number:",     data["po_number"]],
        ["PO date:",       format_date_si(data["po_date"])],
        ["Delivery date:", format_date_si(data["delivery_date"]) if data.get("delivery_date") else "–"],
    ]
    meta = Table(meta_rows, colWidths=[45 * mm, 60 * mm], hAlign="LEFT")
    meta.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(meta)
    story.append(Spacer(1, 6 * mm))

    # --- Buyer (issuer) – sequential with labels
    story.append(Paragraph("Buyer (issuer of PO):", st["h2"]))
    buyer_block = f"<b>{data['buyer_name']}</b>"
    if data.get("buyer_vat_id"):
        buyer_block += f"<br/>VAT ID: {data['buyer_vat_id']}"
    if data.get("buyer_address"):
        buyer_block += f"<br/>{data['buyer_address']}"
    story.append(Paragraph(buyer_block, st["normal"]))
    story.append(Spacer(1, 4 * mm))

    # --- Supplier (recipient) – sequential with labels
    story.append(Paragraph("Supplier (receives PO):", st["h2"]))
    supplier_block = f"<b>{data['supplier_name']}</b>"
    if data.get("supplier_vat_id"):
        supplier_block += f"<br/>VAT ID: {data['supplier_vat_id']}"
    if data.get("supplier_address"):
        supplier_block += f"<br/>{data['supplier_address']}"
    story.append(Paragraph(supplier_block, st["normal"]))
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
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d35400")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("FONTNAME", (0, 1), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bdc3c7")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#fef5e7")]),
    ]))
    story.append(items)
    story.append(Spacer(1, 5 * mm))

    # --- totals
    totals = Table(
        [
            ["Net:",                          format_eur(data["amount_net"])],
            [f"VAT ({data['vat_rate']}%):",    format_eur(data["amount_vat"])],
            ["Total:",                         format_eur(data["amount_gross"])],
        ],
        colWidths=[45 * mm, 35 * mm], hAlign="RIGHT",
    )
    totals.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 1), regular),
        ("FONTNAME", (0, 2), (-1, 2), bold),
        ("FONTSIZE", (0, 0), (-1, 1), 9.5),
        ("FONTSIZE", (0, 2), (-1, 2), 11),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("LINEABOVE", (0, 2), (-1, 2), 0.8, colors.HexColor("#d35400")),
        ("TOPPADDING", (0, 2), (-1, 2), 4),
    ]))
    story.append(totals)
    story.append(Spacer(1, 12 * mm))

    # --- terms & reference
    if data.get("terms"):
        story.append(Paragraph("<b>Terms</b>", st["h2"]))
        story.append(Paragraph(data["terms"], st["normal"]))
        story.append(Spacer(1, 4 * mm))
    if data.get("reference"):
        story.append(Paragraph(f"Reference: {data['reference']}", st["small"]))

    doc.build(story)