"""The indexed part dialect keeps individual switches separate from whole-lamp power."""

import pytest

from custom_components.ha_govee_led_ble.protocol.writers import parts, standard_queries


def test_indexed_parts_query() -> None:
    assert standard_queries.query("indexed_parts") == bytes.fromhex("aa3600000000000000000000000000000000009c")


@pytest.mark.parametrize(
    ("index", "enabled", "expected"),
    [
        (0, False, "3336000000000000000000000000000000000005"),
        (0, True, "3336000100000000000000000000000000000004"),
        (1, False, "3336010000000000000000000000000000000004"),
        (1, True, "3336010100000000000000000000000000000005"),
        (2, False, "3336020000000000000000000000000000000007"),
        (2, True, "3336020100000000000000000000000000000006"),
    ],
)
def test_indexed_part_write(index: int, enabled: bool, expected: str) -> None:
    assert parts.indexed_enable(index, enabled) == bytes.fromhex(expected)
