import pytest

from tms.services.errors import ValidationError
from tms.services.measurements import parse_value, split_sequence


@pytest.mark.parametrize("raw,decimal,marker", [
    ("38", "38", None), ("36¼", "36.25", None), ("41½", "41.5", None), ("13¾", "13.75", None),
    ("36 1/4", "36.25", None), ("36.25", "36.25", None), ("1/2", "0.5", None), ("½", "0.5", None),
    ("(27)", "27", "circled"), ("( 27 )", "27", "circled"), ("15½c", "15.5", "c"), ("15½ C", "15.5", "c"),
    ("(17)c", "17", "circled+c"), ("9⅛", "9.125", None), ("0", "0", None), ("12.50", "12.5", None),
])
def test_parse_value(raw, decimal, marker):
    v = parse_value(raw)
    assert (v.value_decimal, v.marker) == (decimal, marker)


def test_parse_keeps_text_as_written():
    assert parse_value("  36  1/4 ").value_text == "36 1/4"


@pytest.mark.parametrize("raw", ["abc", "-5", "(27", "27)", "36.5½", "1/0", "3/2", "15 1/3", "1000", "12 cm", "c"])
def test_parse_value_rejects(raw):
    with pytest.raises(ValidationError):
        parse_value(raw)


def test_empty_is_none_never_invented():
    assert parse_value("") is None and parse_value("   ") is None


def test_split_sequence_pant_and_shirt_styles():
    assert split_sequence("38 - 36¼ - 41½ - (27)") == ["38", "36¼", "41½", "(27)"]
    assert split_sequence("43, 18½, 24½, 17,\n13¼, 15½c,") == ["43", "18½", "24½", "17", "13¼", "15½c"]
    assert split_sequence("36 1/4, 20") == ["36 1/4", "20"]
    assert split_sequence("") == []
