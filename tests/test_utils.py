from datetime import date

import pytest

from temps.utils import (
    format_balance,
    format_duration,
    format_hours,
    parse_clock,
    parse_date,
    parse_hex_color,
    parse_positive_number,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("00:00", 0), ("08:30", 510), ("23:59", 1439), (" 07:05 ", 425), ("24:00", None), ("8:30", None), ("ab", None)],
)
def test_parse_clock(text, expected):
    assert parse_clock(text) == expected


def test_parse_date():
    assert parse_date("2025-05-01") == date(2025, 5, 1)
    assert parse_date("2025-02-30") is None
    assert parse_date("01.05.2025") is None


def test_parse_positive_number():
    assert parse_positive_number("38,5") == 38.5
    assert parse_positive_number("40") == 40
    assert parse_positive_number("0") is None
    assert parse_positive_number("-3") is None
    assert parse_positive_number("x") is None


def test_format_duration():
    assert format_duration(45) == "45min"
    assert format_duration(65) == "1h 05min"
    assert format_duration(156_090) == "2,601h 30min"


def test_format_balance_handles_negative_values():
    # Floor division used to render -75 minutes as "-2h 45min"
    assert format_balance(-75) == "-1h 15min"
    assert format_balance(-15) == "-15min"
    assert format_balance(3690) == "+61h 30min"
    assert format_balance(0) == "±0min"


def test_format_hours():
    assert format_hours(2400) == "40"
    assert format_hours(2310) == "38.5"


def test_parse_hex_color():
    assert parse_hex_color("#F97316") == "#f97316"
    assert parse_hex_color(" a855f7 ") == "#a855f7"
    assert parse_hex_color("#fff") is None
    assert parse_hex_color("orange") is None
