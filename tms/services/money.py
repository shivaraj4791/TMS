"""Indian currency helpers. Money is always integer paise; never float."""

from decimal import Decimal, InvalidOperation

from .errors import ValidationError

MAX_PAISE = 10_000_000_00  # ₹1 crore per value: a sanity ceiling for a tailor shop


def parse_rupees(text: str | None, *, allow_empty: bool = False) -> int | None:
    """Parse '1200', '1,200.50', '₹ 99.5' into paise. Rejects negatives and >2 decimals."""
    if text is None or str(text).strip() == "":
        if allow_empty:
            return None
        raise ValidationError("Enter an amount.")
    cleaned = str(text).strip().replace("₹", "").replace(",", "").replace(" ", "")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise ValidationError(f"'{text}' is not a valid amount.") from None
    if not value.is_finite():
        raise ValidationError(f"'{text}' is not a valid amount.")
    if value < 0:
        raise ValidationError("Amount cannot be negative.")
    if value.as_tuple().exponent < -2:
        raise ValidationError("Amount can have at most 2 decimal places (paise).")
    paise = int(value * 100)
    if paise > MAX_PAISE:
        raise ValidationError("Amount is too large.")
    return paise


def _indian_group(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def format_inr(paise: int | None, *, symbol: bool = True) -> str:
    """12000050 -> '₹1,20,000.50' (Indian digit grouping)."""
    if paise is None:
        return ""
    sign = "-" if paise < 0 else ""
    rupees, ps = divmod(abs(int(paise)), 100)
    return f"{sign}{'₹' if symbol else ''}{_indian_group(rupees)}.{ps:02d}"


def paise_to_input(paise: int | None) -> str:
    """Value for an <input>: 12050 -> '120.50', 12000 -> '120'."""
    if paise is None:
        return ""
    rupees, ps = divmod(int(paise), 100)
    return f"{rupees}" if ps == 0 else f"{rupees}.{ps:02d}"
