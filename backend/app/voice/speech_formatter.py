"""Financial speech formatter.

Converts financial values, invoice numbers, and dates into natural
spoken-language representations suitable for TTS synthesis.

Examples:
    125000.50 INR → "one lakh twenty-five thousand rupees and fifty paise"
    INV-1005      → "Invoice one-zero-zero-five"
    2026-03-15    → "March fifteenth, twenty twenty-six"
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal


# ---------------------------------------------------------------------------
# Number word tables
# ---------------------------------------------------------------------------

_ONES = [
    "", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
]
_TENS = [
    "", "", "twenty", "thirty", "forty", "fifty",
    "sixty", "seventy", "eighty", "ninety",
]
_MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
_ORDINALS = {
    1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth",
    6: "sixth", 7: "seventh", 8: "eighth", 9: "ninth", 10: "tenth",
    11: "eleventh", 12: "twelfth", 13: "thirteenth", 14: "fourteenth",
    15: "fifteenth", 16: "sixteenth", 17: "seventeenth", 18: "eighteenth",
    19: "nineteenth", 20: "twentieth", 21: "twenty-first", 22: "twenty-second",
    23: "twenty-third", 24: "twenty-fourth", 25: "twenty-fifth",
    26: "twenty-sixth", 27: "twenty-seventh", 28: "twenty-eighth",
    29: "twenty-ninth", 30: "thirtieth", 31: "thirty-first",
}


def _hundreds(n: int) -> str:
    """Convert integer 1–999 to English words."""
    if n == 0:
        return ""
    result = ""
    if n >= 100:
        result = _ONES[n // 100] + " hundred"
        n %= 100
        if n:
            result += " "
    if n >= 20:
        result += _TENS[n // 10]
        if n % 10:
            result += "-" + _ONES[n % 10]
    elif n > 0:
        result += _ONES[n]
    return result


def _inr_lakh_system(amount: Decimal) -> str:
    """Format INR amount in Indian lakh/crore system (spoken form)."""
    paise = int(round(amount * 100)) % 100
    rupees = int(amount)
    parts: list[str] = []

    crore = rupees // 10_000_000
    if crore:
        parts.append(_hundreds(crore) + " crore")
        rupees %= 10_000_000

    lakh = rupees // 100_000
    if lakh:
        parts.append(_hundreds(lakh) + " lakh")
        rupees %= 100_000

    thousand = rupees // 1000
    if thousand:
        parts.append(_hundreds(thousand) + " thousand")
        rupees %= 1000

    if rupees:
        parts.append(_hundreds(rupees))

    result = " ".join(parts) + " rupees" if parts else "zero rupees"
    if paise:
        result += f" and {_hundreds(paise)} paise"
    return result


def _usd_system(amount: Decimal) -> str:
    """Format USD amount for speech."""
    cents = int(round(amount * 100)) % 100
    dollars = int(amount)
    parts: list[str] = []

    billions = dollars // 1_000_000_000
    if billions:
        parts.append(_hundreds(billions) + " billion")
        dollars %= 1_000_000_000

    millions = dollars // 1_000_000
    if millions:
        parts.append(_hundreds(millions) + " million")
        dollars %= 1_000_000

    thousands = dollars // 1000
    if thousands:
        parts.append(_hundreds(thousands) + " thousand")
        dollars %= 1000

    if dollars:
        parts.append(_hundreds(dollars))

    result = " ".join(parts) + " dollars" if parts else "zero dollars"
    if cents:
        result += f" and {_hundreds(cents)} cents"
    return result


def format_amount_for_speech(amount: Decimal | str | float, currency: str = "INR") -> str:
    """Convert a monetary amount to spoken language.

    >>> format_amount_for_speech(125000.50, "INR")
    'one lakh twenty-five thousand rupees and fifty paise'
    >>> format_amount_for_speech(1500.00, "USD")
    'one thousand five hundred dollars'
    """
    d = Decimal(str(amount)).quantize(Decimal("0.01"))
    cur = currency.upper()
    if cur == "INR":
        return _inr_lakh_system(d)
    elif cur in ("USD", "US"):
        return _usd_system(d)
    else:
        # Generic: "1500.50 EUR"
        return f"{d} {cur}"


def format_invoice_number_for_speech(invoice_number: str) -> str:
    """Convert invoice number to unambiguous spoken form.

    >>> format_invoice_number_for_speech("INV-1005")
    'Invoice one-zero-zero-five'
    >>> format_invoice_number_for_speech("PO-2026-003")
    'P O two-zero-two-six-zero-zero-three'
    """
    # Strip common prefixes
    prefixes = {
        "INV-": "Invoice ",
        "PO-": "P O ",
        "GRN-": "G R N ",
        "BILL-": "Bill ",
    }
    spoken_prefix = ""
    num_part = invoice_number
    for prefix, spoken in prefixes.items():
        if invoice_number.upper().startswith(prefix):
            spoken_prefix = spoken
            num_part = invoice_number[len(prefix):]
            break

    # Digit-by-digit for the numeric/alphanumeric part
    _DIGIT_WORDS = {
        "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
        "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
    }
    digit_spoken = "-".join(
        c if c.isalpha() else _DIGIT_WORDS[c] if c in _DIGIT_WORDS else c
        for c in num_part
    )
    return (spoken_prefix + digit_spoken).strip()


def format_date_for_speech(d: date | datetime | str) -> str:
    """Convert a date to unambiguous spoken form.

    >>> format_date_for_speech(date(2026, 3, 15))
    'March fifteenth, twenty twenty-six'
    """
    if isinstance(d, str):
        d = datetime.fromisoformat(d).date()
    elif isinstance(d, datetime):
        d = d.date()

    year_str = _year_to_speech(d.year)
    return f"{_MONTHS[d.month - 1]} {_ORDINALS[d.day]}, {year_str}"


def _year_to_speech(year: int) -> str:
    if year >= 2000:
        century = year // 100
        decade = year % 100
        if decade == 0:
            return _hundreds(century) + " hundred"
        return _hundreds(century) + " " + (_hundreds(decade) if decade >= 10 else "oh " + _ONES[decade])
    return _hundreds(year)


def prepare_financial_response_for_tts(text: str) -> str:
    """Post-process an AI response string for natural TTS delivery.

    - Replaces ₹ / $ with currency-prefixed number words.
    - Replaces invoice number patterns with spoken forms.
    - Replaces ISO date strings with spoken dates.
    - Removes markdown formatting.
    """
    # Remove markdown bold/italic/headers
    text = re.sub(r"[*_#`]", "", text)
    text = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", text)  # links → link text

    # ISO dates: 2026-03-15
    def _replace_date(m: re.Match) -> str:  # type: ignore[type-arg]
        try:
            return format_date_for_speech(m.group(0))
        except Exception:
            return m.group(0)

    text = re.sub(r"\b(\d{4}-\d{2}-\d{2})\b", _replace_date, text)

    # INR amounts: ₹1,25,000.50 or INR 125000
    def _replace_inr(m: re.Match) -> str:  # type: ignore[type-arg]
        num_str = m.group(1).replace(",", "")
        try:
            return format_amount_for_speech(num_str, "INR")
        except Exception:
            return m.group(0)

    text = re.sub(r"(?:₹|INR\s*)([0-9,]+(?:\.[0-9]{1,2})?)", _replace_inr, text)

    # USD amounts: $1,500.00 or USD 1500
    def _replace_usd(m: re.Match) -> str:  # type: ignore[type-arg]
        num_str = m.group(1).replace(",", "")
        try:
            return format_amount_for_speech(num_str, "USD")
        except Exception:
            return m.group(0)

    text = re.sub(r"(?:\$|USD\s*)([0-9,]+(?:\.[0-9]{1,2})?)", _replace_usd, text)

    # Invoice/PO numbers
    def _replace_inv(m: re.Match) -> str:  # type: ignore[type-arg]
        return format_invoice_number_for_speech(m.group(0))

    text = re.sub(r"\b(INV|PO|GRN)-[\w-]+", _replace_inv, text, flags=re.IGNORECASE)

    # Collapse extra whitespace
    text = re.sub(r"  +", " ", text).strip()
    return text
