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


# ---------------------------------------------------------------- person names (for receipt payer)


_FIRST_NAMES = [
    "John", "Jane", "Mark", "Anna", "Peter", "Maria",
    "Thomas", "Sarah", "Michael", "Laura", "David", "Elena",
]

_LAST_NAMES = [
    "Smith", "Johnson", "Brown", "Davis", "Miller", "Wilson",
    "Moore", "Taylor", "Anderson", "Thomas", "Jackson", "White",
]


def random_person_name(rng: random.Random) -> str:
    """Generate a random person name (for receipt payer)."""
    return f"{rng.choice(_FIRST_NAMES)} {rng.choice(_LAST_NAMES)}"


FIRST_NAMES = _FIRST_NAMES
LAST_NAMES = _LAST_NAMES



# ---------------------------------------------------------------- contract pools


_CONTRACT_TYPES = [
    "service",
    "sale",
    "lease",
    "mandate",
    "maintenance",
]

_OBLIGATIONS_POOL = [
    "Monthly reporting by the 5th of each month",
    "Availability 24/7 with 99.9% uptime",
    "Data confidentiality and GDPR compliance",
    "Respond to support requests within 4 hours",
    "Deliver quarterly performance reviews",
    "Maintain professional liability insurance",
    "Provide training for customer staff",
    "Comply with all applicable safety regulations",
    "Notify customer of any incidents within 24 hours",
    "Keep detailed records for audit purposes",
    "Deliver deliverables within agreed deadlines",
    "Assign a dedicated account manager",
    "Provide documentation for all processes",
    "Ensure subcontractors adhere to this agreement",
    "Refrain from disclosing confidential information",
]

_TERMINATION_POOL = [
    "30 days written notice by either party",
    "60 days written notice by either party",
    "90 days written notice by either party",
    "Immediate termination for material breach",
    "Termination upon 30 days notice with cause",
    "Automatic renewal unless 60 days notice given",
    "Termination for insolvency or bankruptcy of either party",
]


def random_contract_extras(rng: random.Random) -> dict:
    """Generate random contract-specific fields."""
    return {
        "contract_type": rng.choice(_CONTRACT_TYPES),
        "key_obligations": rng.sample(
            _OBLIGATIONS_POOL, k=rng.randint(3, 6)
        ),
        "termination_terms": rng.choice(_TERMINATION_POOL),
    }


CONTRACT_TYPES = _CONTRACT_TYPES
OBLIGATIONS_POOL = _OBLIGATIONS_POOL
TERMINATION_POOL = _TERMINATION_POOL



# ---------------------------------------------------------------- quote pools


_QUOTE_TERMS_POOL = [
    "Payment within 30 days of invoice",
    "Valid for 30 days",
    "Prices valid for 60 days",
    "50% advance payment, 50% on delivery",
    "Net 30, subject to approval",
    "This offer is valid until the date shown above",
]


def random_quote_terms(rng: random.Random) -> str:
    """Generate a random quote terms string."""
    return rng.choice(_QUOTE_TERMS_POOL)


QUOTE_TERMS_POOL = _QUOTE_TERMS_POOL


# ---------------------------------------------------------------- receipt pools


_PAYMENT_METHODS_POOL = [
    "cash",
    "card",
    "bank_transfer",
    "cheque",
    "other",
]


def random_payment_method(rng: random.Random) -> str:
    """Generate a random payment method."""
    return rng.choice(_PAYMENT_METHODS_POOL)


PAYMENT_METHODS_POOL = _PAYMENT_METHODS_POOL


# ---------------------------------------------------------------- credit note pools


_CREDIT_REASONS_POOL = [
    "return",
    "discount",
    "correction",
    "other",
]


def random_credit_reason(rng: random.Random) -> str:
    """Generate a random credit note reason."""
    return rng.choice(_CREDIT_REASONS_POOL)


CREDIT_REASONS_POOL = _CREDIT_REASONS_POOL


# ---------------------------------------------------------------- PO pools (v1.4)


_PO_TERMS_POOL = [
    "Net 30",
    "Net 60",
    "FOB destination",
    "Delivery within 14 days",
    "Payment on delivery",
    "2/10 net 30",
    "CIF Incoterms 2020",
]


def random_po_terms(rng: random.Random) -> str:
    """Generate a random PO terms string."""
    return rng.choice(_PO_TERMS_POOL)


PO_TERMS_POOL = _PO_TERMS_POOL


# ---------------------------------------------------------------- DN pools (v1.4)


_DN_UNITS_POOL = [
    "pcs",
    "kg",
    "box",
    "pallet",
    "liter",
    "meter",
    "pack",
]

_DN_NOTES_POOL = [
    "Handle with care – fragile contents",
    "Deliver to loading dock B",
    "Temperature-controlled shipment required",
    "Signature required on delivery",
    "Check contents upon receipt",
    "Store in dry conditions",
    "Do not stack more than 3 pallets high",
    "Keep upright",
]


def random_dn_unit(rng: random.Random) -> str:
    """Generate a random delivery note unit."""
    return rng.choice(_DN_UNITS_POOL)


def random_dn_notes(rng: random.Random) -> str:
    """Generate a random delivery note shipping notes."""
    return rng.choice(_DN_NOTES_POOL)


DN_UNITS_POOL = _DN_UNITS_POOL
DN_NOTES_POOL = _DN_NOTES_POOL
