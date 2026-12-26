"""ReportLab template for delivery note PDFs (no prices)."""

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
from .templates import _make_styles, format_date_si


def render_delivery_note(data: dict, output: Path) -> None:
    """Render a delivery note dict to a PDF at ``output``."""
    regular, bold = register_fonts()
    _render_dn(data, output, regular, bold)


def _render_dn(data: dict, output: Path, regular: str, bold: str) -> None:
    st = _make_styles(regular, bold)
    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Delivery Note {data.get('dn_number', '')}",
        author=data.get("vendor_name", ""),
    )
    story = []

    # --- header (teal banner)
    bar = Table(
        [[Paragraph(
            f"<font color='white' size='16'><b>DELIVERY NOTE</b></font>"
            f"<font color='white' size='11'>   {data['dn_number']}</font>",
            st["normal"],
        )]],
        colWidths=[174 * mm], rowHeights=[14 * mm],
    )
    bar.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#16a085")),  # teal
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(bar)
    story.append(Spacer(1, 6 * mm))

    # --- meta
    meta_rows = [
        ["DN number:",     data["dn_number"]],
        ["DN date:",       format_date_si(data["dn_date"])],
        ["Delivery date:", format_date_si(data["delivery_date"]) if data.get("delivery_date") else "–"],
    ]
    if data.get("reference"):
        meta_rows.append(["Reference:", data["reference"]])
    meta = Table(meta_rows, colWidths=[45 * mm, 60 * mm], hAlign="LEFT")
    meta.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(meta)
    story.append(Spacer(1, 6 * mm))

    # --- Vendor (sender) – sequential with labels
    story.append(Paragraph("Vendor (ships the goods):", st["h2"]))
    vendor_block = f"<b>{data['vendor_name']}</b>"
    if data.get("vendor_vat_id"):
        vendor_block += f"<br/>VAT ID: {data['vendor_vat_id']}"
    if data.get("vendor_address"):
        vendor_block += f"<br/>{data['vendor_address']}"
    story.append(Paragraph(vendor_block, st["normal"]))
    story.append(Spacer(1, 4 * mm))

    # --- Customer (recipient) – sequential with labels
    story.append(Paragraph("Customer (receives the goods):", st["h2"]))
    customer_block = f"<b>{data['customer_name']}</b>"
    if data.get("customer_vat_id"):
        customer_block += f"<br/>VAT ID: {data['customer_vat_id']}"
    if data.get("customer_address"):
        customer_block += f"<br/>{data['customer_address']}"
    story.append(Paragraph(customer_block, st["normal"]))
    story.append(Spacer(1, 8 * mm))

    # --- items table – NO PRICES! Only Description, Quantity, Unit
    rows = [["Description", "Quantity", "Unit"]]
    for line in data["lines"]:
        rows.append([
            line["description"],
            line["quantity"] if line.get("quantity") is not None else "–",
            line.get("unit") or "–",
        ])
    items = Table(rows, colWidths=[100 * mm, 35 * mm, 35 * mm])
    items.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#16a085")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("FONTNAME", (0, 1), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bdc3c7")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#e8f8f5")]),
    ]))
    story.append(items)
    story.append(Spacer(1, 8 * mm))

    # --- notes
    if data.get("notes"):
        story.append(Paragraph("<b>Shipping Notes</b>", st["h2"]))
        story.append(Paragraph(data["notes"], st["normal"]))
        story.append(Spacer(1, 6 * mm))

    # --- signatures
    story.append(Paragraph("<b>Signatures</b>", st["h2"]))
    sig_table = Table(
        [[
            Paragraph("Vendor: _______________________", st["normal"]),
            Paragraph("Customer: _______________________", st["normal"]),
        ], [
            Paragraph("Date: ______________", st["normal"]),
            Paragraph("Date: ______________", st["normal"]),
        ]],
        colWidths=[85 * mm, 85 * mm],
    )
    sig_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(sig_table)

    doc.build(story)