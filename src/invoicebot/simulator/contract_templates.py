"""ReportLab template for contract PDFs."""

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


def render_contract(data: dict, output: Path) -> None:
    """Render a contract dict to a PDF at ``output``."""
    regular, bold = register_fonts()
    _render_contract(data, output, regular, bold)


def _render_contract(data: dict, output: Path, regular: str, bold: str) -> None:
    st = _make_styles(regular, bold)
    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=20 * mm, bottomMargin=20 * mm,
        title=f"Contract {data.get('contract_number', '')}",
        author=data.get("party_a_name", ""),
    )
    story = []

    # --- header
    story.append(Paragraph("CONTRACT", st["title"]))
    story.append(Spacer(1, 6 * mm))

    # --- contract meta
    meta_rows = [
        ["Contract number:", data.get("contract_number") or "–"],
        ["Contract date:",   format_date_si(data["contract_date"]) if data.get("contract_date") else "–"],
        ["Effective date:",  format_date_si(data["effective_date"]) if data.get("effective_date") else "–"],
        ["End date:",        format_date_si(data["end_date"]) if data.get("end_date") else "–"],
        ["Contract type:",   data.get("contract_type") or "–"],
    ]
    meta = Table(meta_rows, colWidths=[45 * mm, 60 * mm], hAlign="LEFT")
    meta.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(meta)
    story.append(Spacer(1, 8 * mm))

    # --- parties
    parties = Table(
        [
            [
                Paragraph("PARTY A (Supplier)", st["small"]),
                Paragraph("PARTY B (Customer)", st["small"]),
            ],
            [
                Paragraph(
                    f"<b>{data.get('party_a_name', '–')}</b><br/>"
                    f"VAT ID: {data.get('party_a_vat_id') or '–'}<br/>"
                    f"{data.get('party_a_address') or '–'}",
                    st["normal"],
                ),
                Paragraph(
                    f"<b>{data.get('party_b_name', '–')}</b><br/>"
                    f"VAT ID: {data.get('party_b_vat_id') or '–'}<br/>"
                    f"{data.get('party_b_address') or '–'}",
                    st["normal"],
                ),
            ],
        ],
        colWidths=[85 * mm, 85 * mm],
    )
    parties.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2c3e50")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#bdc3c7")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bdc3c7")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(parties)
    story.append(Spacer(1, 8 * mm))

    # --- value & terms
    story.append(Paragraph("<b>Contract Value</b>", st["h2"]))
    value_rows = [
        ["Contract value:", format_eur(data["contract_value"]) if data.get("contract_value") else "–"],
        ["Currency:",       data.get("currency") or "EUR"],
        ["Payment terms:",  f"{data['payment_terms']} days" if data.get("payment_terms") is not None else "–"],
    ]
    value_table = Table(value_rows, colWidths=[45 * mm, 60 * mm], hAlign="LEFT")
    value_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(value_table)
    story.append(Spacer(1, 6 * mm))

    # --- obligations
    story.append(Paragraph("<b>Key Obligations</b>", st["h2"]))
    obligations = data.get("key_obligations") or []
    if obligations:
        for ob in obligations:
            story.append(Paragraph(f"• {ob}", st["normal"]))
    else:
        story.append(Paragraph("–", st["normal"]))
    story.append(Spacer(1, 6 * mm))

    # --- termination
    story.append(Paragraph("<b>Termination Terms</b>", st["h2"]))
    story.append(Paragraph(data.get("termination_terms") or "–", st["normal"]))
    story.append(Spacer(1, 12 * mm))

    # --- signatures
    story.append(Paragraph("<b>Signatures</b>", st["h2"]))
    sig_table = Table(
        [
            [
                Paragraph("Party A: _______________________", st["normal"]),
                Paragraph("Party B: _______________________", st["normal"]),
            ],
            [
                Paragraph("Date: ______________", st["normal"]),
                Paragraph("Date: ______________", st["normal"]),
            ],
        ],
        colWidths=[85 * mm, 85 * mm],
    )
    sig_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(sig_table)

    doc.build(story)