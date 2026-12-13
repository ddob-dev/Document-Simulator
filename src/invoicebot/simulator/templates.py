"""Three ReportLab invoice templates (A, B, C)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .fonts import register_fonts


# ---------------------------------------------------------------- helpers


def format_eur(value_str: str | Decimal) -> str:
    """Format as 1.234,56 € (European style)."""
    value = Decimal(str(value_str))
    s = f"{value:,.2f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} €"


def format_date_si(iso: str | date) -> str:
    """Format as 15. 3. 2025 (European style)."""
    d = date.fromisoformat(iso) if isinstance(iso, str) else iso
    return f"{d.day}. {d.month}. {d.year}"


def _make_styles(regular: str, bold: str) -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle("t", fontName=bold, fontSize=22, alignment=2),
        "h2":    ParagraphStyle("h2", fontName=bold, fontSize=11, spaceAfter=4),
        "normal": ParagraphStyle("n", fontName=regular, fontSize=9.5, leading=13),
        "small": ParagraphStyle("s", fontName=regular, fontSize=8.5, leading=11),
        "mono":  ParagraphStyle("m", fontName=regular, fontSize=9, alignment=2),
    }


# ---------------------------------------------------------------- template A


def _render_a(data: dict, output: Path, regular: str, bold: str) -> None:
    st = _make_styles(regular, bold)
    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Invoice {data['invoice_number']}", author=data["vendor_name"],
    )
    story = []

    # --- header: vendor (left) + INVOICE (right)
    vendor_block = (
        f"<b>{data['vendor_name']}</b><br/>"
        f"{data['vendor_address']}<br/>"
        f"VAT ID: {data['vendor_vat_id']}<br/>"
        f"IBAN: {data['vendor_iban']}"
    )
    header = Table(
        [[Paragraph(vendor_block, st["normal"]),
          Paragraph("INVOICE", st["title"])]],
        colWidths=[110 * mm, 60 * mm],
    )
    header.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(header)
    story.append(Spacer(1, 8 * mm))

    # --- invoice meta
    meta = Table(
        [
            ["Invoice number:", data["invoice_number"]],
            ["Issue date:",     format_date_si(data["invoice_date"])],
            ["Due date:",       format_date_si(data["due_date"])],
        ],
        colWidths=[40 * mm, 60 * mm],
        hAlign="LEFT",
    )
    meta.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(meta)
    story.append(Spacer(1, 5 * mm))

    # --- customer
    story.append(Paragraph("<b>Customer</b>", st["normal"]))
    story.append(Paragraph(
        f"{data['customer_name']}<br/>VAT ID: {data['customer_vat_id']}",
        st["normal"],
    ))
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
            ["Net:",                        format_eur(data["amount_net"])],
            [f"VAT ({data['vat_rate']}%):", format_eur(data["amount_vat"])],
            ["Total due:",                  format_eur(data["amount_gross"])],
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

    # --- footer
    story.append(Paragraph(f"Reference: {data['reference']}", st["small"]))
    story.append(Paragraph(f"Purpose: {data['payment_purpose']}", st["small"]))

    doc.build(story)


# ---------------------------------------------------------------- template B


def _render_b(data: dict, output: Path, regular: str, bold: str) -> None:
    st = _make_styles(regular, bold)
    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
    )
    story = []

    # --- colored header bar
    bar = Table(
        [[Paragraph(
            f"<font color='white' size='16'><b>INVOICE</b></font>"
            f"<font color='white' size='11'>   {data['invoice_number']}</font>",
            st["normal"],
        )]],
        colWidths=[174 * mm], rowHeights=[14 * mm],
    )
    bar.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#c0392b")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(bar)
    story.append(Spacer(1, 6 * mm))

    # --- two-column supplier / customer
    vendor_block = (
        f"<b>{data['vendor_name']}</b><br/>"
        f"{data['vendor_address']}<br/>"
        f"VAT ID: {data['vendor_vat_id']}<br/>"
        f"IBAN: {data['vendor_iban']}"
    )
    customer_block = (
        f"<b>{data['customer_name']}</b><br/>"
        f"VAT ID: {data['customer_vat_id']}"
    )
    parties = Table(
        [[
            Paragraph("SUPPLIER", st["small"]),
            Paragraph("CUSTOMER", st["small"]),
        ], [
            Paragraph(vendor_block, st["normal"]),
            Paragraph(customer_block, st["normal"]),
        ]],
        colWidths=[87 * mm, 87 * mm],
    )
    parties.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ecf0f1")),
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#bdc3c7")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bdc3c7")),
    ]))
    story.append(parties)
    story.append(Spacer(1, 6 * mm))

    # --- meta strip
    meta = Table(
        [[
            Paragraph(f"<b>Date:</b> {format_date_si(data['invoice_date'])}", st["normal"]),
            Paragraph(f"<b>Due:</b> {format_date_si(data['due_date'])}", st["normal"]),
            Paragraph(f"<b>Reference:</b> {data['reference']}", st["normal"]),
        ]],
        colWidths=[58 * mm, 58 * mm, 58 * mm],
    )
    meta.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.4, colors.HexColor("#bdc3c7")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(meta)
    story.append(Spacer(1, 6 * mm))

    # --- items
    rows = [["Description", "Qty", "Price", "Total"]]
    for line in data["lines"]:
        rows.append([
            line["description"],
            line["quantity"],
            format_eur(line["unit_price"]),
            format_eur(line["total"]),
        ])
    items = Table(rows, colWidths=[95 * mm, 15 * mm, 30 * mm, 34 * mm])
    items.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#c0392b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("FONTNAME", (0, 1), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e0e0e0")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#fdf2f0")]),
    ]))
    story.append(items)
    story.append(Spacer(1, 6 * mm))

    # --- totals box
    totals = Table(
        [
            ["Net",       format_eur(data["amount_net"])],
            [f"VAT {data['vat_rate']}%", format_eur(data["amount_vat"])],
            ["TOTAL",     format_eur(data["amount_gross"])],
        ],
        colWidths=[35 * mm, 40 * mm], hAlign="RIGHT",
    )
    totals.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 1), regular),
        ("FONTNAME", (0, 2), (-1, 2), bold),
        ("FONTSIZE", (0, 0), (-1, 1), 9.5),
        ("FONTSIZE", (0, 2), (-1, 2), 11),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#c0392b")),
        ("TEXTCOLOR", (0, 2), (-1, 2), colors.white),
        ("TOPPADDING", (0, 2), (-1, 2), 5),
        ("BOTTOMPADDING", (0, 2), (-1, 2), 5),
    ]))
    story.append(totals)
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph(f"Purpose: {data['payment_purpose']}", st["small"]))

    doc.build(story)


# ---------------------------------------------------------------- template C


def _render_c(data: dict, output: Path, regular: str, bold: str) -> None:
    """Minimalist B&W template."""
    st = _make_styles(regular, bold)
    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=22 * mm, rightMargin=22 * mm,
        topMargin=22 * mm, bottomMargin=22 * mm,
    )
    story = []

    story.append(Paragraph("INVOICE", st["title"]))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(
        f"Number: <b>{data['invoice_number']}</b> &nbsp;&nbsp; "
        f"Date: {format_date_si(data['invoice_date'])} &nbsp;&nbsp; "
        f"Due: {format_date_si(data['due_date'])}",
        st["normal"],
    ))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(
        f"<b>{data['vendor_name']}</b> &mdash; {data['vendor_address']} "
        f"&mdash; {data['vendor_vat_id']} &mdash; {data['vendor_iban']}",
        st["normal"],
    ))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(
        f"Customer: {data['customer_name']} ({data['customer_vat_id']})",
        st["normal"],
    ))
    story.append(Spacer(1, 8 * mm))

    rows = [["Description", "Qty", "Price", "Total"]]
    for line in data["lines"]:
        rows.append([
            line["description"],
            line["quantity"],
            format_eur(line["unit_price"]),
            format_eur(line["total"]),
        ])
    items = Table(rows, colWidths=[90 * mm, 15 * mm, 30 * mm, 31 * mm])
    items.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("FONTNAME", (0, 1), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.grey),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(items)
    story.append(Spacer(1, 4 * mm))

    totals = Table(
        [
            ["",              "Net:",                      format_eur(data["amount_net"])],
            ["",              f"VAT {data['vat_rate']}%:", format_eur(data["amount_vat"])],
            ["",              "Total:",                    format_eur(data["amount_gross"])],
        ],
        colWidths=[90 * mm, 35 * mm, 40 * mm],
    )
    totals.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 1), regular),
        ("FONTNAME", (0, 2), (-1, 2), bold),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("LINEABOVE", (1, 2), (-1, 2), 0.5, colors.black),
    ]))
    story.append(totals)
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph(f"Reference: {data['reference']}", st["small"]))
    story.append(Paragraph(f"Purpose: {data['payment_purpose']}", st["small"]))

    doc.build(story)


# ---------------------------------------------------------------- dispatch

_TEMPLATE_FUNCS = {"A": _render_a, "B": _render_b, "C": _render_c}


def render_invoice(template_key: str, data: dict, output: Path) -> None:
    """Render an invoice dict to a PDF at ``output`` using the given template."""
    if template_key not in _TEMPLATE_FUNCS:
        raise ValueError(f"Unknown template: {template_key!r}. Use A, B or C.")
    regular, bold = register_fonts()
    _TEMPLATE_FUNCS[template_key](data, output, regular, bold)