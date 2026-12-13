"""Validation & generation utilities for fictional TI tax IDs and IBANs.

The ``TI`` country code is fictional – it is not an official ISO 3166 code.
It is used so that generated demo data cannot be mistaken for real tax IDs
or bank accounts. The check-digit algorithms (VAT mod-11, IBAN mod-97) are
still mathematically consistent, which is what matters for tests and the
simulator.
"""

from __future__ import annotations

import random

COUNTRY_CODE = "TI"
# Numeric expansion of "TI" + "00" for IBAN check-digit computation:
#   T = 29, I = 18, so "TI00" -> "291800"
_TI_COUNTRY_NUMERIC = "291800"

# VAT check-digit weights (borrowed from the Slovenian mod-11 scheme,
# but used here only for generating fictional TI tax IDs).
_TI_VAT_WEIGHTS = (8, 7, 6, 5, 4, 3, 2)


# ---------------------------------------------------------------- VAT


def _ti_vat_check_digit(first_seven: str) -> int:
    s = sum(int(d) * w for d, w in zip(first_seven, _TI_VAT_WEIGHTS))
    c = 11 - (s % 11)
    if c == 10:
        c = 0
    elif c == 11:
        c = 1
    return c


def validate_ti_vat(vat: str) -> bool:
    """Validate a fictional TI VAT ID: 'TI' + 8 digits with check digit."""
    if not vat or len(vat) != 10 or not vat.startswith(COUNTRY_CODE):
        return False
    digits = vat[2:]
    if not digits.isdigit():
        return False
    expected = _ti_vat_check_digit(digits[:7])
    return int(digits[7]) == expected


def generate_ti_vat(rng: random.Random) -> str:
    """Generate a syntactically valid fictional TI VAT ID."""
    while True:
        first_seven = "".join(str(rng.randint(0, 9)) for _ in range(7))
        if first_seven[0] == "0":
            continue  # avoid IDs starting with 0 (mirrors real-world convention)
        check = _ti_vat_check_digit(first_seven)
        return COUNTRY_CODE + first_seven + str(check)


# ---------------------------------------------------------------- IBAN


def _iban_mod97(numeric: str) -> int:
    """Compute mod 97 of a big decimal string without big-int overflow."""
    remainder = 0
    for ch in numeric:
        remainder = (remainder * 10 + int(ch)) % 97
    return remainder


def generate_ti_iban(rng: random.Random) -> str:
    """Generate a valid fictional TI IBAN (TI + 2 check + 15 BBAN digits).

    BBAN layout (15 digits):
        [5-digit bank code][8-digit account][2-digit sub-account]
    """
    bank = f"{rng.randint(10000, 99999):05d}"
    account = "".join(str(rng.randint(0, 9)) for _ in range(8))
    sub = "00"
    bban = bank + account + sub  # 15 digits

    rearranged = bban + _TI_COUNTRY_NUMERIC  # BBAN + "291800"
    check = 98 - _iban_mod97(rearranged)
    return f"{COUNTRY_CODE}{check:02d}{bban}"


def validate_ti_iban(iban: str) -> bool:
    """Validate a fictional TI IBAN using mod-97."""
    iban = iban.replace(" ", "").upper()
    if len(iban) != 19 or not iban.startswith(COUNTRY_CODE):
        return False
    rearranged = iban[4:] + iban[:4]
    numeric = ""
    for ch in rearranged:
        if ch.isdigit():
            numeric += ch
        elif ch.isalpha():
            numeric += str(ord(ch) - ord("A") + 10)
        else:
            return False
    return _iban_mod97(numeric) == 1