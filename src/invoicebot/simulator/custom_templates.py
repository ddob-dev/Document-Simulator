"""Generic ReportLab template for custom document types (v1.5)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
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

from invoicebot.models.registry import ITEM_FIELD_TYPES, DocumentTypeSpec

from .fonts import register_fonts
from .templates import _make_styles, format_date_si, format_eur

# Default banner color (dark blue-gray, neutral)
DEFAULT_BANNER_COLOR = colors.HexColor("#34495e")

# Known "decimal-like" item field names (for formatting in list tables)
_DECIMAL_LIKE_ITEMS: frozenset[str] = frozenset({
    "amount", "unit_price", "total", "hours", "quantity",
})


# ---------------------------------------------------------------- public API


def render_custom(
    data: dict,
    output: Path,
    spec: DocumentTypeSpec,
) -> None:
    """Render a custom type PDF from data dict + spec.

    Args:
        data: Document data dict (from custom_generator.build_custom_data).
        output: Destination PDF path.
        spec: DocumentTypeSpec (from registry) – provides display_name,
            number_field, fields, item_fields.
    """
    regular, bold = register_fonts()
    _render_custom(data, output, spec, regular, bold)


# ---------------------------------------------------------------- internals


def _render_custom(
    data: dict,
    output: Path,
    spec: DocumentTypeSpec,
    regular: str,
    bold: str,
) -> None:
    st = _make_styles(regular, bold)
    number = data.get(spec.number_field, "") or ""

    doc = SimpleDocTemplate(
        str(output), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"{spec.display_name} {number}".strip(),
    )
    story = []

    # --- banner (display_name + number)
    bar = Table(
        [[Paragraph(
            f"<font color='white' size='16'>"
            f"<b>{spec.display_name.upper()}</b></font>"
            f"<font color='white' size='11'>   {number}</font>",
            st["normal"],
        )]],
        colWidths=[174 * mm], rowHeights=[14 * mm],
    )
    bar.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), DEFAULT_BANNER_COLOR),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(bar)
    story.append(Spacer(1, 6 * mm))

    # --- fields in declared order
    for field in spec.fields:
        if field.type == "list":
            story.extend(_render_list_field(field, data, st, bold, regular))
        else:
            label = field.name.replace("_", " ").title()
            val = data.get(field.name)
            val_str = _format_value(val, field.type)
            story.append(Paragraph(f"<b>{label}:</b> {val_str}", st["normal"]))
            story.append(Spacer(1, 2 * mm))

    doc.build(story)


def _render_list_field(field, data: dict, st, bold: str, regular: str) -> list:
    """Render a list-typed field as a table."""
    story: list = []
    lines = data.get(field.name) or []

    header = field.name.replace("_", " ").title()
    story.append(Paragraph(f"<b>{header}</b>", st["h2"]))

    if not lines:
        story.append(Paragraph("–", st["normal"]))
        story.append(Spacer(1, 6 * mm))
        return story

    headers = [f.replace("_", " ").title() for f in field.item_fields]
    rows = [headers]
    for line in lines:
        row = []
        for fname in field.item_fields:
            val = line.get(fname) if isinstance(line, dict) else getattr(line, fname, None)
            row.append(_format_line_value(val, fname))
        rows.append(row)

    n_cols = len(headers)
    col_width = 174 * mm / n_cols
    t = Table(rows, colWidths=[col_width] * n_cols)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#bdc3c7")),
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("FONTNAME", (0, 1), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#ecf0f1")]),
    ]))
    story.append(t)
    story.append(Spacer(1, 6 * mm))
    return story


# ---------------------------------------------------------------- formatting


def _format_value(val, ftype: str) -> str:
    """Format a top-level field value for display."""
    if val is None or val == "":
        return "–"
    if ftype == "date":
        try:
            return format_date_si(val)
        except Exception:
            return str(val)
    if ftype == "decimal":
        try:
            return format_eur(val)
        except Exception:
            return str(val)
    return str(val)


def _format_line_value(val, field_name: str) -> str:
    """Format a line-item value (type inferred from field name)."""
    if val is None or val == "":
        return "–"
    lower = field_name.lower()
    if lower == "date":
        try:
            return format_date_si(val)
        except Exception:
            return str(val)
    if lower in _DECIMAL_LIKE_ITEMS:
        try:
            return format_eur(val)
        except Exception:
            return str(val)
    return str(val)