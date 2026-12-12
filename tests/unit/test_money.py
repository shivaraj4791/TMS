import pytest

from tms.services.errors import ValidationError
from tms.services.money import format_inr, paise_to_input, parse_rupees


@pytest.mark.parametrize("text,paise", [
    ("1200", 120000), ("1,200.50", 120050), ("₹ 99.5", 9950), ("0", 0), ("0.01", 1), ("450.00", 45000),
])
def test_parse_rupees(text, paise):
    assert parse_rupees(text) == paise


@pytest.mark.parametrize("text", ["-5", "1.234", "abc", "", "NaN", "Infinity", "1e400"])
def test_parse_rupees_rejects(text):
    with pytest.raises(ValidationError):
        parse_rupees(text)


def test_parse_rupees_empty_allowed():
    assert parse_rupees("  ", allow_empty=True) is None


def test_no_float_rounding():
    # 0.1 + 0.2 style errors must not appear
    assert parse_rupees("0.10") + parse_rupees("0.20") == parse_rupees("0.30")


@pytest.mark.parametrize("paise,text", [
    (0, "₹0.00"), (5, "₹0.05"), (120000, "₹1,200.00"), (12000050, "₹1,20,000.50"),
    (1234567890, "₹1,23,45,678.90"), (-150, "-₹1.50"),
])
def test_format_inr(paise, text):
    assert format_inr(paise) == text


def test_paise_to_input():
    assert paise_to_input(12000) == "120"
    assert paise_to_input(12050) == "120.50"
    assert paise_to_input(None) == ""
