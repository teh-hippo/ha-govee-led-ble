"""Evidence-backed music parameter tests."""

import asyncio
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, patch

import pytest
from bleak import BleakError
from homeassistant.core import CoreState

from custom_components.ha_govee_led_ble.const import (
    MODEL_PROFILES,
    BrightnessEvidence,
    ModelProfile,
    device_profile,
    get_profile,
)
from custom_components.ha_govee_led_ble.control_arbiter import ControlIntent
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_expectations import expectations_from_packet
from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode, parse_color_mode
from custom_components.ha_govee_led_ble.effect_catalogue import MODEL_EFFECT_CATALOGUES, NativeModeOption
from custom_components.ha_govee_led_ble.effect_compiler import CompatibilityState, compatibility, compile_music_profile
from custom_components.ha_govee_led_ble.effect_deployments import (
    EffectDeploymentRepository,
    ObservationConfidence,
    PriorControlState,
)
from custom_components.ha_govee_led_ble.effect_domain import LibraryItem, MusicProfile
from custom_components.ha_govee_led_ble.effect_persistence_validation import EffectStorageError
from custom_components.ha_govee_led_ble.effect_runtime import (
    EffectDeploymentEngine,
    async_apply_compiled_profile,
    compiled_observation,
)
from custom_components.ha_govee_led_ble.effect_selector import compatible_saved_effects
from custom_components.ha_govee_led_ble.generated_protocol_adapter import (
    build_brightness,
    build_power,
    parse_command_ack_result,
    parse_status,
    upload_ack_mode,
    upload_ack_success,
)
from custom_components.ha_govee_led_ble.light_commands import build_color_rgb
from custom_components.ha_govee_led_ble.music_commands import (
    build_music_params,
    prepare_music_profile_writes,
    prepare_music_request,
)
from custom_components.ha_govee_led_ble.music_semantics import (
    H7020_MUSIC_VARIANTS,
    MusicParamSpec,
    MusicVariant,
    capture_music_parameters,
    music_variant,
)
from custom_components.ha_govee_led_ble.protocol_core import MusicBody
from custom_components.ha_govee_led_ble.transport import WRITE_UUID, reassemble_a3, xor_checksum
from tests.storage_test_double import InMemoryVersionedDocumentStore

H = bytes.fromhex


@pytest.mark.parametrize(
    "ic,mode,parameters,tail",
    [
        (50, "piano_keys", {"key_count": 30, "gradient": True}, "011e23010f"),
        (12, "piano_keys", {"key_count": 12, "gradient": False}, "000c0a0306"),
        (50, "day_and_night", {"speed": 100}, "076400"),
        (12, "day_and_night", {}, "063200"),
    ],
)
def test_native_strip_music_keeps_exact_selector_geometry_and_independent_speed_default(ic, mode, parameters, tail):
    profile = replace(MODEL_PROFILES["H1AB2"], physical_ic_count=ic)
    compiled = compile_music_profile(
        LibraryItem.new("Onboard", MusicProfile("H1AB2", mode, 42, parameters=parameters, palette=((1, 2, 3),))),
        "H1AB2",
        profile=profile,
    )
    code = 7 if mode == "piano_keys" else 55
    expected_body = bytes((code, 1, 1, 2, 3)) + H(tail)
    assert reassemble_a3(compiled.packets[1:-1]) == (H("010241") + expected_body).ljust(34, b"\0")
    selector = bytes((0x33, 5, 0x13, code, 42)).ljust(19, b"\0")
    assert compiled.packets[-1] == selector + bytes((xor_checksum(selector),))
    assert expectations_from_packet(compiled.packets[-1], "H1AB2")["music_mode"] == mode


def test_music_geometry_uses_declared_policy_not_layout_name():
    source = get_profile("H61F5")
    variants = tuple(
        replace(variant, layout="synthetic_music_parameters")
        for variant in source.music_variants
        if variant.mode_code in {0x34, 0x37}
    )
    profile = replace(source, physical_ic_count=50, music_variants=variants)

    piano = music_variant(profile, 0x34)
    day_and_night = music_variant(profile, 0x37)

    assert piano is not None and piano.parameters[0].default == 15
    assert (piano.parameters[0].min_value, piano.parameters[0].max_value) == (9, 30)
    assert day_and_night is not None and day_and_night.parameters[0].default == 7
    assert day_and_night.parameters[0].max_value == 10
    assert day_and_night.parameters[1].default == 20


@pytest.mark.parametrize(
    "mode,code,parameters,tail",
    [
        ("shiny", 49, {}, "0a6408"),
        ("jumping", 74, {"direction": "counterclockwise"}, "01"),
        ("hopping", 72, {"background": 0x123456, "relative_brightness": 37}, "12345625"),
        ("hopping", 72, {"background": 0, "relative_brightness": 0}, "00000000"),
        ("firefly", 81, {}, ""),
        ("rolling", 113, {"direction": "clockwise"}, "00"),
    ],
)
def test_permanent_light_music_companions_keep_palette_direction_and_background(mode, code, parameters, tail):
    palette = ((1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12))
    compiled = compile_music_profile(
        LibraryItem.new("Onboard", MusicProfile("H705A", mode, 42, parameters=parameters, palette=palette)),
        "H705A",
    )
    expected_body = bytes((code, 4)) + H("0102030405060708090a0b0c") + H(tail)
    assert reassemble_a3(compiled.packets[1:-1]) == (H("010241") + expected_body).ljust(34, b"\0")
    selector = bytes((0x33, 5, 0x13, code, 42)).ljust(19, b"\0")
    assert compiled.packets[-1] == selector + bytes([xor_checksum(selector)])
    assert expectations_from_packet(compiled.packets[-1], "H705A")["music_mode"] == mode


@pytest.mark.parametrize(
    "mode,code,calm,parameters,tail",
    [
        ("stippling", 131, None, {}, ""),
        ("rhythm", 75, False, {}, "00"),
        ("rhythm", 75, True, {}, "01"),
        ("hopping", 72, None, {"background": 0x123456, "relative_brightness": 100}, "12345664"),
        ("colourful", 99, None, {}, ""),
        ("luminous", 81, None, {}, ""),
        ("rolling", 73, None, {}, ""),
        ("bloom", 67, True, {}, "01"),
    ],
)
def test_three_head_music_companions_keep_exact_mode_and_tail(mode, code, calm, parameters, tail):
    palette = ((1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12))
    compiled = compile_music_profile(
        LibraryItem.new("Onboard", MusicProfile("H60B2", mode, 42, calm=calm, parameters=parameters, palette=palette)),
        "H60B2",
    )
    expected_body = bytes((code, 4)) + H("0102030405060708090a0b0c") + H(tail)
    envelope = reassemble_a3(compiled.packets[1:-1])
    assert envelope == (H("010241") + expected_body).ljust(34, b"\0")
    selector = (bytes((0x33, 5, 0x13, code, 42))).ljust(19, b"\0")
    assert compiled.packets[-1] == selector + bytes([xor_checksum(selector)])
    assert expectations_from_packet(compiled.packets[-1], "H60B2")["music_mode"] == mode


async def test_h60b2_music_param_edits_activate_while_sensitivity_only_sends_selector(hass):
    from unittest.mock import AsyncMock

    from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
    from custom_components.ha_govee_led_ble.effect_domain import effect_content_from_dict
    from custom_components.ha_govee_led_ble.music_commands import prepare_music_profile_writes
    from custom_components.ha_govee_led_ble.music_semantics import music_variant

    coord = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H60B2", configuration_url=None)
    assert coord.profile.music_params_require_activation
    coord.music_mode = "rhythm"
    coord.music_sensitivity = 42
    variant = music_variant(coord.profile, 75)
    assert variant is not None
    coord._music_body = ("rhythm", variant.template)
    coord.async_write_music_sequence = AsyncMock()
    await coord.async_apply_music_params(75, calm=True)
    writes = coord.async_write_music_sequence.await_args.args[0]
    packets = [packet for packet, _ in writes.writes]
    assert packets[0][0] == 0xA3
    assert packets[-1][:5] == bytes((0x33, 0x05, 0x13, 75, 42))

    sensitivity_only = prepare_music_profile_writes(
        "H60B2", "rhythm", 77, None, False, {}, profile=coord.profile, include_parameters=False
    )
    assert [packet[0] for packet, _ in sensitivity_only] == [0x33, 0x33]
    assert sensitivity_only[-1][0][:5] == bytes((0x33, 0x05, 0x13, 75, 77))

    for legacy, canonical in (("spectrum", "stippling"), ("energetic", "colourful"), ("firefly", "luminous")):
        content = effect_content_from_dict(
            {
                "kind": "music_profile",
                "model": "H60B2",
                "mode": legacy,
                "sensitivity": 42,
                "colour": None,
                "calm": None,
                "parameters": {},
            }
        )
        assert content.mode == canonical
        assert compile_music_profile(LibraryItem.new("Legacy", content), "H60B2").packets


@pytest.mark.parametrize("mode", ["energetic", "rhythm", "impact", "spray"])
@pytest.mark.parametrize("model,pact", [("H6046", 1), ("H6053", 1), ("H6053", 2)])
def test_per_bar_selectors_are_one_ordered_request_with_packet_specific_state(mode, model, pact):
    profile = device_profile(model, pact, 1, firmware="1.08.05", hardware="1.00.00")
    writes = prepare_music_profile_writes(
        model,
        mode,
        42,
        None,
        mode == "rhythm",
        {"left_colour": 0x112233, "right_colour": 0x445566},
        profile=profile,
    )
    assert len(writes) == 3
    left, right = writes[1:]
    offset = 1 if mode == "rhythm" else 0
    assert left[0][5 + offset : 10 + offset] == H("0101112233")
    assert right[0][5 + offset : 10 + offset] == H("0110445566")
    assert left[1]["music_left_colour"] == 0x112233
    assert "music_right_colour" not in left[1]
    assert right[1]["music_right_colour"] == 0x445566
    assert "music_left_colour" not in right[1]
    assert expectations_from_packet(left[0], model, profile=profile)["music_left_colour"] == 0x112233
    assert "music_right_colour" not in expectations_from_packet(left[0], model, profile=profile)


def test_h6046_equal_bar_colours_collapse_and_omitted_bar_is_not_invented():
    equal = prepare_music_profile_writes(
        "H6046", "rhythm", 99, None, False, {"left_colour": 0x112233, "right_colour": 0x112233}
    )
    assert len(equal) == 2 and equal[1][0][7] == 17
    assert equal[1][1]["music_left_colour"] == equal[1][1]["music_right_colour"] == 0x112233
    left = prepare_music_profile_writes("H6046", "rhythm", 99, None, False, {"left_colour": 0x112233})
    assert left[1][0][7] == 1
    assert "music_right_colour" not in left[1][1]
    automatic = prepare_music_profile_writes(
        "H6046", "rhythm", 99, None, True, {"fixed_colour": False, "left_colour": 0x112233}
    )
    assert automatic[1][0][6] == 0
    assert automatic[1][1]["music_fixed_colour"] is False
    assert "music_left_colour" not in automatic[1][1]


@pytest.mark.parametrize(
    ("mode", "code", "minimum"), [("beat", 73, 2), ("torch", 80, 1), ("rainbow_ring", 81, 6), ("glitter", 82, 1)]
)
@pytest.mark.parametrize("model,pact", [("H6046", 1), ("H6053", 1), ("H6053", 2)])
def test_bar_palette_bounds_upload_before_selector_and_retained_body(mode, code, minimum, model, pact):
    profile = device_profile(model, pact, 1, firmware="1.08.05", hardware="1.00.00")
    for size in (minimum, 8):
        palette = [(1, 2, 3)] * size
        writes = prepare_music_profile_writes(model, mode, 0, None, False, {}, palette=palette, profile=profile)
        envelope = reassemble_a3([packet for packet, _ in writes[1:-1]])
        assert envelope[2 : 6 + 3 * size] == bytes((0x41, code, size)) + H("010203") * size + b"\x00"
        assert writes[-1][0][:5] == bytes((0x33, 5, 0x13, code, 0))
        assert writes[-1][0][5:19] == bytes(14)
        assert "_music_body" not in writes[-1][1]
        assert writes.body is not None and writes.body[0] == mode
        assert upload_ack_mode([packet for packet, _ in writes], len(writes) - 2, model, profile=profile) == code
    for size in (minimum - 1, 9):
        with pytest.raises(ValueError):
            prepare_music_request(model, mode, 99, None, False, {}, palette=[(1, 2, 3)] * size, profile=profile)
    with pytest.raises(ValueError, match="sensitivity"):
        prepare_music_request(model, mode, 100, None, False, {}, profile=profile)


@pytest.mark.parametrize("model", ["H6046", "H6053"])
def test_bar_music_ack_matches_mode_and_separate_zero_result(model):
    for mode, status in ((73, 0), (73, 1), (80, 0)):
        raw = bytes((0xA3, 0x41, mode, status)) + bytes(15)
        parsed = parse_command_ack_result(raw + bytes((xor_checksum(raw),)), model).parsed
        assert parsed is not None
        assert upload_ack_success(parsed, 0x41, 73, protocol=0xA3) is ((status == 0) if mode == 73 else None)
        assert upload_ack_success(parsed, 0x41, 73, protocol=0xAA) is None


@pytest.mark.parametrize("pact", [1, 2])
def test_pact_qualified_music_full_frames_keep_expanded_upload_and_targeted_selector_independent(pact):
    profile = device_profile("H6053", pact, 1, firmware="1.08.05", hardware="1.00.00")
    assert profile.outbound_transform is not None
    writes = prepare_music_profile_writes("H6053", "beat", 99, None, False, {}, profile=profile)
    assert tuple(packet for packet, _ in writes[1:-1]) == (
        H("a3000102414903ff000000ff000000ff00000054"),
        H("a3ff00000000000000000000000000000000005c"),
    )
    assert profile.outbound_transform(writes[-1][0]) == H(
        "33050c4963000000000000000000000000000010" if pact == 1 else "330513496300000000000000000000000000000f"
    )
    fixed = prepare_music_profile_writes(
        "H6053",
        "rhythm",
        50 if pact == 1 else 99,
        None,
        pact == 1,
        {"right_colour": 0x0C2238} if pact == 1 else {"left_colour": 0xFF0000},
        profile=profile,
    )
    assert profile.outbound_transform(fixed[-1][0]) == H(
        "33050c05320101100c223800000000000000000b" if pact == 1 else "3305130363000101ff00000000000000000000ba"
    )
    older = device_profile("H6053", pact, 1, firmware="1.07.99", hardware="1.00.00")
    with pytest.raises(ValueError, match="support"):
        prepare_music_profile_writes("H6053", "beat", 99, None, False, {}, profile=older)


def test_h6046_two_colour_readback_and_persistence_keep_unequal_siblings():
    raw = H("aa051303320101112233445566") + bytes(6)
    generated = parse_status(raw + bytes((xor_checksum(raw),)), "H6046")
    assert generated is not None
    parsed = parse_color_mode(generated, "H6046")
    assert parsed.music_left_colour == 0x112233 and parsed.music_right_colour == 0x445566
    assert parsed.music_fixed_colour is True and parsed.music_calm is True
    parameters = capture_music_parameters(parsed, get_profile("H6046"), "rhythm")
    assert parameters == {"fixed_colour": True, "left_colour": 0x112233, "right_colour": 0x445566}
    state = PriorControlState(
        mode="music",
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        music_mode="rhythm",
        music_model="H6046",
        music_parameters=parameters,
    )
    assert PriorControlState.from_dict(state.to_dict()).music_parameters == parameters


async def test_h6046_per_bar_state_is_installed_at_each_physical_attempt(hass):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H6046", configuration_url="test")
    coordinator.pact_type, coordinator.pact_code = 1, 1
    coordinator._resolve_device_profile()
    coordinator.music_left_colour, coordinator.music_right_colour = 0x010203, 0x040506
    writes = prepare_music_profile_writes(
        "H6046",
        "rhythm",
        42,
        None,
        True,
        {"left_colour": 0x112233, "right_colour": 0x445566},
        profile=coordinator.profile,
    )
    attempts = []

    async def write(_uuid, packet, **_kwargs):
        attempts.append(packet)
        if packet == writes[1][0]:
            assert coordinator.music_left_colour == 0x112233
            assert coordinator.music_right_colour == 0x040506
        if packet == writes[2][0]:
            assert coordinator.music_right_colour == 0x445566

    with _music_transport(coordinator) as physical:
        physical.side_effect = write
        await coordinator.async_write_music_sequence(
            writes,
            mode_code=3,
            physical_ic_count=coordinator.profile.physical_ic_count,
            intent=ControlIntent.USER,
        )
    assert attempts == [packet for packet, _ in writes]


@pytest.mark.parametrize("mode", ["energetic", "rhythm", "torch"])
def test_h6046_compiled_observation_requires_only_readable_music_fields(mode):
    profile = get_profile("H6046")
    parameters = {} if mode == "torch" else {"left_colour": 0x112233, "right_colour": 0x445566}
    compiled = compile_music_profile(
        LibraryItem.new("Music", MusicProfile("H6046", mode, 42, parameters=parameters)), "H6046", profile=profile
    )
    expected, confidence = compiled_observation(compiled, profile=profile)
    assert expected["music_mode"] == mode and expected["music_sensitivity"] == 42
    assert ("music_calm" in expected) is (mode == "rhythm")
    if mode == "torch":
        assert confidence is ObservationConfidence.MODE_MATCH
        assert expected == {"is_on": True, "music_mode": "torch", "music_sensitivity": 42}
    else:
        assert confidence is ObservationConfidence.SETTINGS_MATCH
        assert expected["music_left_colour"] == 0x112233 and expected["music_right_colour"] == 0x445566


@pytest.mark.parametrize("readback", ["matching", "stale", "wrong_right"])
async def test_h6046_recovery_requires_fresh_both_bar_colours(hass, readback):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H6046", configuration_url="test")
    coordinator.pact_type, coordinator.pact_code = 1, 1
    coordinator._resolve_device_profile()
    parameters = {"fixed_colour": True, "left_colour": 0x112233, "right_colour": 0x445566}
    state = replace(
        coordinator.capture_effect_control_state(),
        mode="music",
        is_on=True,
        music_mode="rhythm",
        music_calm=True,
        music_parameters=parameters,
    )
    prepared = coordinator._prepare_music_restore(state)
    assert prepared is not None
    variant, writes = prepared

    async def observe(_request):
        if readback != "stale":
            for key, value in parameters.items():
                field = f"music_{key}"
                setattr(coordinator, field, value)
                coordinator._field_revisions[field] = coordinator._field_revisions.get(field, 0) + 1
            if readback == "wrong_right":
                coordinator.music_right_colour = 0x778899
        return True

    with _music_transport(coordinator), patch.object(coordinator, "refresh_state", side_effect=observe):
        restored = await coordinator._restore_music(state, variant, writes, coordinator.profile.physical_ic_count, True)
    assert restored is (readback == "matching")
    assert coordinator._prepare_music_restore(replace(state, music_parameters=None)) is None


@pytest.mark.parametrize(
    ("mode", "code", "tail"),
    [
        ("sway", 0x8E, "000000"),
        ("flow", 0x59, "000205"),
        ("star", 0x98, "0000ff03"),
        ("twinkle", 0x8F, "000000"),
        ("hopping", 0x48, "010101030000"),
        ("rolling", 0x5A, "080000"),
        ("day_and_night", 0x37, "030a00"),
        ("piano_keys", 0x34, "00050a0404"),
        ("separation", 0x5D, "080000"),
    ],
)
def test_h7025_palettes_use_exact_style_tails_before_activation(mode, code, tail):
    palette = [(1, 2, 3), (4, 5, 6)]
    packets = prepare_music_request("H7025", mode, 42, None, False, {}, palette=palette)
    expected_body = bytes((code, 2)) + H("010203040506" + tail)
    envelope = reassemble_a3(packets[1:-1])
    assert envelope[2 : 3 + len(expected_body)] == b"\x41" + expected_body
    assert packets[-1][:5] == bytes((0x33, 0x05, 0x13, code, 42))
    assert len(packets[1:-1]) == 2


def test_h7025_rhythm_uses_explicit_inline_selector_not_bare_default():
    packets = prepare_music_request("H7025", "rhythm", 42, (17, 34, 51), True, {})
    assert len(packets) == 2
    assert packets[-1][:10] == H("330513032a0101112233")
    with pytest.raises(ValueError, match="authored palette"):
        prepare_music_request("H7025", "rhythm", 42, None, False, {}, palette=[(1, 2, 3)])


@pytest.mark.parametrize(
    ("mode", "parameters", "palette"),
    [
        ("piano_keys", {}, [(1, 2, 3)] * 6),
        ("separation", {}, [(1, 2, 3)]),
        ("rolling", {"direction": "gather"}, None),
        ("flow", {"group_count": 4}, None),
        ("star", {"relative_brightness": 20}, None),
    ],
)
def test_h7025_rejects_other_styles_bounds_and_unqualified_controls(mode, parameters, palette):
    with pytest.raises(ValueError):
        prepare_music_request("H7025", mode, 42, None, False, parameters, palette=palette)


def test_h7025_six_colour_hopping_uses_app_fragmentation_with_complete_tail():
    packets = prepare_music_request("H7025", "hopping", 42, None, False, {}, palette=[(1, 2, 3)] * 6)
    assert [packet[1] for packet in packets[1:-1]] == [0, 0xFF]
    assert packets[1][3] == 2
    envelope = reassemble_a3(packets[1:-1])
    assert envelope[2:29] == H("414806") + H("010203") * 6 + H("010101030000")


_EVIDENCE_BODIES = {
    (0x30, ()): "0102413007ff0000ff7f00ffff0000ff000000ff00ffff8b00ff0a50000000000000",
    (0x30, ((27, 0x14),)): "0102413007ff0000ff7f00ffff0000ff000000ff00ffff8b00ff0a14000000000000",
    (0x31, ((20, 0x14), (21, 0x46))): ("0102413105ff0000ff7f00ffff0000ff000000ff14460a0000000000000000000000"),
    (0x32, ((20, 0x05),)): "0102413205ff7f00ff0000ffff000000ff00ff0005015e0000000000000000000000",
    (0x33, ((29, 0),)): (
        "0103413307ff0000ff7f00ffff0000ff000000ff00ffff8b00ffff000000620103020600000000000000000000000000000000"
    ),
    (0x34, ()): "0102413407ff0000ff7f00ffff0000ff000000ff00ffff8b00ff000f0a0407000000",
    (0x35, ((26, 1), (28, 3))): ("0102413507ff0000ff7f00ffff0000ff000000ff00ffff8b00ff0101035000000000"),
    (0x37, ((26, 7), (27, 0x32))): ("0102413707ff0000ff7f00ffff0000ff000000ff00ffff8b00ff0732000000000000"),
}


def _assemble(frames: list[bytes]) -> bytes:
    for frame in frames:
        assert len(frame) == 20 and xor_checksum(frame[:19]) == frame[19]
    return b"".join(frame[2:19] for frame in frames)


@contextmanager
def _music_transport(coordinator):
    client = SimpleNamespace(is_connected=True, write_gatt_char=AsyncMock())
    sequence = coordinator.async_write_effect_sequence

    async def acknowledged_sequence(packets, *, require_upload_ack=False, upload_ack_index=None, writer=None, **kwargs):
        # This fake radio supplies successful ACKs. Correlation/negative ACK handling
        # belongs to the parent-owned transport tests, not these music state tests.
        if require_upload_ack:
            assert upload_ack_index is not None and packets[upload_ack_index][0] == 0xA3
        await sequence(packets, writer=writer, **kwargs)

    async def prepared_baseline():
        if (
            coordinator.effect is not None
            or coordinator.diy_code is not None
            or coordinator.music_mode != "off"
            or coordinator.video_mode != "off"
        ):
            return coordinator._pre_mode_snapshot
        return replace(coordinator.capture_effect_control_state(), mode="colour")

    with (
        patch.object(coordinator, "_client", client),
        patch.object(coordinator, "_ensure_connected", new_callable=AsyncMock, return_value=client),
        patch.object(coordinator, "_disconnect_locked", new_callable=AsyncMock),
        patch.object(coordinator, "_renew_foreground_lease"),
        patch.object(coordinator, "refresh_state", new_callable=AsyncMock, return_value=False),
        patch.object(coordinator, "async_write_effect_sequence", side_effect=acknowledged_sequence),
        patch.object(coordinator, "async_prepare_static_baseline", side_effect=prepared_baseline),
    ):
        yield client.write_gatt_char


def _notify(coordinator, payload: bytes) -> None:
    frame = bytearray(payload.ljust(19, b"\x00"))
    frame.append(xor_checksum(frame))
    coordinator._notify_callback(None, frame)


def _h7020_music_selector(
    mode: int,
    sensitivity: int,
    response: int = 0,
    colour: tuple[int, int, int] | None = None,
) -> bytes:
    packet = bytes(
        [
            0x33,
            0x05,
            0x13,
            mode,
            sensitivity,
            response,
            int(colour is not None),
            *(colour or (0, 0, 0)),
            *([0] * 9),
        ]
    )
    return packet + bytes([xor_checksum(packet)])


def _h7020_coordinator(hass) -> GoveeBLECoordinator:
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H7020", configuration_url="test")
    coordinator.pact_type, coordinator.pact_code = 1, 1
    coordinator._resolve_device_profile()
    return coordinator


@pytest.mark.parametrize("mode,parameters", [("rhythm", {}), ("separation", {"point": 4})])
def test_music_profile_preparation_scopes_state_to_packets(mode, parameters):
    from custom_components.ha_govee_led_ble import music_commands

    with (
        patch.object(
            music_commands, "compile_music_parameters", wraps=music_commands.compile_music_parameters
        ) as compile,
        patch.object(music_commands, "encode_music_parameters", wraps=music_commands.encode_music_parameters) as encode,
    ):
        writes = prepare_music_profile_writes("H617A", mode, 50, None, False, parameters)
        compile.assert_called_once()
        assert encode.call_count == int(mode == "separation")
    assert tuple(packet for packet, _ in writes) == prepare_music_request("H617A", mode, 50, None, False, parameters)
    assert writes[0][1] == {"is_on": True}
    selector = 1 if mode == "rhythm" else len(writes) - 1
    assert writes[selector][1] == {
        "music_mode": mode,
        "music_sensitivity": 50,
        **({"music_color": None, "music_calm": False} if mode == "rhythm" else {}),
        "video_mode": "off",
        "effect": None,
        "diy_code": None,
    }
    if mode == "rhythm":
        assert len(writes) == 2
    else:
        assert len(writes) == 4
        assert writes[1][1] == {}
        assert writes.first_upload == 1 and writes.last_upload == 2
        assert writes[2][1]["music_separation_point"] == 4
        assert writes.palette is not None and writes.palette[0] == mode


@pytest.mark.parametrize("fresh_notification", [False, True])
async def test_music_recovery_connection_failure_never_installs_state(hass, fresh_notification):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url="test")
    state = replace(
        coordinator.capture_effect_control_state(),
        mode="music",
        is_on=True,
        music_mode="rhythm",
        music_sensitivity=50,
        music_parameters={},
    )
    before = coordinator.capture_effect_control_state()
    fields = dict(coordinator._field_revisions)
    domains = dict(coordinator._domain_revisions)
    snapshot = coordinator._pre_mode_snapshot

    async def connect():
        nonlocal before, fields, domains
        assert coordinator.capture_effect_control_state() == before
        if fresh_notification:
            _notify(coordinator, H("aa0513035801"))
            assert (coordinator.music_mode, coordinator.music_sensitivity, coordinator.music_calm) == (
                "rhythm",
                88,
                True,
            )
            before = coordinator.capture_effect_control_state()
            fields = dict(coordinator._field_revisions)
            domains = dict(coordinator._domain_revisions)
        raise BleakError("connection unavailable")

    with _music_transport(coordinator) as physical:
        coordinator._ensure_connected.side_effect = connect
        with pytest.raises(BleakError, match="connection unavailable"):
            await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
        assert coordinator._ensure_connected.await_count == 3
        physical.assert_not_awaited()
        coordinator.refresh_state.assert_not_awaited()
    assert coordinator.capture_effect_control_state() == before
    assert coordinator._field_revisions == fields
    assert coordinator._domain_revisions == domains
    assert coordinator._pre_mode_snapshot is snapshot
    assert coordinator.control_write_attempts == 0
    assert coordinator._expected_state == {}


@pytest.mark.parametrize("failed_index", range(5), ids=["power", "a3-first", "a3-middle", "a3-final", "selector"])
async def test_music_apply_partial_failure_installs_only_attempted_packet_state(hass, failed_index):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url="test")
    coordinator.rgb_color = (10, 20, 30)
    coordinator.music_mode = "rhythm"
    coordinator.music_sensitivity = 20
    coordinator.music_calm = True
    coordinator.music_color = (1, 2, 3)
    coordinator.video_mode = "movie"
    coordinator.effect = "retained"
    coordinator.diy_code = 7
    coordinator.music_hopping_brightness = 99
    before = coordinator.capture_effect_control_state()
    before_hopping_brightness = coordinator.music_hopping_brightness
    snapshot = coordinator._pre_mode_snapshot
    compiled = compile_music_profile(
        LibraryItem.new("Hopping", MusicProfile("H617A", "hopping", 50, parameters={"relative_brightness": 0})),
        "H617A",
    )
    packets = prepare_music_request("H617A", "hopping", 50, None, False, compiled.parameters)
    assert len(packets) == 5
    attempted_state = {"is_on": True}
    if failed_index == 4:
        attempted_state.update(
            music_mode="hopping",
            music_sensitivity=50,
            video_mode="off",
            effect=None,
            diy_code=None,
        )
    if failed_index >= 3:
        attempted_state["music_hopping_brightness"] = 0

    async def transmit(uuid, packet, *, response):
        assert uuid == WRITE_UUID and response is False
        if packet == packets[failed_index]:
            # The physical write may reach the device even when its await fails.
            assert all(getattr(coordinator, key) == value for key, value in attempted_state.items())
            raise BleakError("write failed")

    with _music_transport(coordinator) as physical:
        physical.side_effect = transmit
        with pytest.raises(BleakError, match="write failed"):
            await async_apply_compiled_profile(coordinator, compiled)
        attempts = 3 if failed_index == 0 else 1
        assert [call.args[1] for call in physical.await_args_list] == list(packets[: failed_index + 1]) * attempts
    for key in (
        "is_on",
        "music_mode",
        "music_sensitivity",
        "music_calm",
        "music_color",
        "video_mode",
        "effect",
        "diy_code",
        "music_hopping_brightness",
        "music_separation_point",
        "brightness_pct",
        "rgb_color",
    ):
        previous = before_hopping_brightness if key == "music_hopping_brightness" else getattr(before, key)
        assert getattr(coordinator, key) == attempted_state.get(key, previous), key
    assert coordinator.control_write_attempts == (failed_index + 1) * attempts
    assert coordinator._field_revisions == coordinator._domain_revisions == {}
    assert coordinator._pre_mode_snapshot is snapshot
    assert "music_hopping_brightness" not in coordinator._expected_state


@pytest.mark.parametrize("operation", ["apply", "recovery"])
async def test_music_notification_during_write_survives_return(hass, operation):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url="test")
    compiled = compile_music_profile(LibraryItem.new("Music", MusicProfile("H617A", "rhythm", 50)), "H617A")
    packets = prepare_music_request("H617A", "rhythm", 50, None, False, compiled.parameters)
    state = replace(
        coordinator.capture_effect_control_state(),
        mode="music",
        is_on=True,
        music_mode="rhythm",
        music_sensitivity=50,
        music_parameters=dict(compiled.parameters),
    )
    fields, domains = {}, {}

    async def transmit(_uuid, packet, *, response):
        nonlocal fields, domains
        if packet == packets[1]:
            assert coordinator.music_mode == "rhythm"
            # A reply after the stale-reply window is fresh, even before the write await returns.
            coordinator._expected_state = {key: (value, 0) for key, (value, _) in coordinator._expected_state.items()}
            await asyncio.sleep(0)
            _notify(coordinator, H("aa0513035801"))
            fields = dict(coordinator._field_revisions)
            domains = dict(coordinator._domain_revisions)

    with _music_transport(coordinator) as physical:
        physical.side_effect = transmit
        if operation == "apply":
            await async_apply_compiled_profile(coordinator, compiled)
        else:
            assert not await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
    assert (coordinator.music_mode, coordinator.music_sensitivity, coordinator.music_calm) == ("rhythm", 88, True)
    assert fields["music_mode"] == fields["music_sensitivity"] == 1
    assert coordinator._field_revisions == fields
    assert coordinator._domain_revisions == domains


@pytest.mark.parametrize("fail_at", [None, "power", "selector"])
async def test_music_static_intent_precedes_power_but_is_published_at_selector(hass, fail_at, virtual_clock):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url="test")
    coordinator.is_on = True
    coordinator.color_mode = ParsedMode.COLOUR
    coordinator.rgb_color = (1, 2, 3)
    coordinator._notification_token = object()
    coordinator._notify_started_monotonic = virtual_clock.virtual_time()
    _notify(coordinator, H("aa0101"))
    _notify(coordinator, H("aa0464"))
    _notify(coordinator, H("aa051500"))
    original = [(1, 2, 3)] * 14 + [(4, 5, 6)]
    brightness = [30] * 14 + [70]
    for offset in range(0, 15, 3):
        body = [offset // 3 + 1]
        for index in range(offset, offset + 3):
            body.extend([brightness[index], *original[index]])
        _notify(coordinator, bytes([0xAA, 0xA5, *body]))
    snapshot = coordinator._pre_mode_snapshot
    compiled = compile_music_profile(LibraryItem.new("Music", MusicProfile("H617A", "separation", 50)), "H617A")
    packets = prepare_music_request("H617A", "separation", 50, None, False, compiled.parameters)

    async def transmit(_uuid, packet, *, response):
        if packet == packets[0]:
            assert coordinator._pre_mode_snapshot is snapshot
            if fail_at == "power":
                raise RuntimeError("power failed")
            for group in range(1, 6):
                _notify(coordinator, bytes([0xAA, 0xA5, group, *([100, 10, 20, 30] * 3)]))
            assert coordinator.rgb_color == (10, 20, 30)
        if packet == packets[-1]:
            assert coordinator._pre_mode_snapshot.rgb_color == (1, 2, 3)
            assert coordinator._pre_mode_snapshot.segment_colors == tuple(original)
            assert coordinator._pre_mode_snapshot.segment_brightness == tuple(brightness)
            assert coordinator.music_mode == "separation"
            if fail_at == "selector":
                raise RuntimeError("selector failed")

    with _music_transport(coordinator) as physical:
        physical.side_effect = transmit
        if fail_at:
            with pytest.raises(RuntimeError, match=f"{fail_at} failed"):
                await async_apply_compiled_profile(coordinator, compiled)
        else:
            await async_apply_compiled_profile(coordinator, compiled)
    if fail_at == "power":
        assert coordinator._pre_mode_snapshot is snapshot
    else:
        assert coordinator._pre_mode_snapshot.mode == "colour"
        assert coordinator._pre_mode_snapshot.rgb_color == (1, 2, 3)
        assert coordinator.rgb_color == (10, 20, 30)


async def test_music_preview_guard_failure_does_not_install_selector_state(hass):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url="test")
    compiled = compile_music_profile(LibraryItem.new("Music", MusicProfile("H617A", "separation", 50)), "H617A")
    packets = prepare_music_request("H617A", "separation", 50, None, False, compiled.parameters)
    before = coordinator.capture_effect_control_state()
    snapshot = coordinator._pre_mode_snapshot

    async def writer(packet, *, state_values=None, write_guard=None, expected_values=None, on_write=None):
        def check():
            if state_values and "music_mode" in state_values:
                raise ValueError("preview guard rejected selector")
            if write_guard is not None:
                write_guard()

        await coordinator.async_preview_write(packet, before_write=check, state_values=state_values, on_write=on_write)

    with _music_transport(coordinator) as physical:
        with pytest.raises(ValueError, match="preview guard rejected selector"):
            await async_apply_compiled_profile(coordinator, compiled, writer=writer)
        assert [call.args[1] for call in physical.await_args_list] == list(packets[:-1])
        coordinator._ensure_connected.assert_not_awaited()
    assert coordinator.capture_effect_control_state() == replace(before, is_on=True, mode="colour")
    assert coordinator._pre_mode_snapshot is snapshot
    assert coordinator.control_write_attempts == len(packets) - 1
    assert coordinator.music_body is None
    assert set(coordinator._expected_state) == {"is_on"}
    assert coordinator._field_revisions == coordinator._domain_revisions == {}


@pytest.mark.parametrize("phase", ["connect", "write"])
async def test_music_recovery_cancellation_respects_physical_boundary(hass, phase):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url="test")
    state = replace(
        coordinator.capture_effect_control_state(),
        mode="music",
        is_on=True,
        music_mode="rhythm",
        music_sensitivity=50,
        music_parameters={},
    )
    before = coordinator.capture_effect_control_state()
    reached = asyncio.Event()

    async def suspend(*_args, **_kwargs):
        reached.set()
        await asyncio.Event().wait()

    with _music_transport(coordinator) as physical:
        if phase == "connect":
            coordinator._ensure_connected.side_effect = suspend
        else:
            physical.side_effect = suspend
        task = asyncio.create_task(coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None))
        try:
            await asyncio.wait_for(reached.wait(), timeout=5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        assert physical.await_count == (phase == "write")
        coordinator.refresh_state.assert_not_awaited()
    # Recovery restores master brightness before its power/music sequence.
    expected = before
    current = coordinator.capture_effect_control_state()
    if phase == "write":
        assert replace(current, brightness_pct_known=expected.brightness_pct_known) == expected
        assert coordinator._brightness_pct_evidence is BrightnessEvidence.UNKNOWN
        assert current.brightness_pct_known is False
    else:
        assert current == expected
    assert coordinator.control_write_attempts == (phase == "write")
    assert coordinator._field_revisions == coordinator._domain_revisions == {}
    assert not coordinator._lock.locked() and not coordinator._control_arbiter.locked()


@pytest.mark.parametrize("operation", ["apply", "recovery"])
async def test_music_shutdown_no_write_does_not_install_state(hass, operation):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url="test")
    compiled = compile_music_profile(LibraryItem.new("Music", MusicProfile("H617A", "separation", 50)), "H617A")
    before = coordinator.capture_effect_control_state()
    snapshot = coordinator._pre_mode_snapshot
    with _music_transport(coordinator) as physical, patch.object(hass, "state", CoreState.stopping):
        with pytest.raises(RuntimeError, match="Home Assistant is stopping"):
            if operation == "apply":
                await async_apply_compiled_profile(coordinator, compiled)
            else:
                state = replace(before, mode="music", is_on=True, music_mode="rhythm", music_parameters={})
                await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
        physical.assert_not_awaited()
        coordinator._ensure_connected.assert_not_awaited()
    assert coordinator.capture_effect_control_state() == before
    assert coordinator._pre_mode_snapshot is snapshot
    assert coordinator.control_write_attempts == 0
    assert coordinator._expected_state == coordinator._field_revisions == coordinator._domain_revisions == {}


@pytest.mark.parametrize("model", ["H617A", "H617E"])
def test_music_parameter_templates_reproduce_evidence_bodies(model) -> None:
    settings = [
        ({}, False),
        ({}, True),
        ({}, True),
        ({"point": 5}, False),
        ({"relative_brightness": 0}, False),
        ({}, False),
        ({"direction": "two_way"}, False),
        ({"segment_count": 7, "speed": 50}, False),
    ]
    for ((mode, _), body), (parameters, calm) in zip(_EVIDENCE_BODIES.items(), settings, strict=True):
        # Synthetic physical geometry reproduces these historical presets; logical segments are not IC evidence.
        assert _assemble(
            build_music_params(mode, parameters, profile=replace(get_profile(model), physical_ic_count=15), calm=calm)
        ) == H(body)


_H6076 = device_profile("H6076", 1, 1, firmware="1.04.05")
_H6076_PALETTE = "ff0000ff7f00ffff0000ff000000ff00ffff8b00ff"


def _h6076_selector(fields: str) -> bytes:
    frame = H(fields).ljust(19, b"\x00")
    return frame + bytes((xor_checksum(frame),))


def test_h6076_torch_uploads_the_reporters_frames_before_its_selector() -> None:
    # The Torch effect at full sensitivity.
    frames = (
        H("a3000102415007ff0000ff7f00ffff0000ff0036"),
        H("a3ff0000ff00ffff8b00ff0000000000000000d7"),
    )
    assert prepare_music_request("H6076", "torch", 99, None, False, {}, profile=_H6076) == (
        build_power(True, "H6076"),
        *frames,
        _h6076_selector("33050f506300"),
    )


def test_music_grammar_selects_h6076_codec_for_a_synthetic_exact_model(monkeypatch) -> None:
    model = "TEST-H6076-MUSIC"
    profile = replace(_H6076, name="Synthetic H6076 music", music_modes=("torch",))
    monkeypatch.setitem(MODEL_PROFILES, model, profile)

    packets = prepare_music_request(model, "torch", 99, None, False, {}, profile=profile)
    expected = prepare_music_request("H6076", "torch", 99, None, False, {}, profile=_H6076)
    compiled = compile_music_profile(
        LibraryItem.new("Torch", MusicProfile(model, "torch", 99, None, None, {})),
        model,
        profile=profile,
    )

    assert packets[1:] == expected[1:]
    assert compiled.packets == packets


@pytest.mark.parametrize(
    ("mode", "code", "tail"),
    [
        ("skittles", "4d", ""),
        ("candy_crush", "4e", ""),
        ("fusion", "4f", ""),
        ("torch", "50", ""),
        ("shiny", "51", ""),
        ("separation", "32", "020061"),
    ],
)
def test_h6076_companions_carry_the_default_palette_and_only_separation_has_a_tail(mode, code, tail) -> None:
    *upload, selector = prepare_music_request("H6076", mode, 50, None, False, {}, profile=_H6076)[1:]
    body = H("010241" + code + "07" + _H6076_PALETTE + tail).ljust(34, b"\x00")
    assert _assemble(upload) == body
    assert selector == _h6076_selector(f"33050f{code}3200")


def test_h6076_geometry_policy_survives_a_different_wire_layout_name() -> None:
    separation = music_variant(_H6076, 0x32)
    assert separation is not None
    profile = replace(
        _H6076,
        physical_ic_count=30,
        music_variants=(replace(separation, layout="synthetic_companion"),),
    )
    resolved = music_variant(profile, 0x32)
    assert resolved is not None
    assert resolved.gradient_companions == (99, 98)


@pytest.mark.parametrize(
    ("mode", "colour", "calm", "fields"),
    [
        ("energetic", (255, 0, 0), False, "33050f006301ff0000"),
        ("energetic", None, False, "33050f0063" + "00"),
        ("hopping", (1, 2, 3), False, "33050f026301010203"),
        ("beat", None, False, "33050f066300"),
        ("spray", None, False, "33050f076300"),
        ("bounce", None, False, "33050f086300"),
        ("rhythm", None, False, "33050f04630100"),
        ("rhythm", None, True, "33050f04630000"),
        ("rhythm", (255, 0, 0), True, "33050f046300" + "01ff0000"),
    ],
)
def test_h6076_legacy_effects_carry_their_parameters_in_the_selector(mode, colour, calm, fields) -> None:
    assert prepare_music_request("H6076", mode, 99, colour, calm, {}, profile=_H6076) == (
        build_power(True, "H6076"),
        _h6076_selector(fields),
    )


def test_h6076_rejects_what_the_selector_cannot_carry() -> None:
    for mode in ("torch", "separation"):
        with pytest.raises(ValueError, match="fixed music colour"):
            prepare_music_request("H6076", mode, 99, (1, 2, 3), False, {}, profile=_H6076)
        with pytest.raises(ValueError, match="style"):
            prepare_music_request("H6076", mode, 99, None, True, {}, profile=_H6076)
    with pytest.raises(ValueError, match="style"):
        prepare_music_request("H6076", "bounce", 99, None, True, {}, profile=_H6076)
    with pytest.raises(ValueError, match="sensitivity"):
        prepare_music_request("H6076", "bounce", 100, None, False, {}, profile=_H6076)
    with pytest.raises(ValueError, match="does not support music mode"):
        prepare_music_request("H6076", "bloom", 99, None, False, {}, profile=_H6076)
    with pytest.raises(ValueError, match="palette count is outside music variant bounds"):
        prepare_music_request("H6076", "skittles", 99, None, False, {}, profile=_H6076, palette=((1, 2, 3),))
    with pytest.raises(ValueError, match="fixed music colour"):
        prepare_music_request(
            "H6076", "energetic", 99, (1, 2, 3), False, {}, profile=device_profile("H6076", None, None)
        )
    *eight_colour_upload, _ = prepare_music_request(
        "H6076", "torch", 99, None, False, {}, profile=_H6076, palette=((1, 2, 3),) * 8
    )[1:]
    assert len(eight_colour_upload) == 2


def test_h6076_studio_native_music_follows_the_effective_profile() -> None:
    catalogue = MODEL_EFFECT_CATALOGUES["H6076"]
    settings = cast(dict[str, dict[str, Any]], catalogue.to_dict(profile=_H6076)["music_settings"])
    assert [mode.id for mode in catalogue.music_modes] == list(MODEL_PROFILES["H6076"].music_modes)
    assert {mode for mode, setting in settings.items() if setting["style"]} == {"rhythm"}
    assert {mode for mode, setting in settings.items() if setting["colour"]} == {
        "energetic",
        "rhythm",
        "bounce",
        "hopping",
        "beat",
        "spray",
    }
    assert all(setting["available"] for setting in settings.values())
    assert set(settings["separation"]["parameters"]) == {"point", "gradient"}
    assert all(not setting["parameters"] for mode, setting in settings.items() if mode != "separation")
    legacy_view = catalogue.to_dict(profile=device_profile("H6076", None, None))
    assert [mode["id"] for mode in cast(list[dict[str, Any]], legacy_view["music_modes"])] == [
        "energetic",
        "rhythm",
        "bounce",
        "hopping",
        "beat",
        "spray",
    ]
    assert not cast(dict[str, dict[str, Any]], legacy_view["music_settings"])["energetic"]["colour"]

    item = LibraryItem.new("Torch", MusicProfile("H6076", "torch", 99, None, None, {}))
    assert compatibility(item, "H6076", profile=_H6076).state is CompatibilityState.COMPATIBLE
    assert compatibility(item, "H6076", profile=device_profile("H6076", None, None)).state is (
        CompatibilityState.INCOMPATIBLE
    )
    assert compile_music_profile(item, "H6076", profile=_H6076).packets[-1] == _h6076_selector("33050f506300")


def test_h6076_companion_state_is_retained_for_recovery_but_selector_state_omits_style_and_colour() -> None:
    writes = prepare_music_profile_writes("H6076", "separation", 99, None, False, {}, profile=_H6076)
    *_, (selector, selector_state) = writes
    assert selector == _h6076_selector("33050f326300")
    assert selector_state["music_mode"] == "separation"
    assert "music_calm" not in selector_state and "music_color" not in selector_state
    assert writes.body is not None and writes.body[0] == "separation"


def test_music_parameter_overlay_changes_only_named_offsets() -> None:
    base = _assemble(build_music_params(0x31, {}, profile=get_profile("H617A")))
    changed = _assemble(build_music_params(0x31, {}, profile=get_profile("H617A"), calm=True))
    assert [index for index, values in enumerate(zip(base, changed, strict=True)) if values[0] != values[1]] == [20, 21]


def test_music_palette_count_guards_downstream_offsets() -> None:
    with pytest.raises(ValueError, match="palette count"):
        build_music_params(0x32, {}, palette=[(1, 2, 3)] * 9, profile=get_profile("H617A"))
    assembled = _assemble(build_music_params(0x32, {}, palette=[(1, 2, 3)] * 5, profile=get_profile("H617A")))
    assert assembled[5:20] == bytes([1, 2, 3] * 5)
    assert assembled[20] == 1


@pytest.fixture
def alternative(monkeypatch):
    # Synthetic software fixture only. Known KSY, two palette entries instead of five,
    # independent bounds/defaults and companion value; not device qualification.
    variant = MusicVariant(
        0x32,
        "TEST ONLY; no hardware qualification",
        "music_body",
        bytes.fromhex("320201020304050608007a00000000000000000000000000000000000000"),
        (
            MusicParamSpec("music_separation_point", "point", "point", "number", 8, 6, 12),
            MusicParamSpec("music_separation_gradient", "gradient", "gradient", "switch", False),
        ),
    )
    profile = ModelProfile(
        "Synthetic music",
        command_grammar="H617A",
        music_modes=("separation",),
        music_variants=(variant,),
        segment_count=15,
    )
    monkeypatch.setitem(MODEL_PROFILES, "TEST-MUSIC", profile)
    return profile


async def test_variant_encoding_application_and_restoration(hass, alternative):
    catalogue = replace(
        MODEL_EFFECT_CATALOGUES["H617A"], sku="TEST-MUSIC", music_modes=(NativeModeOption("separation", "Separation"),)
    )
    settings = catalogue.to_dict()["music_settings"]["separation"]
    assert settings["palette_size"] == 2
    assert settings["parameters"]["point"] == {"kind": "number", "default": 8, "min": 6, "max": 12, "options": []}
    original = build_music_params(0x32, {}, profile=get_profile("H617A"))
    item = LibraryItem.new("Synthetic", MusicProfile("TEST-MUSIC", "separation", 50))
    compiled = compile_music_profile(item, "TEST-MUSIC")
    assert compiled.parameters == {"point": 8, "gradient": False}
    packets = prepare_music_request("TEST-MUSIC", "separation", 50, None, False, compiled.parameters)
    body = MusicBody.from_bytes(_assemble(list(packets[2:])))
    body._read()
    assert body.num_palette == 2 and body.tail.point == 8 and body.tail.speed == 0x7A
    assert _assemble(list(packets[2:]))[11:14] == bytes([8, 0, 0x7A])
    with pytest.raises(ValueError, match="6 to 12"):
        build_music_params(0x32, {"point": 1}, profile=alternative)
    with pytest.raises(ValueError, match="1 to 5"):
        build_music_params(0x32, {"point": 8}, profile=get_profile("H617A"))
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "TEST-MUSIC", configuration_url="test")
    assert coordinator.music_separation_point == 8
    with _music_transport(coordinator) as send:
        await async_apply_compiled_profile(coordinator, compiled)
        assert [call.args[1] for call in send.await_args_list] == list(packets)
        state = PriorControlState.from_dict(coordinator.capture_effect_control_state().to_dict())
        omitted = state.to_dict()
        assert "music_separation_point" not in omitted
        assert PriorControlState.from_dict(omitted).music_parameters == {"point": 8, "gradient": False}
        del omitted["music_parameters"]
        assert PriorControlState.from_dict(omitted).music_separation_point == 8
        del omitted["music_model"]
        del omitted["music_body"]
        assert PriorControlState.from_dict(omitted).music_separation_point == 1
        coordinator.music_separation_point = 12
        send.reset_mock()
        assert not await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
        assert [call.args[1] for call in send.await_args_list] == [
            build_brightness(state.brightness_pct, coordinator.model),
            *packets,
        ]
        assert coordinator.music_separation_point == 8
    assert compiled_observation(compiled) == (None, ObservationConfidence.UNKNOWN)
    assert build_music_params(0x32, {}, profile=get_profile("H617A")) == original


async def test_invalid_recovery_fails_before_any_write(hass, alternative):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "TEST-MUSIC", configuration_url="test")
    state = PriorControlState(
        mode="music",
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        music_mode="separation",
        music_sensitivity=50,
        music_separation_point=1,
    )
    with _music_transport(coordinator) as send:
        # Missing complete body fails closed before any legacy/default reconstruction.
        assert not await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
        send.assert_not_awaited()


async def test_restored_parameters_are_not_device_observations(hass):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url="test")
    compiled = compile_music_profile(
        LibraryItem.new("Music", MusicProfile("H617A", "separation", 50, parameters={"point": 4})), "H617A"
    )
    with _music_transport(coordinator):
        await async_apply_compiled_profile(coordinator, compiled)
        state = coordinator.capture_effect_control_state()
        coordinator.music_separation_point = 1
        assert not await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
    assert compiled_observation(compiled) == (
        {"is_on": True, "music_mode": "separation"},
        ObservationConfidence.MODE_MATCH,
    )
    assert coordinator.music_separation_point == 4
    assert coordinator._field_revisions == coordinator._domain_revisions == {}


@pytest.mark.parametrize("unknown", ["hardware", "layout"])
async def test_unknown_semantics_never_write_or_install_state(hass, alternative, monkeypatch, unknown):
    variant = replace(
        alternative.music_variants[0],
        **({"requires_physical_ic_count": True} if unknown == "hardware" else {"layout": "unknown"}),
    )
    profile = replace(alternative, music_variants=(variant,))
    monkeypatch.setitem(MODEL_PROFILES, "TEST-MUSIC", profile)
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "TEST-MUSIC", configuration_url="test")
    with _music_transport(coordinator) as send:
        before = coordinator.capture_effect_control_state()
        with pytest.raises(ValueError):
            prepare_music_profile_writes(
                "TEST-MUSIC", mode="separation", sensitivity=40, colour=None, calm=False, parameters={"point": 8}
            )
        assert coordinator.capture_effect_control_state() == before
        send.assert_not_awaited()
        # Native mode selection needs no unknown parameter layout or physical count.
        await coordinator.async_select_music_slug("separation", include_parameters=False)
        assert send.await_count == 2
    if unknown == "hardware":
        assert profile.segment_count == 15 and profile.physical_ic_count is None
        compiled = compile_music_profile(
            LibraryItem.new("Selector", MusicProfile("TEST-MUSIC", "separation", 50)), "TEST-MUSIC"
        )
        assert compiled.parameters == {} and compiled.progress_total == 1
        known = replace(profile, physical_ic_count=20)
        assert build_music_params(0x32, {}, profile=known)


@pytest.mark.parametrize("parameters", [{"point": True}, {"gradient": 1}, {"point": 6}, {"unknown": 1}])
def test_parameter_validation_does_not_coerce(parameters):
    with pytest.raises(ValueError):
        build_music_params(0x32, parameters, profile=get_profile("H617A"))


@pytest.mark.parametrize("sensitivity,calm", [(True, False), (50, 1), (100, False)])
def test_selector_validation_does_not_coerce(sensitivity, calm):
    with pytest.raises(ValueError):
        prepare_music_request("H617A", "rhythm", sensitivity, None, calm, {})


def test_h7020_selector_parameter_uses_shared_compilation_without_upload(monkeypatch):
    profile = ModelProfile(
        "Synthetic H7020 music",
        command_grammar="H7020",
        music_modes=("rhythm", "spectrum", "energetic", "rolling"),
        music_variants=H7020_MUSIC_VARIANTS,
        supports_music_color=True,
    )
    monkeypatch.setitem(MODEL_PROFILES, "TEST-H7020", profile)
    selectors = []
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.music_commands.build_power", lambda *_args, **_kwargs: b"power"
    )

    def selector(*_args, **kwargs):
        selectors.append(kwargs.get("selector_parameters", {}))
        return b"selector"

    monkeypatch.setattr("custom_components.ha_govee_led_ble.music_commands.build_music_mode", selector)

    writes = prepare_music_profile_writes("TEST-H7020", "rhythm", 99, None, False, {}, profile=profile)
    assert [packet for packet, _ in writes] == [b"power", b"selector"]
    assert selectors[-1] == {"rhythm_response": 1}
    assert writes[-1][1]["music_rhythm_response"] == "soft"

    prepare_music_request(
        "TEST-H7020",
        "rhythm",
        0,
        (1, 2, 3),
        False,
        {"response": "dynamic"},
        profile=profile,
    )
    assert selectors[-1] == {"rhythm_response": 0}

    with pytest.raises(ValueError, match="does not support parameter response"):
        prepare_music_request(
            "TEST-H7020",
            "spectrum",
            50,
            None,
            False,
            {"response": "soft"},
            profile=profile,
        )
    with pytest.raises(ValueError, match="dynamic, soft"):
        prepare_music_request(
            "TEST-H7020",
            "rhythm",
            50,
            None,
            False,
            {"response": "calm"},
            profile=profile,
        )


def test_h7020_response_capture_is_authored_only():
    profile = ModelProfile(
        "Synthetic H7020 music",
        command_grammar="H7020",
        music_modes=("rhythm", "spectrum", "energetic", "rolling"),
        music_variants=H7020_MUSIC_VARIANTS,
    )
    observed = SimpleNamespace(unknown_selector_parameter=0)
    assert capture_music_parameters(observed, profile, "rhythm") == {}
    observed.music_rhythm_response = "dynamic"
    assert capture_music_parameters(observed, profile, "rhythm") == {"response": "dynamic"}
    assert capture_music_parameters(observed, profile, "spectrum") == {}


@pytest.mark.parametrize(
    ("parameters", "response", "colour"),
    [
        ({}, 1, None),
        ({"response": "dynamic"}, 0, (1, 2, 3)),
    ],
)
async def test_h7020_compiler_writes_exact_selector_and_retains_response(hass, parameters, response, colour):
    compiled = compile_music_profile(
        LibraryItem.new(
            "H7020 music",
            MusicProfile("H7020", "rhythm", 99, colour=colour, parameters=parameters),
        ),
        "H7020",
    )
    expected_response = "soft" if response else "dynamic"
    assert compiled.parameters == {"response": expected_response}
    coordinator = _h7020_coordinator(hass)
    with _music_transport(coordinator) as physical:
        await async_apply_compiled_profile(coordinator, compiled)
    packets = [call.args[1] for call in physical.await_args_list]
    assert packets == [
        build_power(True, "H7020"),
        _h7020_music_selector(3, 99, response, colour),
    ]
    assert coordinator.music_rhythm_response == expected_response
    assert coordinator.capture_effect_control_state().music_parameters == {"response": expected_response}


async def test_h7020_unknown_response_blocks_recovery_but_not_direct_selection(hass):
    coordinator = _h7020_coordinator(hass)
    _notify(coordinator, H("aa0101"))
    _notify(coordinator, H("aa0513036300"))
    state = coordinator.capture_effect_control_state()
    assert state.music_mode == "rhythm" and state.music_parameters == {}
    assert coordinator.music_rhythm_response is None

    with _music_transport(coordinator) as physical:
        assert not await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
        physical.assert_not_awaited()
        await coordinator.async_select_music_slug("rhythm")
    assert [call.args[1] for call in physical.await_args_list] == [
        build_power(True, "H7020"),
        _h7020_music_selector(3, 99, 1),
    ]
    assert coordinator.music_rhythm_response == "soft"


async def test_h7020_authored_response_restores_and_selector_notifications_do_not_replace_it(hass):
    coordinator = _h7020_coordinator(hass)
    compiled = compile_music_profile(
        LibraryItem.new(
            "Dynamic Rhythm",
            MusicProfile("H7020", "rhythm", 42, parameters={"response": "dynamic"}),
        ),
        "H7020",
    )
    with _music_transport(coordinator) as physical:
        await async_apply_compiled_profile(coordinator, compiled)
        state = PriorControlState.from_dict(coordinator.capture_effect_control_state().to_dict())
        assert state.music_parameters == {"response": "dynamic"}

        coordinator._expected_state.clear()
        _notify(coordinator, H("aa0513042a0100"))
        assert coordinator.music_mode == "spectrum"
        assert coordinator.music_rhythm_response == "dynamic"
        _notify(coordinator, H("aa0513032a00"))
        assert coordinator.music_mode == "rhythm"
        assert coordinator.music_rhythm_response == "dynamic"

        coordinator.music_rhythm_response = "soft"
        physical.reset_mock()
        assert not await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
    assert physical.await_args_list[-1].args[1] == _h7020_music_selector(3, 42, 0)
    assert coordinator.music_rhythm_response == "dynamic"
    assert coordinator.capture_effect_control_state().music_parameters == {"response": "dynamic"}


async def test_new_fountain_parameter_survives_application_capture_and_recovery(hass, monkeypatch):
    fountain = music_variant(get_profile("H617A"), 0x35)
    assert fountain is not None
    variant = replace(
        fountain,
        evidence="TEST ONLY Fountain speed; no new hardware qualification",
        palette_bounds=None,
        parameters=(
            replace(fountain.parameters[0], requires_physical_ic_count=False),
            MusicParamSpec("music_fountain_speed", "speed", "speed", "number", 80, 16, 80),
        ),
    )
    profile = ModelProfile(
        "Synthetic Fountain", command_grammar="H617A", music_modes=("fountain",), music_variants=(variant,)
    )
    monkeypatch.setitem(MODEL_PROFILES, "TEST-FOUNTAIN", profile)
    catalogue = replace(
        MODEL_EFFECT_CATALOGUES["H617A"], sku="TEST-FOUNTAIN", music_modes=(NativeModeOption("fountain", "Fountain"),)
    )
    assert catalogue.to_dict()["music_settings"]["fountain"]["parameters"]["speed"] == {
        "kind": "number",
        "default": 80,
        "min": 16,
        "max": 80,
        "options": [],
    }
    compiled = compile_music_profile(
        LibraryItem.new(
            "Fountain", MusicProfile("TEST-FOUNTAIN", "fountain", 50, parameters={"speed": 16, "direction": "two_way"})
        ),
        "TEST-FOUNTAIN",
    )
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "TEST-FOUNTAIN", configuration_url="test")
    with _music_transport(coordinator) as send:
        await async_apply_compiled_profile(coordinator, compiled)
        packets = [call.args[1] for call in send.await_args_list]
        body = MusicBody.from_bytes(_assemble(packets[2:]))
        body._read()
        assert body.tail.speed == 16 and body.tail.piece_num == 3
        raw = coordinator.capture_effect_control_state().to_dict()
        assert raw["music_parameters"] == {"speed": 16, "direction": "two_way"}
        # The mapping is authoritative even if the retained legacy field disagrees.
        raw["music_fountain_direction"] = "clockwise"
        state = PriorControlState.from_dict(raw)
        coordinator.music_fountain_speed = 80
        coordinator.music_fountain_direction = "clockwise"
        send.reset_mock()
        assert not await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
        assert [call.args[1] for call in send.await_args_list] == [
            build_brightness(state.brightness_pct, coordinator.model),
            *packets,
        ]
        assert coordinator.music_fountain_speed == 16

        # The original body governs replay even when the scalar mapping is empty.
        empty = PriorControlState.from_dict({**raw, "music_parameters": {}})
        await coordinator.async_restore_effect_control_state(empty, overwritten_diy_code=None)
        assert coordinator.music_fountain_speed == 16
        assert coordinator.music_fountain_direction == "two_way"

        # Missing mapping still cannot change the retained original body.
        del raw["music_parameters"]
        raw["music_fountain_direction"] = "two_way"
        legacy = PriorControlState.from_dict(raw)
        assert "music_parameters" not in legacy.to_dict()
        await coordinator.async_restore_effect_control_state(legacy, overwritten_diy_code=None)
        assert coordinator.music_fountain_direction == "two_way"
        assert coordinator.music_fountain_speed == 16
        for invalid in ({"speed": True}, {"speed": 15}, {"unknown": 16}):
            send.reset_mock()
            assert not await coordinator.async_restore_effect_control_state(
                replace(state, music_parameters=invalid), overwritten_diy_code=None
            )
            assert coordinator.music_fountain_speed == 16
            assert coordinator.music_body == state.music_body

    fallback = SimpleNamespace(
        model="TEST-FOUNTAIN",
        profile=profile,
        music_mode="fountain",
        music_fountain_speed=16,
        music_fountain_direction="two_way",
        diy_code=None,
    )
    engine = EffectDeploymentEngine(EffectDeploymentRepository(InMemoryVersionedDocumentStore()))
    captured = engine._capture_prior_state(fallback, config_entry_id="test")
    assert captured.music_parameters == {"speed": 16, "direction": "two_way"}
    assert (
        "speed"
        not in compile_music_profile(
            LibraryItem.new("Legacy", MusicProfile("H617A", "fountain", 50)),
            "H617A",
        ).parameters
    )


@pytest.mark.parametrize("parameters", [None, [], {"speed": []}, {"speed": 1.5}, {"": 16}])
def test_music_recovery_mapping_rejects_malformed_persisted_data(parameters):
    raw = PriorControlState(mode="music", is_on=True, brightness_pct=50, rgb_color=(1, 2, 3)).to_dict()
    with pytest.raises(EffectStorageError):
        PriorControlState.from_dict({**raw, "music_parameters": parameters})


@pytest.mark.parametrize("next_mode", ["off", "rhythm"])
async def test_alternate_fountain_direction_survives_capture_and_recovery(hass, monkeypatch, next_mode):
    fountain = music_variant(get_profile("H617A"), 0x35)
    assert fountain is not None
    variant = replace(
        fountain,
        evidence="TEST ONLY alternate Fountain direction; no hardware qualification",
        palette_bounds=None,
        parameters=(
            replace(
                fountain.parameters[0], default="alternate", options=("alternate",), requires_physical_ic_count=False
            ),
        ),
        direction_values=(("alternate", 1, 3),),
    )
    profile = ModelProfile(
        "Synthetic Fountain",
        command_grammar="H617A",
        music_modes=("fountain", "rhythm"),
        music_variants=(variant,),
        supports_rgb=True,
        whole_device_mask_override=0x7FFF,
    )
    monkeypatch.setitem(MODEL_PROFILES, "TEST-FOUNTAIN", profile)
    compiled = compile_music_profile(
        LibraryItem.new("Fountain", MusicProfile("TEST-FOUNTAIN", "fountain", 50)), "TEST-FOUNTAIN"
    )
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "TEST-FOUNTAIN", configuration_url="test")
    coordinator.install_static_color(rgb=(1, 2, 3))
    coordinator.is_on, coordinator.color_mode = True, ParsedMode.COLOUR
    with _music_transport(coordinator) as send:
        await coordinator.send_command(build_power(True, coordinator.model))
        await coordinator.send_command(build_brightness(50, coordinator.model))
        await coordinator.send_command(build_color_rgb(1, 2, 3, coordinator.model))
        send.reset_mock()
        await async_apply_compiled_profile(coordinator, compiled)
        packets = [call.args[1] for call in send.await_args_list]
        raw = coordinator.capture_effect_control_state().to_dict()
        assert "music_fountain_direction" not in raw
        assert raw["music_parameters"] == {"direction": "alternate"}
        state = PriorControlState.from_dict(raw)
        coordinator.music_fountain_direction = "clockwise"
        send.reset_mock()
        assert not await coordinator.async_restore_effect_control_state(state, overwritten_diy_code=None)
        assert coordinator.music_fountain_direction == "alternate"
        assert [call.args[1] for call in send.await_args_list] == [
            build_brightness(state.brightness_pct, coordinator.model),
            *packets,
        ]
        body = MusicBody.from_bytes(_assemble(packets[2:]))
        body._read()
        assert (body.tail.start_point, body.tail.piece_num) == (1, 3)
        await coordinator.async_select_music_slug(next_mode)
        assert coordinator.music_fountain_direction == "alternate"
        inactive_raw = coordinator.capture_effect_control_state().to_dict()
        assert inactive_raw["music_parameters"] == {}
        inactive = PriorControlState.from_dict(inactive_raw)
        assert inactive.mode == ("colour" if next_mode == "off" else "music")
        # Recovery must restore the selected mode, not replay retained Fountain parameters.
        await async_apply_compiled_profile(coordinator, compiled)
        send.reset_mock()
        assert await coordinator.async_restore_effect_control_state(inactive, overwritten_diy_code=None) is (
            next_mode == "off"
        )
        assert coordinator.music_mode == next_mode
        assert all(call.args[1][0] != 0xA3 for call in send.await_args_list)
        assert PriorControlState.from_dict(coordinator.capture_effect_control_state().to_dict()).music_parameters == {}
        coordinator.is_on = False
        powered_off = PriorControlState.from_dict(coordinator.capture_effect_control_state().to_dict())
        assert powered_off.mode == inactive.mode and not powered_off.is_on and powered_off.music_parameters == {}
        send.reset_mock()
        assert await coordinator.async_restore_effect_control_state(powered_off, overwritten_diy_code=None) is (
            next_mode == "off"
        )
        assert send.await_args_list[-1].args[1] == build_power(False, coordinator.model)
    del raw["music_parameters"]
    raw["music_fountain_direction"] = "alternate"
    with pytest.raises(EffectStorageError, match="prior fountain direction is invalid"):
        PriorControlState.from_dict(raw)


@pytest.mark.parametrize(
    "key,value",
    [
        ("music_separation_point", "alternate"),
        ("music_hopping_brightness", 256),
        ("music_piano_key_count", True),
        ("music_daynight_segments", -1),
        ("music_daynight_speed", "slow"),
        ("music_separation_gradient", 1),
        ("music_daynight_gradient", "alternate"),
        ("music_fountain_direction", "alternate"),
    ],
)
def test_authoritative_mapping_normalises_redundant_legacy_parameters(key, value):
    state = PriorControlState(mode="music", is_on=True, brightness_pct=50, rgb_color=(1, 2, 3))
    with pytest.raises(EffectStorageError):
        replace(state, **{key: value})
    with pytest.raises(EffectStorageError):
        PriorControlState.from_dict({**state.to_dict(), key: value})
    authoritative = replace(state, music_parameters={}, **{key: value})
    assert getattr(authoritative, key) == getattr(state, key)
    assert key not in authoritative.to_dict()
    assert PriorControlState.from_dict(authoritative.to_dict()) == authoritative


@pytest.mark.parametrize("changes", [{"music_sensitivity": True}, {"music_calm": 1}, {"music_color": (256, 0, 0)}])
def test_authoritative_parameters_do_not_bypass_selector_validation(changes):
    with pytest.raises(EffectStorageError):
        PriorControlState(
            mode="music", is_on=True, brightness_pct=50, rgb_color=(1, 2, 3), music_parameters={}, **changes
        )


@pytest.mark.parametrize("style,calm_default", [(False, False), (True, True)])
async def test_native_and_compiled_music_defaults_use_variant_style(hass, monkeypatch, style, calm_default):
    bloom = music_variant(get_profile("H617A"), 0x30)
    assert bloom is not None
    variant = replace(
        bloom,
        evidence="TEST ONLY Bloom defaults",
        supports_style=style,
        calm_default=calm_default,
        style_companions=bloom.style_companions if style else None,
    )
    profile = ModelProfile(
        "Synthetic Bloom", command_grammar="H617A", music_modes=("bloom",), music_variants=(variant,)
    )
    monkeypatch.setitem(MODEL_PROFILES, "TEST-BLOOM", profile)
    compiled = compile_music_profile(LibraryItem.new("Bloom", MusicProfile("TEST-BLOOM", "bloom", 99)), "TEST-BLOOM")
    assert compiled.calm is calm_default
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "TEST-BLOOM", configuration_url="test")
    with _music_transport(coordinator) as send:
        await coordinator.async_select_music_slug("bloom")
        native = [call.args[1] for call in send.await_args_list]
        send.reset_mock()
        await async_apply_compiled_profile(coordinator, compiled)
        authored = [call.args[1] for call in send.await_args_list]
        assert native[:2] == authored[:2]
        if style:
            assert native == authored
            coordinator.music_calm = False
            send.reset_mock()
            await coordinator.async_select_music_slug("bloom")
            assert send.await_args_list[1].args[1] == native[1]
            assert [call.args[1] for call in send.await_args_list][2:] != native[2:]
    if not style:
        invalid = LibraryItem.new("Hidden style", MusicProfile("TEST-BLOOM", "bloom", 99, calm=False))
        assert compatibility(invalid, "TEST-BLOOM").state is CompatibilityState.INCOMPATIBLE


@pytest.mark.parametrize(
    "mode,calm,parameters",
    [
        ("separation", None, {"point": 6}),
        ("separation", None, {"point": True}),
        ("separation", None, {"gradient": 1}),
        ("rhythm", False, {"point": 1}),
        ("fountain", None, {"direction": "alternate"}),
        ("rolling", False, {}),
    ],
)
def test_music_eligibility_and_compilation_reject_the_same_content(mode, calm, parameters):
    item = LibraryItem.new("Retained", MusicProfile("H617A", mode, 50, calm=calm, parameters=parameters))
    result = compatibility(item, "H617A")
    assert result.state is CompatibilityState.INCOMPATIBLE
    assert compatible_saved_effects((item,), "H617A") == ()
    with pytest.raises(ValueError) as error:
        compile_music_profile(item, "H617A")
    assert result.reasons == (str(error.value),)


@pytest.mark.parametrize("problem", ["layout", "palette", "hardware", "colour"])
def test_music_target_eligibility_covers_variant_wire_and_hardware(alternative, monkeypatch, problem):
    variant = alternative.music_variants[0]
    colour = None
    parameters = {}
    if problem == "layout":
        variant = replace(variant, layout="unknown")
    elif problem == "palette":
        variant = replace(variant, template=b"\x32\xff")
    elif problem == "hardware":
        variant = replace(variant, requires_physical_ic_count=True)
        parameters = {"point": 8}
    else:
        colour = (1, 2, 3)
    monkeypatch.setitem(MODEL_PROFILES, "TEST-MUSIC", replace(alternative, music_variants=(variant,)))
    item = LibraryItem.new(
        "Retained", MusicProfile("TEST-MUSIC", "separation", 50, colour=colour, parameters=parameters)
    )
    assert compatibility(item, "TEST-MUSIC").state is CompatibilityState.INCOMPATIBLE
    with pytest.raises(ValueError):
        compile_music_profile(item, "TEST-MUSIC")
    catalogue = replace(
        MODEL_EFFECT_CATALOGUES["H617A"], sku="TEST-MUSIC", music_modes=(NativeModeOption("separation", "Separation"),)
    )
    assert catalogue.to_dict()["music_settings"]["separation"]["available"] is (problem in {"hardware", "colour"})
    if problem == "hardware":
        selector = LibraryItem.new("Selector", MusicProfile("TEST-MUSIC", "separation", 50))
        assert compatibility(selector, "TEST-MUSIC").state is CompatibilityState.COMPATIBLE
        assert compile_music_profile(selector, "TEST-MUSIC").parameters == {}
