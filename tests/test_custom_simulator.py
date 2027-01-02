"""Tests for custom type simulator (v1.5 step 4)."""

from __future__ import annotations

import json
import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from invoicebot.models.dynamic import build_model_from_yaml
from invoicebot.models.registry import (
    DocumentTypeSpec,
    FieldSpec,
    get_registry,
    reset_registry,
)
from invoicebot.simulator.generator import generate


# ---------------------------------------------------------------- helpers


def _has_poppler() -> bool:
    return (
        shutil.which("pdftoppm") is not None
        or shutil.which("pdftoppm.exe") is not None
    )


def _register_custom(
    name: str,
    *,
    fields: list[dict],
    rules: list[dict] | None = None,
    hints: dict | None = None,
    number_prefix: str | None = None,
    critical_fields: list[str] | None = None,
) -> DocumentTypeSpec:
    """Register a custom type in the singleton registry, return its spec."""
    registry = get_registry()

    yaml_spec = {"name": name, "fields": fields}
    Model = build_model_from_yaml(yaml_spec)

    prefix = number_prefix or (name[:3].upper() + "-")
    number_field = fields[0]["name"]

    spec = DocumentTypeSpec(
        name=name,
        display_name=name.replace("_", " ").title(),
        description="",
        number_field=number_field,
        number_prefix=prefix,
        number_format=None,
        fields=[
            FieldSpec(
                name=f["name"],
                type=f["type"],
                required=bool(f.get("required", False)),
                default=f.get("default"),
                item_fields=list(f.get("item_fields") or []),
            )
            for f in fields
        ],
        critical_fields=tuple(critical_fields or [number_field]),
        rules=list(rules or []),
        detection_signals=(rf"\b{name.replace('_', ' ')}\b",),
        prompt_path=Path(f"config/prompts/custom/{name}_v1.0.txt"),
        fallback_prompt_path=None,
        simulator_hints=hints or {},
        is_builtin=False,
        model_class=Model,
    )
    registry.unregister(name)
    registry.register(spec)
    return spec


def _minimal_fields(name: str) -> list[dict]:
    """Minimal custom type fields – number + title + amount."""
    return [
        {"name": f"{name}_number", "type": "str", "required": True},
        {"name": f"{name}_date", "type": "date", "required": True},
        {"name": "title", "type": "str", "required": True},
        {"name": "amount", "type": "decimal", "required": False},
    ]


@pytest.fixture(autouse=True)
def _clean_registry():
    reset_registry()
    yield
    reset_registry()


# ---------------------------------------------------------------- basic generation


def test_generate_custom_creates_files(tmp_path: Path):
    _register_custom(
        "my_custom",
        fields=_minimal_fields("my_custom"),
        number_prefix="MYC-",
    )

    m = generate(count=3, out_dir=tmp_path, seed=42, doc_type="my_custom")

    assert m["count"] == 3
    assert (tmp_path / "manifest.json").exists()
    pdfs = list((tmp_path / "pdf").glob("MYC-*.pdf"))
    gts = list((tmp_path / "ground_truth").glob("MYC-*.json"))
    assert len(pdfs) == 3
    assert len(gts) == 3
    assert all(e["doc_type"] == "my_custom" for e in m["entries"])


def test_generate_custom_number_format(tmp_path: Path):
    """Numbers follow {prefix}{year}-{seq:04d} pattern."""
    _register_custom(
        "my_custom",
        fields=_minimal_fields("my_custom"),
        number_prefix="TST-",
    )

    generate(count=2, out_dir=tmp_path, seed=42, doc_type="my_custom")
    # seed=42 is even → start_year=2024
    pdfs = sorted((tmp_path / "pdf").glob("*.pdf"))
    names = [p.stem for p in pdfs]
    assert names == ["TST-2024-0001", "TST-2024-0002"]


def test_generate_custom_odd_seed_uses_2025(tmp_path: Path):
    _register_custom(
        "my_custom",
        fields=_minimal_fields("my_custom"),
        number_prefix="TST-",
    )

    generate(count=2, out_dir=tmp_path, seed=7, doc_type="my_custom")
    names = sorted(p.stem for p in (tmp_path / "pdf").glob("*.pdf"))
    assert names == ["TST-2025-0001", "TST-2025-0002"]


# ---------------------------------------------------------------- ground truth consistency


def test_generate_custom_ground_truth_keys(tmp_path: Path):
    """JSON contains all declared fields."""
    fields = _minimal_fields("my_custom")
    _register_custom("my_custom", fields=fields, number_prefix="MYC-")

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="my_custom")
    gt = json.loads(next((tmp_path / "ground_truth").glob("*.json")).read_text())

    for f in fields:
        assert f["name"] in gt, f"missing field {f['name']} in GT"

    # Required values populated
    assert gt["my_custom_number"].startswith("MYC-")
    assert gt["my_custom_date"]  # non-empty ISO
    assert gt["title"]


def test_generate_custom_required_non_empty(tmp_path: Path):
    _register_custom(
        "my_custom",
        fields=_minimal_fields("my_custom"),
        number_prefix="MYC-",
    )

    generate(count=3, out_dir=tmp_path, seed=42, doc_type="my_custom")
    for gt_path in (tmp_path / "ground_truth").glob("*.json"):
        gt = json.loads(gt_path.read_text())
        assert gt["my_custom_number"]
        assert gt["my_custom_date"]
        assert gt["title"]


# ---------------------------------------------------------------- rules post-processing


def test_line_sum_rule_adjusts_total(tmp_path: Path):
    """Generator must set total_amount = sum of lines.amount."""
    fields = [
        {"name": "exp_number", "type": "str", "required": True},
        {"name": "exp_date", "type": "date", "required": True},
        {"name": "total_amount", "type": "decimal", "required": True},
        {"name": "lines", "type": "list",
         "item_fields": ["description", "amount"]},
    ]
    _register_custom(
        "expense_test",
        fields=fields,
        rules=[{
            "type": "line_sum",
            "lines_field": "lines",
            "lines_amount_field": "amount",
            "target_field": "total_amount",
        }],
        hints={"line_count": [2, 4]},
        number_prefix="EXP-",
    )

    generate(count=3, out_dir=tmp_path, seed=42, doc_type="expense_test")
    for gt_path in (tmp_path / "ground_truth").glob("*.json"):
        gt = json.loads(gt_path.read_text())
        lines = gt["lines"]
        assert len(lines) >= 2
        line_sum = sum(Decimal(str(l["amount"])) for l in lines)
        total = Decimal(str(gt["total_amount"]))
        assert abs(line_sum - total) <= Decimal("0.01"), (
            f"line sum {line_sum} != total {total}"
        )


def test_date_order_rule_enforces_order(tmp_path: Path):
    """Generator must ensure date_order rule is respected."""
    fields = [
        {"name": "doc_number", "type": "str", "required": True},
        {"name": "start_date", "type": "date", "required": True},
        {"name": "end_date", "type": "date", "required": True},
    ]
    _register_custom(
        "date_range_test",
        fields=fields,
        rules=[{
            "type": "date_order",
            "earlier": "start_date",
            "later": "end_date",
        }],
        number_prefix="DRT-",
    )

    generate(count=5, out_dir=tmp_path, seed=42, doc_type="date_range_test")
    for gt_path in (tmp_path / "ground_truth").glob("*.json"):
        gt = json.loads(gt_path.read_text())
        s = date.fromisoformat(gt["start_date"])
        e = date.fromisoformat(gt["end_date"])
        assert e >= s, f"end_date {e} < start_date {s}"


def test_date_gap_max_rule_enforces_gap(tmp_path: Path):
    fields = [
        {"name": "doc_number", "type": "str", "required": True},
        {"name": "start_date", "type": "date", "required": True},
        {"name": "end_date", "type": "date", "required": True},
    ]
    _register_custom(
        "gap_test",
        fields=fields,
        rules=[{
            "type": "date_gap_max",
            "earlier": "start_date",
            "later": "end_date",
            "max_days": 30,
        }],
        number_prefix="GAP-",
    )

    generate(count=5, out_dir=tmp_path, seed=42, doc_type="gap_test")
    for gt_path in (tmp_path / "ground_truth").glob("*.json"):
        gt = json.loads(gt_path.read_text())
        s = date.fromisoformat(gt["start_date"])
        e = date.fromisoformat(gt["end_date"])
        gap = (e - s).days
        assert 0 <= gap <= 30, f"gap {gap} out of range"


def test_amount_sum_rule_adjusts_gross(tmp_path: Path):
    fields = [
        {"name": "doc_number", "type": "str", "required": True},
        {"name": "net", "type": "decimal", "required": True},
        {"name": "vat", "type": "decimal", "required": True},
        {"name": "gross", "type": "decimal", "required": True},
    ]
    _register_custom(
        "amount_sum_test",
        fields=fields,
        rules=[{
            "type": "amount_sum",
            "field1": "net",
            "field2": "vat",
            "field3": "gross",
        }],
        number_prefix="AST-",
    )

    generate(count=3, out_dir=tmp_path, seed=42, doc_type="amount_sum_test")
    for gt_path in (tmp_path / "ground_truth").glob("*.json"):
        gt = json.loads(gt_path.read_text())
        net = Decimal(str(gt["net"]))
        vat = Decimal(str(gt["vat"]))
        gross = Decimal(str(gt["gross"]))
        assert abs((net + vat) - gross) <= Decimal("0.01")


def test_non_negative_rule_flips_negatives(tmp_path: Path):
    """All amounts should be non-negative after rule post-processing.

    (Currently generator only produces positive values, but rule should hold.)
    """
    fields = [
        {"name": "doc_number", "type": "str", "required": True},
        {"name": "amount", "type": "decimal", "required": True},
    ]
    _register_custom(
        "nn_test",
        fields=fields,
        rules=[{"type": "non_negative", "fields": ["amount"]}],
        number_prefix="NN-",
    )

    generate(count=3, out_dir=tmp_path, seed=42, doc_type="nn_test")
    for gt_path in (tmp_path / "ground_truth").glob("*.json"):
        gt = json.loads(gt_path.read_text())
        assert Decimal(str(gt["amount"])) >= 0


def test_value_in_rule_forces_allowed(tmp_path: Path):
    fields = [
        {"name": "doc_number", "type": "str", "required": True},
        {"name": "currency", "type": "str", "required": True},
    ]
    _register_custom(
        "value_in_test",
        fields=fields,
        rules=[{
            "type": "value_in",
            "field": "currency",
            "allowed": ["USD", "GBP"],
        }],
        number_prefix="VI-",
    )

    generate(count=3, out_dir=tmp_path, seed=42, doc_type="value_in_test")
    for gt_path in (tmp_path / "ground_truth").glob("*.json"):
        gt = json.loads(gt_path.read_text())
        # Generator produces "EUR" by default, but rule forces "USD" (first allowed)
        assert gt["currency"] in ("USD", "GBP")


# ---------------------------------------------------------------- determinism


def test_generate_custom_determinism(tmp_path: Path):
    """Same seed → byte-identical ground truth JSON."""
    _register_custom(
        "det_test",
        fields=_minimal_fields("det_test"),
        number_prefix="DET-",
    )

    generate(count=3, out_dir=tmp_path / "a", seed=123, doc_type="det_test")
    generate(count=3, out_dir=tmp_path / "b", seed=123, doc_type="det_test")

    for gt_a in (tmp_path / "a" / "ground_truth").glob("*.json"):
        gt_b = tmp_path / "b" / "ground_truth" / gt_a.name
        assert gt_a.read_text() == gt_b.read_text()


# ---------------------------------------------------------------- PDF extraction


def test_custom_pdf_extractable(tmp_path: Path):
    """Generated PDF must contain banner + number + field labels."""
    from invoicebot.extractors import extract_text_pdf

    _register_custom(
        "my_custom",
        fields=_minimal_fields("my_custom"),
        number_prefix="MYC-",
    )

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="my_custom")
    pdf = next((tmp_path / "pdf").glob("*.pdf"))
    result = extract_text_pdf(pdf)

    assert result.is_digital
    assert "MY CUSTOM" in result.text  # banner (display_name uppercase)
    assert "MYC-2024-0001" in result.text
    # Field labels present
    assert "My Custom Number:" in result.text
    assert "Title:" in result.text


def test_custom_pdf_list_table_rendered(tmp_path: Path):
    """List field appears as table in PDF text."""
    from invoicebot.extractors import extract_text_pdf

    fields = [
        {"name": "exp_number", "type": "str", "required": True},
        {"name": "exp_date", "type": "date", "required": True},
        {"name": "lines", "type": "list",
         "item_fields": ["description", "amount"]},
    ]
    _register_custom(
        "with_lines",
        fields=fields,
        hints={"line_count": [2, 3]},
        number_prefix="WL-",
    )

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="with_lines")
    pdf = next((tmp_path / "pdf").glob("*.pdf"))
    result = extract_text_pdf(pdf)

    assert "Lines" in result.text  # list header label
    assert "Description" in result.text
    assert "Amount" in result.text
    assert "Item " in result.text  # line descriptions


def test_custom_pdf_date_formatted_european(tmp_path: Path):
    """Date fields should be formatted as `15. 3. 2025` (SI style)."""
    from invoicebot.extractors import extract_text_pdf

    _register_custom(
        "date_test",
        fields=_minimal_fields("date_test"),
        number_prefix="DT-",
    )

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="date_test")
    pdf = next((tmp_path / "pdf").glob("*.pdf"))
    result = extract_text_pdf(pdf)

    # European date format: "DD. M. YYYY" (dot + space between day/month)
    # The generator uses month/day between 1-28, so any date has format "N. M. YYYY"
    import re
    assert re.search(r"\d+\.\s+\d+\.\s+\d{4}", result.text)


def test_custom_pdf_amount_formatted_eur(tmp_path: Path):
    """Decimal fields should be formatted with `€` suffix."""
    from invoicebot.extractors import extract_text_pdf

    _register_custom(
        "amount_test",
        fields=_minimal_fields("amount_test"),
        number_prefix="AT-",
    )

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="amount_test")
    pdf = next((tmp_path / "pdf").glob("*.pdf"))
    result = extract_text_pdf(pdf)

    assert "€" in result.text


# ---------------------------------------------------------------- scans


@pytest.mark.skipif(not _has_poppler(), reason="Poppler not installed")
def test_generate_custom_with_scans(tmp_path: Path):
    _register_custom(
        "scan_test",
        fields=_minimal_fields("scan_test"),
        number_prefix="SCN-",
    )

    m = generate(
        count=2, out_dir=tmp_path, seed=42,
        with_scans=True, doc_type="scan_test",
    )
    assert (tmp_path / "pdf_scanned").exists()
    scanned = list((tmp_path / "pdf_scanned").glob("*.pdf"))
    assert len(scanned) == 2
    assert all("scanned_pdf" in e for e in m["entries"])


# ---------------------------------------------------------------- edge cases


def test_line_count_zero_produces_no_lines(tmp_path: Path):
    fields = [
        {"name": "doc_number", "type": "str", "required": True},
        {"name": "lines", "type": "list", "item_fields": ["description"]},
    ]
    _register_custom(
        "no_lines_test",
        fields=fields,
        hints={"line_count": [0, 0]},
        number_prefix="NL-",
    )

    generate(count=2, out_dir=tmp_path, seed=42, doc_type="no_lines_test")
    for gt_path in (tmp_path / "ground_truth").glob("*.json"):
        gt = json.loads(gt_path.read_text())
        assert gt["lines"] == []


def test_invalid_doc_type_raises(tmp_path: Path):
    with pytest.raises(ValueError, match="Unknown doc_type"):
        generate(count=1, out_dir=tmp_path, seed=42, doc_type="not_a_real_type")


def test_builtin_still_works_with_custom_registered(tmp_path: Path):
    """Registering custom types doesn't break built-in generation."""
    _register_custom(
        "my_custom",
        fields=_minimal_fields("my_custom"),
        number_prefix="MYC-",
    )

    m = generate(count=2, out_dir=tmp_path, seed=42, doc_type="invoice")
    assert m["count"] == 2
    assert len(list((tmp_path / "pdf").glob("RAC-*.pdf"))) == 2


# ---------------------------------------------------------------- multiple custom types


def test_multiple_custom_types_generate(tmp_path: Path):
    _register_custom("type_a", fields=_minimal_fields("type_a"),
                     number_prefix="A-")
    _register_custom("type_b", fields=_minimal_fields("type_b"),
                     number_prefix="B-")

    generate(count=2, out_dir=tmp_path / "a", seed=42, doc_type="type_a")
    generate(count=2, out_dir=tmp_path / "b", seed=42, doc_type="type_b")

    assert len(list((tmp_path / "a" / "pdf").glob("A-*.pdf"))) == 2
    assert len(list((tmp_path / "b" / "pdf").glob("B-*.pdf"))) == 2


# ---------------------------------------------------------------- realistic examples


def test_expense_report_simulation(tmp_path: Path):
    """Full expense_report-like type simulation."""
    fields = [
        {"name": "report_number", "type": "str", "required": True},
        {"name": "report_date", "type": "date", "required": True},
        {"name": "employee_name", "type": "str", "required": True},
        {"name": "total_amount", "type": "decimal", "required": True},
        {"name": "currency", "type": "str", "required": False, "default": "EUR"},
        {"name": "lines", "type": "list",
         "item_fields": ["description", "date", "category", "amount"]},
    ]
    _register_custom(
        "expense_report",
        fields=fields,
        rules=[{
            "type": "line_sum",
            "lines_field": "lines",
            "lines_amount_field": "amount",
            "target_field": "total_amount",
        }],
        hints={
            "line_count": [2, 5],
            "categories": ["Travel", "Meals", "Accommodation", "Office"],
        },
        number_prefix="EXP-",
    )

    generate(count=3, out_dir=tmp_path, seed=42, doc_type="expense_report")
    for gt_path in (tmp_path / "ground_truth").glob("*.json"):
        gt = json.loads(gt_path.read_text())
        assert gt["report_number"].startswith("EXP-")
        assert gt["employee_name"]  # generated by random_person_name
        assert len(gt["lines"]) >= 2
        # Categories from hints
        for line in gt["lines"]:
            assert line["category"] in ["Travel", "Meals", "Accommodation", "Office"]
        # line_sum respected
        line_sum = sum(Decimal(str(l["amount"])) for l in gt["lines"])
        total = Decimal(str(gt["total_amount"]))
        assert abs(line_sum - total) <= Decimal("0.01")


def test_time_sheet_simulation(tmp_path: Path):
    """Full time_sheet-like type simulation with date_order rule."""
    fields = [
        {"name": "ts_number", "type": "str", "required": True},
        {"name": "ts_date", "type": "date", "required": True},
        {"name": "employee_name", "type": "str", "required": True},
        {"name": "period_start", "type": "date", "required": False},
        {"name": "period_end", "type": "date", "required": False},
        {"name": "total_hours", "type": "decimal", "required": True},
        {"name": "lines", "type": "list",
         "item_fields": ["description", "date", "hours", "task"]},
    ]
    _register_custom(
        "time_sheet",
        fields=fields,
        rules=[
            {
                "type": "line_sum",
                "lines_field": "lines",
                "lines_amount_field": "hours",
                "target_field": "total_hours",
            },
            {
                "type": "date_order",
                "earlier": "period_start",
                "later": "period_end",
            },
        ],
        hints={"line_count": [3, 8]},
        number_prefix="TS-",
    )

    generate(count=3, out_dir=tmp_path, seed=42, doc_type="time_sheet")
    for gt_path in (tmp_path / "ground_truth").glob("*.json"):
        gt = json.loads(gt_path.read_text())
        assert gt["ts_number"].startswith("TS-")
        # line_sum respected
        line_sum = sum(Decimal(str(l["hours"])) for l in gt["lines"])
        total = Decimal(str(gt["total_hours"]))
        assert abs(line_sum - total) <= Decimal("0.01")
        # date_order respected
        ps = date.fromisoformat(gt["period_start"])
        pe = date.fromisoformat(gt["period_end"])
        assert pe >= ps
