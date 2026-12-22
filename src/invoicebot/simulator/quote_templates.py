"""ReportLab template for quote PDFs."""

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


def render_quote(data: dict, output: Path) -> None:
    """Render a quote dict to a PDF at ``output``."""
    regular, bold = register_fonts()
    _render_quote(data, output, regular, bold)


def _render_quote(data: dict, output: Path, regular: str, bold: str) -> None:
    st = _make_styles(regular, bold)
    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Quote {data.get('quote_number', '')}",
        author=data.get("vendor_name", ""),
    )
    story = []

    # --- header
    vendor_block = (
        f"<b>{data['vendor_name']}</b><br/>"
        f"{data['vendor_address']}<br/>"
        f"VAT ID: {data['vendor_vat_id']}<br/>"
    )
    header = Table(
        [[Paragraph(vendor_block, st["normal"]),
          Paragraph("QUOTATION", st["title"])]],
        colWidths=[110 * mm, 60 * mm],
    )
    header.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(header)
    story.append(Spacer(1, 8 * mm))

    # --- meta
    meta_rows = [
        ["Quote number:", data["quote_number"]],
        ["Quote date:",   format_date_si(data["quote_date"])],
        ["Valid until:",  format_date_si(data["valid_until"]) if data.get("valid_until") else "–"],
    ]
    meta = Table(meta_rows, colWidths=[45 * mm, 60 * mm], hAlign="LEFT")
    meta.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(meta)
    story.append(Spacer(1, 5 * mm))

    # --- customer
    story.append(Paragraph("<b>Customer</b>", st["normal"]))
    customer_block = (
        f"{data['customer_name']}<br/>"
        f"VAT ID: {data.get('customer_vat_id') or '–'}<br/>"
    )
    if data.get("customer_address"):
        customer_block += f"{data['customer_address']}<br/>"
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
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2c3e50")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("FONTNAME", (0, 1), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bdc3c7")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#ecf0f1")]),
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
        ("LINEABOVE", (0, 2), (-1, 2), 0.8, colors.HexColor("#2c3e50")),
        ("TOPPADDING", (0, 2), (-1, 2), 4),
    ]))
    story.append(totals)
    story.append(Spacer(1, 12 * mm))

    # --- terms
    if data.get("terms"):
        story.append(Paragraph("<b>Terms</b>", st["normal"]))
        story.append(Paragraph(data["terms"], st["normal"]))

    doc.build(story)