"""Data pools for synthetic invoice generation (international / English locale)."""

from __future__ import annotations

import random

# NOTE: Company brand prefixes and Slovenian city names are kept as-is
# (proper nouns). Only generic words (industry terms, street types, item
# descriptions) are translated to English for the international edition.

_PREFIXES = [
  "Aetheris", "Vanguard", "Chronos", "Solstice", "Nexus", "Ignis",
  "Aurelia", "Hyperion", "Zephyr", "Luminar", "Valoria", "Stratos", "Meridian", "Titan", "Cobalt", "Vortex", "Helios",
  "Astral", "Zenith", "Kryptos", "Orbis", "Cyberia", "Nova", "Prime", "Vertex", "Quantum", "Pulse", "Optima", "Matrix",
  "Delta"
]


# Slovenian legal forms are kept as-is because the tax IDs remain in SI format.
_SUFFIXES = ["Ltd.", "PLC", "Sole Trader", "LP"]

_SECOND_WORDS = [
    "consulting", "engineering", "technologies", "systems", "services",
    "solutions", "digital", "media", "logistics", "manufacturing",
    "trading", "development", "architecture", "design",
]

# Slovenian street proper names kept; the word for "street/road" is translated.
_STREETS = [
    "Oakwood Street", "Crown Square", "Victoria Street", "London Road",
    "Meadow Road", "Riverdale Road", "Highgate Street", "Ashford Street",
    "Kensington Street", "Beacon Street", "Harbor Square", "Wellington Street",
    "Elmwood Street", "Fairview Street", "Bramble Street", "Foxglove Street",
    "Millbrook Road", "Market Square", "Old Mill Square", "Thames Quay",
]

_CITIES = [
    ("London", "SW1A 1AA"), ("Paris", "75001"), ("Berlin", "10115"),
    ("Vienna", "1010"), ("Madrid", "28001"), ("Rome", "00184"),
    ("Amsterdam", "1012"), ("Brussels", "1000"), ("Prague", "110 00"),
    ("Warsaw", "00-001"), ("Zurich", "8001"), ("Stockholm", "111 22"),
    ("Dublin", "D02"), ("Lisbon", "1100-148"), ("Munich", "80331"),
    ("Milan", "20121"), ("Barcelona", "08001"), ("Copenhagen", "1050"),
]

_ITEM_DESCRIPTIONS = [
    "Project consulting",
    "Software development",
    "System maintenance",
    "Annual license",
    "Monthly subscription",
    "Employee training",
    "Technical support",
    "Database optimization",
    "Security audit",
    "Server setup",
    "Website design",
    "Digital marketing",
    "Legal consulting",
    "Accounting services",
    "Architectural services",
    "Goods transport",
    "Equipment installation",
    "Device repair",
    "Office rental",
    "Cleaning services",
]


def random_company(rng: random.Random) -> dict:
    """Generate a random company record."""
    from .validators import generate_ti_iban, generate_ti_vat

    prefix = rng.choice(_PREFIXES)
    if rng.random() < 0.4:
        name = f"{prefix} {rng.choice(_SECOND_WORDS)} {rng.choice(_SUFFIXES)}"
    else:
        name = f"{prefix} {rng.choice(_SUFFIXES)}"

    city, postal = rng.choice(_CITIES)
    address = f"{rng.choice(_STREETS)} {rng.randint(1, 250)}, {postal} {city}"

    return {
        "name": name,
        "vat": generate_ti_vat(rng),
        "address": address,
        "iban": generate_ti_iban(rng),
    }


def random_customer(rng: random.Random) -> dict:
    """Pick a customer (name + VAT only; no IBAN needed)."""
    c = random_company(rng)
    return {"name": c["name"], "vat": c["vat"]}


def random_item(rng: random.Random) -> dict:
    """Generate one line item with realistic quantity/price."""
    desc = rng.choice(_ITEM_DESCRIPTIONS)
    qty = rng.randint(1, 20)
    unit_price_cents = rng.randint(500, 90000)
    return {
        "description": desc,
        "quantity": qty,
        "unit_price_cents": unit_price_cents,
    }


ITEM_DESCRIPTIONS = _ITEM_DESCRIPTIONS  # exported for tests