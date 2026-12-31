"""Heuristic data generator for custom document types (v1.5)."""

from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from invoicebot.models.registry import DocumentTypeSpec

from .data import random_company, random_person_name
from .validators import generate_ti_iban, generate_ti_vat


# ---------------------------------------------------------------- public API


def build_custom_data(
    rng: random.Random,
    number: str,
    spec: DocumentTypeSpec,
) -> dict:
    """Generate a plausible data dict for a custom document type.

    Heuristic by field type + name:
      - ``*_name`` → company or person name
      - ``*_address`` → random address
      - ``*_vat*`` → valid TI VAT ID
      - ``*_iban`` → valid TI IBAN
      - ``currency`` → "EUR"
      - ``category`` → from simulator hints or default pool
      - etc.

    After generation, applies ``spec.rules`` to ensure consistency
    (``line_sum`` → target = sum of lines, ``date_order`` → later >= earlier,
    ``amount_sum`` → field3 = field1 + field2, …).

    Args:
        rng: random.Random instance (seeded for determinism).
        number: Document number (e.g. ``EXP-2024-0001``).
        spec: DocumentTypeSpec from registry.

    Returns:
        Dict of field values (date objects, Decimal, str, list of dicts).
    """
    data: dict = {}
    year = rng.choice([2024, 2025])
    hints = spec.simulator_hints or {}

    for field in spec.fields:
        name = field.name
        ftype = field.type

        # Document number field – use provided number
        if name == spec.number_field:
            data[name] = number
            continue

        if ftype == "list":
            line_count_range = hints.get("line_count", [1, 6])
            n = rng.randint(line_count_range[0], line_count_range[1])
            data[name] = _generate_lines(rng, field.item_fields, n, hints)
        elif ftype == "date":
            data[name] = _generate_date(rng, year)
        elif ftype == "decimal":
            data[name] = _generate_decimal(rng)
        elif ftype == "int":
            data[name] = rng.randint(1, 100)
        elif ftype == "str":
            data[name] = _generate_str(rng, name, hints)
        else:
            data[name] = None

    # Post-process rules to ensure consistency
    _apply_rules(data, spec, rng, year)

    return data


# ---------------------------------------------------------------- field generators


def _generate_date(rng: random.Random, year: int) -> date:
    return date(year, rng.randint(1, 12), rng.randint(1, 28))


def _generate_decimal(rng: random.Random) -> Decimal:
    """Generate a random positive decimal (1.00 – 1000.00)."""
    return (Decimal(rng.randint(100, 100000)) / Decimal("100")).quantize(
        Decimal("0.01")
    )


def _generate_str(
    rng: random.Random, field_name: str, hints: dict,
) -> str:
    """Heuristic string generation based on field name."""
    n = field_name.lower()

    if n == "currency":
        return "EUR"
    if n == "billing_cycle":
        return rng.choice(["monthly", "quarterly", "yearly"])
    if "employee" in n and "name" in n:
        return random_person_name(rng)
    if "name" in n:
        return random_company(rng)["name"]
    if "address" in n:
        return random_company(rng)["address"]
    if "vat" in n:
        return generate_ti_vat(rng)
    if "iban" in n:
        return generate_ti_iban(rng)
    if "number" in n:
        return f"X-{rng.randint(1000, 9999)}"
    if "category" in n:
        categories = hints.get("categories") or ["General", "Other"]
        return rng.choice(categories)
    if "department" in n:
        return rng.choice(["Sales", "Engineering", "HR", "Finance", "Marketing"])
    if "period" in n:
        # e.g. "March 2025", "Q1 2025"
        month = rng.randint(1, 12)
        return f"Month {month} {rng.choice([2024, 2025])}"
    if "service" in n or "project" in n:
        return f"{random_company(rng)['name']} project"

    return f"Sample {field_name.replace('_', ' ')}"


def _generate_lines(
    rng: random.Random,
    item_fields: list[str],
    n: int,
    hints: dict,
) -> list[dict]:
    """Generate n line items based on item field names."""
    lines: list[dict] = []
    categories = hints.get("categories") or ["General", "Other"]

    for _ in range(n):
        line: dict = {}
        for fname in item_fields:
            lower = fname.lower()
            if lower == "description":
                line[fname] = f"Item {rng.randint(1, 100)}"
            elif lower == "date":
                line[fname] = _generate_date(rng, rng.choice([2024, 2025]))
            elif lower == "category":
                line[fname] = rng.choice(categories)
            elif lower in ("amount", "unit_price", "total"):
                line[fname] = _generate_decimal(rng)
            elif lower == "quantity":
                line[fname] = Decimal(rng.randint(1, 20))
            elif lower == "hours":
                line[fname] = (Decimal(rng.randint(10, 80)) / Decimal("10"))
            elif lower == "unit":
                line[fname] = rng.choice(["pcs", "kg", "box", "hour", "pallet"])
            elif lower == "task":
                line[fname] = f"Task {rng.randint(1, 50)}"
            elif lower == "project":
                line[fname] = random_company(rng)["name"]
            elif lower == "item":
                line[fname] = f"Item {rng.randint(1, 100)}"
            else:
                line[fname] = f"Sample {fname}"
        lines.append(line)

    return lines


# ---------------------------------------------------------------- rules post-processing


def _to_decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _apply_rules(
    data: dict,
    spec: DocumentTypeSpec,
    rng: random.Random,
    year: int,
) -> None:
    """Post-process data so that validation rules are satisfied.

    Each rule type adjusts data to ensure consistency.
    """
    for rule in spec.rules:
        rt = rule.get("type")

        if rt == "line_sum":
            _apply_line_sum(data, rule)
        elif rt == "date_order":
            _apply_date_order(data, rule, rng)
        elif rt == "date_gap_max":
            _apply_date_gap(data, rule, rng)
        elif rt == "non_negative":
            _apply_non_negative(data, rule)
        elif rt == "value_in":
            _apply_value_in(data, rule)
        elif rt == "amount_sum":
            _apply_amount_sum(data, rule)
        elif rt == "vat_id_format":
            _apply_vat_id_format(data, rule, rng)
        # Unknown rule types: skip silently (validator will warn later)


def _apply_line_sum(data: dict, rule: dict) -> None:
    """Set target_field = sum of lines.<amount_field>."""
    lines = data.get(rule["lines_field"]) or []
    amt_f = rule["lines_amount_field"]
    tgt = rule["target_field"]
    total = Decimal("0")
    for line in lines:
        v = _to_decimal(line.get(amt_f) if isinstance(line, dict)
                        else getattr(line, amt_f, None))
        if v is not None:
            total += v
    data[tgt] = total.quantize(Decimal("0.01"))


def _apply_date_order(data: dict, rule: dict, rng: random.Random) -> None:
    """Ensure later >= earlier."""
    earlier = data.get(rule["earlier"])
    later = data.get(rule["later"])
    if earlier is None or later is None:
        return
    if later < earlier:
        days = rng.randint(0, 30)
        data[rule["later"]] = earlier + timedelta(days=days)


def _apply_date_gap(data: dict, rule: dict, rng: random.Random) -> None:
    """Ensure (later - earlier).days <= max_days."""
    earlier = data.get(rule["earlier"])
    if earlier is None:
        return
    max_days = rule.get("max_days", 30)
    data[rule["later"]] = earlier + timedelta(days=rng.randint(0, max_days))


def _apply_non_negative(data: dict, rule: dict) -> None:
    """Flip negative values to positive."""
    for f in rule.get("fields", []):
        v = _to_decimal(data.get(f))
        if v is not None and v < 0:
            data[f] = -v


def _apply_value_in(data: dict, rule: dict) -> None:
    """Force value into allowed list (use first allowed)."""
    allowed = rule.get("allowed", [])
    if not allowed:
        return
    f = rule["field"]
    if data.get(f) not in allowed:
        data[f] = allowed[0]


def _apply_amount_sum(data: dict, rule: dict) -> None:
    """Set field3 = field1 + field2."""
    f1 = _to_decimal(data.get(rule["field1"]))
    f2 = _to_decimal(data.get(rule["field2"]))
    if f1 is None or f2 is None:
        return
    data[rule["field3"]] = (f1 + f2).quantize(Decimal("0.01"))


def _apply_vat_id_format(
    data: dict, rule: dict, rng: random.Random,
) -> None:
    """Replace value with a valid TI VAT ID if it doesn't match."""
    import re
    f = rule["field"]
    v = data.get(f)
    if v and not re.match(r"^[A-Z]{2}\d{8,12}$", str(v).strip()):
        data[f] = generate_ti_vat(rng)