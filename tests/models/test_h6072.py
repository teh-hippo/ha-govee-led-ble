"""H6072 colour and Kelvin share the 0x14 selector's big-endian mask."""

from custom_components.ha_govee_led_ble.models.h6072 import colour as big_endian_colour
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE, KelvinRange
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root, serialize_frame
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands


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
    assert packet[11:13] == bytes.fromhex("0001")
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
