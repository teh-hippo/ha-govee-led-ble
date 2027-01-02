"""H6072 colours and whites share the 0x14 selector, with their mask bytes in opposite orders."""

from custom_components.ha_govee_led_ble.models.h6072 import colour as big_endian_colour
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE, KelvinRange
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root, serialize_frame
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands
from custom_components.ha_govee_led_ble.runtime.intents import ColourTemp, SegmentColour, frames
from tests.identified import resolve_for


def test_big_endian_colour_uses_big_endian_mask() -> None:
    packet = big_endian_colour.static_colour((18, 52, 86), 0, (171, 205, 239), 0x81)
    assert packet[:13] == bytes.fromhex("3305141234560000abcdef0081")
    assert packet[13:-1] == bytes(6)
    assert packet[-1] == xor_checksum(packet[:-1])


def test_big_endian_colour_keeps_kelvin_and_companion() -> None:
    kelvin, preview = KelvinRange(2200, 6500, palette_aliases=False)(2700)
    packet = big_endian_colour.static_colour(RGB_WHITE, kelvin, preview, 1)
    assert packet[:3] == bytes.fromhex("330514")
    assert packet[3:6] == bytes(RGB_WHITE)
    assert packet[6:8] == kelvin.to_bytes(2, "big")
    assert packet[8:11] == bytes(preview)
    assert packet[11:13] == bytes.fromhex("0100")
    assert packet[13:-1] == bytes(6)
    assert packet[-1] == xor_checksum(packet[:-1])


def test_colour_15_keeps_direct_white_for_kelvin() -> None:
    kelvin, preview = KelvinRange(2200, 6500, palette_aliases=False)(2700)
    packet = standard_commands.static_colour(RGB_WHITE, kelvin, preview, 1)
    assert packet[:3] == bytes.fromhex("330515")
    assert packet[4:7] == bytes(RGB_WHITE)
    assert packet[7:9] == kelvin.to_bytes(2, "big")
    assert packet[9:12] == bytes(preview)
    assert packet[-1] == xor_checksum(packet[:-1])


def test_raw_big_endian_colour_schema_keeps_zero_direct_rgb_for_a_kelvin_body() -> None:
    kelvin, preview = KelvinRange(2200, 6500, palette_aliases=False)(2700)
    packet = big_endian_colour.static_colour(RGB_WHITE, kelvin, preview, 1)
    raw = parse(schema_root("h6072").ColourWrite, packet)
    raw.body.rgb_direct.red = raw.body.rgb_direct.green = raw.body.rgb_direct.blue = 0
    rebuilt = serialize_frame(raw)
    assert rebuilt[3:6] == bytes(3)
    assert rebuilt[6:11] == packet[6:11]
    assert rebuilt[-1] == xor_checksum(rebuilt[:-1])


def test_a_white_on_some_sections_puts_the_low_mask_byte_first() -> None:
    model = resolve_for(MODELS["H6072"], protocol="1/1", firmware="1.00.10", hardware="1.00.01")
    groups = (((2, 5, 8), (255, 213, 161)), ((1, 3, 4, 6, 7), (255, 0, 0)))
    assert [frame.hex() for frame in frames(model, SegmentColour(groups))] == [
        "330514ffffff0fa0ffd5a192000000000000006b",
        "330514ff00000000000000006d000000000000b0",
    ]


def test_old_slider_repeats_the_temperature_colour() -> None:
    model = resolve_for(MODELS["H6072"], protocol="1/1", firmware="1.00.10", hardware="1.00.01")
    (packet,) = frames(model, ColourTemp(2000))
    assert packet[:13] == bytes.fromhex("33 05 14 ff8d0b 07d0 ff8d0b ff00")
