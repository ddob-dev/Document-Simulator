"""ReportLab template for pro-forma invoice PDFs."""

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


def render_proforma_invoice(data: dict, output: Path) -> None:
    """Render a pro-forma invoice dict to a PDF at ``output``."""
    regular, bold = register_fonts()
    _render_pf(data, output, regular, bold)


def _render_pf(data: dict, output: Path, regular: str, bold: str) -> None:
    st = _make_styles(regular, bold)
    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Pro-forma Invoice {data.get('proforma_number', '')}",
        author=data.get("vendor_name", ""),
    )
    story = []

    # --- header (amber banner – distinct from regular INVOICE blue)
    bar = Table(
        [[Paragraph(
            f"<font color='white' size='15'><b>PRO-FORMA INVOICE</b></font>"
            f"<font color='white' size='11'>   {data['proforma_number']}</font>",
            st["normal"],
        )]],
        colWidths=[174 * mm], rowHeights=[14 * mm],
    )
    bar.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f39c12")),  # amber
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(bar)
    story.append(Spacer(1, 6 * mm))

    # --- meta
    meta_rows = [
        ["Pro-forma number:", data["proforma_number"]],
        ["Pro-forma date:",   format_date_si(data["proforma_date"])],
        ["Valid until:",      format_date_si(data["valid_until"]) if data.get("valid_until") else "–"],
    ]
    meta = Table(meta_rows, colWidths=[45 * mm, 60 * mm], hAlign="LEFT")
    meta.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(meta)
    story.append(Spacer(1, 6 * mm))

    # --- Vendor (issuer) – sequential with labels
    story.append(Paragraph("Vendor (issuer):", st["h2"]))
    vendor_block = f"<b>{data['vendor_name']}</b>"
    if data.get("vendor_vat_id"):
        vendor_block += f"<br/>VAT ID: {data['vendor_vat_id']}"
    if data.get("vendor_address"):
        vendor_block += f"<br/>{data['vendor_address']}"
    if data.get("vendor_iban"):
        vendor_block += f"<br/>IBAN: {data['vendor_iban']}"
    story.append(Paragraph(vendor_block, st["normal"]))
    story.append(Spacer(1, 4 * mm))

    # --- Customer (recipient) – sequential with labels
    story.append(Paragraph("Customer (recipient):", st["h2"]))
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
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f39c12")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("FONTNAME", (0, 1), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bdc3c7")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#fef9e7")]),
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
        ("LINEABOVE", (0, 2), (-1, 2), 0.8, colors.HexColor("#f39c12")),
        ("TOPPADDING", (0, 2), (-1, 2), 4),
    ]))
    story.append(totals)
    story.append(Spacer(1, 12 * mm))

    # --- payment purpose & reference
    if data.get("payment_purpose"):
        story.append(Paragraph("<b>Payment Purpose</b>", st["h2"]))
        story.append(Paragraph(data["payment_purpose"], st["normal"]))
        story.append(Spacer(1, 4 * mm))
    if data.get("reference"):
        story.append(Paragraph(f"Reference: {data['reference']}", st["small"]))
    if data.get("notes"):
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph(f"Notes: {data['notes']}", st["small"]))

    doc.build(story)