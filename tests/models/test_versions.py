"""Reported versions read and compare as the reference reads them."""

import pytest

from custom_components.ha_govee_led_ble.models.versions import ReportedVersion, parse


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("1.06.00", 10600),
        ("1.0.25", 1025),
        ("10025", 10025),
        ("1..0000", 10000),
        ("+1.00.25", 10025),
        ("-1.00", -100),
        ("2147483.647", 2147483647),
        ("2147483.648", 0),
        ("", 0),
        ("...", 0),
        ("1.0a.25", 0),
        ("1. 00.25", 0),
        ("1_0.25", 0),
        (None, None),
    ],
)
def test_versions_read_as_their_digits_without_dots(text, value) -> None:
    assert parse(text) == value


def test_versions_order_by_their_digits_not_by_part() -> None:
    assert not ReportedVersion("1.0.25").at_least("1.00.25")
    assert ReportedVersion("1.0.25").below("1.00.00")
    assert ReportedVersion("2.1.00").in_half_open_range("2.01.00", "2.02.00") is False
    assert ReportedVersion("20.100").in_half_open_range("2.01.00", "2.02.00")
    assert ReportedVersion("invalid").below("0.00.01")
    assert not ReportedVersion("invalid").at_least("0.00.01")
    assert not ReportedVersion(None).below("9.99.99")


@pytest.mark.parametrize(
    ("text", "first_is_one"),
    [
        ("1.00.00", True),
        ("1.99.99", True),
        ("1..0000", True),
        ("1.0.25", False),
        ("1.000.00", False),
        ("1.0.0.0", False),
        ("1.0000.", False),
        ("2.01.00", False),
        (None, False),
    ],
)
def test_1x_hardware_needs_seven_characters_in_three_parts(text, first_is_one) -> None:
    assert ReportedVersion(text).seven_characters_with_major("1") is first_is_one
