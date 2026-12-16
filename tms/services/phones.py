"""Phone numbers are text. We keep what was typed and a normalized form for matching and WhatsApp."""

import re

from .errors import ValidationError


def normalize_phone(raw: str | None) -> tuple[str, str]:
    """Return (phone_raw, phone_e164). Indian 10-digit mobiles become +91XXXXXXXXXX.

    Other countries must be typed with a leading + and country code.
    """
    text = (raw or "").strip()
    if not text:
        raise ValidationError("Enter a mobile number.")
    if len(text) > 30 or not re.fullmatch(r"[+\d\s\-()]+", text):
        raise ValidationError("A mobile number can only contain digits, spaces, + and -.")
    digits = re.sub(r"\D", "", text)
    if text.startswith("+") and not text.startswith("+91"):
        if not 8 <= len(digits) <= 15:
            raise ValidationError("An international number needs 8 to 15 digits after the +.")
        return text, "+" + digits
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        raise ValidationError("Enter a 10-digit mobile number (it should start with 6, 7, 8 or 9).")
    return text, "+91" + digits


def whatsapp_digits(phone_e164: str) -> str:
    return phone_e164.lstrip("+")


def display_phone(phone_e164: str) -> str:
    if phone_e164.startswith("+91") and len(phone_e164) == 13:
        n = phone_e164[3:]
        return f"{n[:5]} {n[5:]}"
    return phone_e164
