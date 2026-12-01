from custom_components.ha_govee_led_ble import generated_protocol_adapter as protocol
from custom_components.ha_govee_led_ble import protocol_core, protocol_effect_bodies
from custom_components.ha_govee_led_ble.const import MODEL_PROFILES
from custom_components.ha_govee_led_ble.light_commands import (
    build_color_rgb,
    build_color_temp,
    build_segment_brightness,
    build_segment_color,
    build_segment_color_temp,
)
from custom_components.ha_govee_led_ble.native_scenes import build_native_scene_packets
from custom_components.ha_govee_led_ble.protocol_core import CommandWrite, H1ab2CommandWrite
from custom_components.ha_govee_led_ble.protocol_effect_bodies import A3Sequence
from custom_components.ha_govee_led_ble.protocol_parsing import parse_command_result
from custom_components.ha_govee_led_ble.protocol_settings import build_boolean_control
from custom_components.ha_govee_led_ble.scenes import MODEL_SCENES


def test_h1ab2_owns_byte_identical_command_grammar(monkeypatch):
    profile = MODEL_PROFILES["H1AB2"]
    child_types = []
    original_child = protocol_effect_bodies._child

    def child(child_type, *args):
        child_types.append(child_type)
        return original_child(child_type, *args)

    monkeypatch.setattr(protocol_effect_bodies, "_child", child)
    scene_packets = build_native_scene_packets("H1AB2", MODEL_SCENES["H1AB2"]["aurora"], profile=profile)
    ordinary = {
        "power": protocol.build_power(True, "H1AB2", profile=profile),
        "brightness": protocol.build_brightness(57, "H1AB2", profile=profile),
        "rgb": build_color_rgb(12, 34, 56, "H1AB2", profile=profile),
        "kelvin": build_color_temp(4000, "H1AB2", profile=profile),
        "segment_rgb": build_segment_color([1, 10], 12, 34, 56, "H1AB2", profile=profile),
        "segment_brightness": build_segment_brightness([1, 10], 57, "H1AB2", profile=profile),
        "segment_kelvin": build_segment_color_temp([1, 10], 4000, "H1AB2", profile=profile),
        "gradual_on": build_boolean_control("gradual", True, "H1AB2", profile=profile),
        "gradual_off": build_boolean_control("gradual", False, "H1AB2", profile=profile),
        "scene": scene_packets[-1],
    }
    expected = {
        "power": "3301010000000000000000000000000000000033",
        "brightness": "330439000000000000000000000000000000000e",
        "rgb": "330515010c22380000000000ff030000000000c8",
        "kelvin": "33051501ffffff0fa0ffd5a1ff03000000000005",
        "segment_rgb": "330515010c223800000000000102000000000037",
        "segment_brightness": "330515023901020000000000000000000000001b",
        "segment_kelvin": "33051501ffffff0fa0ffd5a101020000000000fa",
        "gradual_on": "33a3010000000000000000000000000000000091",
        "gradual_off": "33a3000000000000000000000000000000000090",
        "scene": "3305044c4000000000000000000000000000003e",
    }

    assert profile.command_grammar == "H1AB2"
    assert profile.command_ack_grammar == "H617A"
    assert {name: packet.hex() for name, packet in ordinary.items()} == expected
    for packet in ordinary.values():
        parsed = parse_command_result(packet, "H1AB2", profile=profile)
        assert parsed.parser == "h1ab2_command_write"
        assert parsed.parsed is not None
        protocol.require_profile_packet(packet, profile)
    parsed_rgb = parse_command_result(ordinary["rgb"], "H1AB2", profile=profile).parsed
    parsed_brightness = parse_command_result(ordinary["segment_brightness"], "H1AB2", profile=profile).parsed
    assert type(parsed_rgb.body.sub_body.static_body) is H1ab2CommandWrite.StaticColor
    assert type(parsed_brightness.body.sub_body.static_body) is H1ab2CommandWrite.StaticBrightness
    assert H1ab2CommandWrite.SceneActivate in child_types
    assert CommandWrite.SceneActivate not in child_types
    parser, roots = protocol_core._a3_upload_parser(profile.command_grammar)
    assert parser == "H1AB2"
    assert roots[parser][1] is H1ab2CommandWrite.UploadFrame
    A3Sequence(scene_packets, profile.command_grammar)
    for packet in scene_packets:
        protocol.require_profile_packet(packet, profile)

    assert protocol_core._COMMAND_ROOTS["H1AB2"][0] == "h1ab2_command_write"
    assert protocol_core._STATUS_QUERY_ROOTS["H1AB2"][0] == "status_query"
    assert protocol.build_firmware_query("H1AB2", profile=profile).hex() == "aa060000000000000000000000000000000000ac"
    assert protocol.build_hardware_query("H1AB2", profile=profile).hex() == "aa070300000000000000000000000000000000ae"
