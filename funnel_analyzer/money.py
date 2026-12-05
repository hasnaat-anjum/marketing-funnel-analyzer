"""Money handling in integer cents.

All money in this project is stored and computed as integer cents so
there is never any float rounding drift. Only the display layer formats
cents back into a human-readable ``$X,XXX.XX`` string.
"""

__all__ = ["parse_money_to_cents", "format_cents"]


def parse_money_to_cents(raw):
    """Parse a money value into integer cents.

    Accepts ints (already cents), floats (rounded to the nearest cent),
    and strings such as ``"1234.56"``, ``"$1,234.56"``, ``"-50"`` or
    ``"(25.00)"``. Empty / None values are treated as zero.
    Raises ValueError on anything that is not a recognisable amount.
    """
    if raw is None:
        return 0
    if isinstance(raw, bool):
        raise ValueError(f"Invalid money value: {raw!r}")
    if isinstance(raw, int):
        return raw
    if isinstance(raw, float):
        return int(round(raw * 100))
    text = str(raw).strip()
    if text == "":
        return 0
    negative = False
    if text.startswith("-"):
        negative = True
        text = text[1:].strip()
    elif text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()
    text = text.replace("$", "").replace(",", "").strip()
    if text == "":
        return 0
    if "." in text:
        whole, frac = text.split(".", 1)
        if len(frac) > 2:
            raise ValueError(f"Invalid money value: {raw!r}")
        frac = (frac + "00")[:2]
    else:
        whole, frac = text, "00"
    if whole == "":
        whole = "0"
    if not whole.isdigit() or not frac.isdigit():
        raise ValueError(f"Invalid money value: {raw!r}")
    cents = int(whole) * 100 + int(frac)
    return -cents if negative else cents


def format_cents(cents):
    """Format integer cents as ``$X,XXX.XX`` (negative values get a minus)."""
    cents = int(cents)
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}${cents // 100:,}.{cents % 100:02d}"
