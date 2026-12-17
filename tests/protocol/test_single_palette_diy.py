import pytest
from kaitaistruct import ValidationFailedError

from custom_components.ha_govee_led_ble.protocol.frame import parse_exact
from custom_components.ha_govee_led_ble.protocol.transport import fragment_byte_indexed
from custom_components.ha_govee_led_ble.protocol.writers import single_palette_diy as diy

_PALETTE = ((0x12, 0x34, 0x56), (0x78, 0x9A, 0xBC))


@pytest.mark.parametrize(
    ("parameters", "header"),
    [
        (diy.Retrace(3), "0c 32 03"),
        (diy.Spray(2, 4, 7), "0d 32 02 04 07"),
        (diy.Streamer(2, True), "0e 32 02 01"),
        (diy.Glimmer(5), "0f 32 05"),
        (diy.StarFlash(6, (0xAB, 0xCD, 0xEF)), "10 32 06 ab cd ef"),
        (diy.PileUp(1, False), "11 32 01 00"),
    ],
)
def test_direct_body_matches_reference_layout(parameters: diy.DirectParameters, header: str) -> None:
    expected = bytes.fromhex(f"{header} 02 12 34 56 78 9a bc")
    assert diy.direct_body(50, _PALETTE, parameters) == expected
    assert parse_exact(diy.Direct, expected).num_colours == 2


@pytest.mark.parametrize(
    ("variant", "direction", "header"),
    [
        (0, None, "09 00 00 32"),
        (1, None, "09 00 01 32"),
        (2, None, "09 00 02 32"),
        (3, None, "09 00 03 32"),
        (4, 0x0D, "0a 00 04 0d 32"),
        (5, None, "09 00 05 32"),
        (6, 0x0E, "0a 00 06 0e 32"),
        (7, 0x0D, "0a 00 07 0d 32"),
        (8, None, "09 00 08 32"),
        (9, None, "09 00 09 32"),
    ],
)
def test_sized_body_matches_reference_layout(
    variant: diy.SizedVariant, direction: diy.SizedDirection | None, header: str
) -> None:
    expected = bytes.fromhex(f"{header} 02 12 34 56 78 9a bc")
    assert diy.sized_body(variant, 50, _PALETTE, direction=direction) == expected
    assert parse_exact(diy.Sized, expected).num_colours == 2


@pytest.mark.parametrize(("variant", "direction"), [(4, None), (5, 0x0D)])
def test_sized_body_refuses_direction_in_wrong_layout(
    variant: diy.SizedVariant, direction: diy.SizedDirection | None
) -> None:
    with pytest.raises(ValueError, match="direction"):
        diy.sized_body(variant, 50, _PALETTE, direction=direction)


def test_sized_body_refuses_inconsistent_length() -> None:
    with pytest.raises(ValidationFailedError):
        parse_exact(diy.Sized, bytes.fromhex("09 00 04 0d 32 02 12 34 56 78 9a bc"))


def test_direct_body_refuses_unknown_variant() -> None:
    with pytest.raises(ValidationFailedError):
        parse_exact(diy.Direct, bytes.fromhex("12 32 03 01 12 34 56"))


def test_sized_body_at_byte_indexed_first_frame_boundary() -> None:
    palette = (*_PALETTE, (0xDE, 0xF0, 0xAB))
    assert fragment_byte_indexed(0x58, diy.sized_body(0, 50, palette)) == [
        bytes.fromhex("a3 00 01 02 58 0c 00 00 32 03 12 34 56 78 9a bc de f0 ab 6e"),
        bytes.fromhex("a3 ff 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 5c"),
    ]
    assert fragment_byte_indexed(0x58, diy.sized_body(4, 50, palette, direction=0x0D)) == [
        bytes.fromhex("a3 00 01 02 58 0d 00 04 0d 32 03 12 34 56 78 9a bc de f0 cd"),
        bytes.fromhex("a3 ff ab 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 f7"),
    ]
