"""H6099 video evidence and requested-only firmware gating, not owner qualification."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from bleak.exc import BleakError
from homeassistant.components.light import ColorMode

from custom_components.ha_govee_led_ble.const import MODEL_PROFILES, ReadDomain, device_profile, get_profile
from custom_components.ha_govee_led_ble.control_arbiter import BLEControlArbiter, ControlIntent, async_control_intent
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_expectations import expectations_from_packet
from custom_components.ha_govee_led_ble.coordinator_identity import InitialDeviceIdentity
from custom_components.ha_govee_led_ble.coordinator_recovery import video_restore_target_available
from custom_components.ha_govee_led_ble.coordinator_refresh import RefreshRequest
from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode, decode_status_frame, parse_color_mode
from custom_components.ha_govee_led_ble.effect_catalogue import MODEL_EFFECT_CATALOGUES
from custom_components.ha_govee_led_ble.effect_compiler import compile_video_profile
from custom_components.ha_govee_led_ble.effect_deployments import PriorControlState
from custom_components.ha_govee_led_ble.effect_domain import (
    EffectValidationError,
    LibraryItem,
    VideoProfile,
    effect_content_from_dict,
    effect_content_to_dict,
    migrate_persisted_effect_content,
)
from custom_components.ha_govee_led_ble.effect_runtime import (
    async_apply_compiled_profile,
    async_preflight_compiled_profile,
    compiled_observation,
)
from custom_components.ha_govee_led_ble.generated_protocol_adapter import (
    build_black_border,
    build_black_border_query,
    build_blank_screen,
    build_blank_screen_query,
    build_hdmi_box_light,
    build_hdmi_box_light_query,
    build_hdmi_input,
    build_hdr_contrast,
    build_hdr_contrast_query,
    build_subordinate_query,
    build_video_color_calibration,
    build_video_mode,
    build_video_saturation,
    build_video_sensitivity,
    parse_command,
    require_profile_packet,
)
from custom_components.ha_govee_led_ble.light import GoveeBLELight
from custom_components.ha_govee_led_ble.native_profile_controls import (
    ResidentVideoSelection,
    apply_active_video_mode,
    apply_black_border,
    apply_blank_screen,
    apply_hdmi_box_light,
    apply_hdmi_input,
    apply_hdr_contrast,
    apply_video_color_calibration,
    apply_video_saturation,
    apply_video_sensitivity,
    async_require_video_controls,
    prepare_video_mode,
)
from custom_components.ha_govee_led_ble.protocol_core import _STATUS_ROOTS, H6099StatusReply
from custom_components.ha_govee_led_ble.video_applicability import (
    VideoSaturationRoute,
    identity_version,
    validate_video_request,
    video_control_states,
    video_saturation_route,
)
from tests.coordinator_test_support import frame
from tests.test_effect_preview import _EffectCoordinator, _known_static_baseline


def content() -> VideoProfile:
    return VideoProfile("H6099", "movie", True, 50, False, 50, None, None, None)


def qualified_h8604(hass, *, register: bool = True) -> GoveeBLECoordinator:
    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = 2, 1
    device._resolve_device_profile()
    device.subordinate_20_version = "2.02.11" if register else "1.00.00"
    device.subordinate_21_version = "2.01.11" if register else "1.00.00"
    device._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    device._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    device._notification_token = object()
    device._notify_started_monotonic = 0.0
    device.is_on = True
    return device


def coordinator(version: str | None = None) -> SimpleNamespace:
    confirmed = {"subordinate_21_version"} if identity_version(version) is not None else set()
    profile = get_profile("H6099")

    async def ensure_connected():
        return None

    return _EffectCoordinator(
        _control_arbiter=BLEControlArbiter(),
        _lock=asyncio.Lock(),
        _confirmed_identity_fields=confirmed,
        identity_fields_confirmed=lambda fields: fields <= confirmed,
        _ensure_connected=ensure_connected,
        model="H6099",
        profile=profile,
        subordinate_21_version=version,
        is_on=True,
        video_full_screen=True,
        video_saturation=50,
        video_sound_effects=False,
        video_sound_effects_softness=50,
        blank_screen=False,
        blank_screen_detection=2,
        blank_screen_low_brightness_duration_seconds=10,
        blank_screen_same_tone_duration_seconds=120,
        _field_revisions={},
        _field_received_at={},
        _notify_started_monotonic=None,
        _authorization_generation=0,
        _blank_screen_notification_revision=0,
        _blank_screen_policy_revision=0,
        _client=None,
        _notification_token=None,
        refresh_state=AsyncMock(return_value=True),
    )


def test_identity_border_and_policy_wire(monkeypatch) -> None:
    profile = get_profile("H6099")
    assert {ReadDomain.SUBORDINATE_20, ReadDomain.SUBORDINATE_21} <= profile.read_domains
    for domain in (0x20, 0x21):
        assert build_subordinate_query(domain, "H6099") == frame(f"aa{domain:02x}")
        decoded = decode_status_frame(frame(f"aa{domain:02x}" + b"1.00.11".hex()), model="H6099")
        assert decoded is not None and decoded.generated.body.text == "1.00.11"
    assert build_black_border_query("H6099") == frame("aaa90b")
    for enabled in (False, True):
        packet = build_black_border(enabled, "H6099")
        assert packet == frame(f"33a90b01{int(enabled):02x}")
        parsed = parse_command(packet, "H6099")
        assert parsed is not None and parsed.body.payload.is_on == enabled
        decoded = decode_status_frame(frame(f"aaa90b01{int(enabled):02x}"), model="H6099")
        assert decoded is not None and decoded.generated.body.payload.is_enabled == enabled
    assert build_blank_screen(True, "H6099", 1, 300, 600) == frame("33a90a0601012c015802")
    domains = set()
    for prefix in (
        "aa0101",
        "aa042a",
        "aa0515011194",
        "aa06312e30302e3131",
        "aa0703312e30302e3030",
        "aa20312e30302e3030",
        "aa21312e30302e3131",
        "aa3002",
        "aa3201",
        "aa400032",
        "aaa90b0101",
        "aaae0104646464640000",
        "aaa50164010203640102036401020364010203",
    ):
        decoded = decode_status_frame(frame(prefix), "H6099")
        assert decoded is not None
        domains.add(decoded.domain)
    assert domains == profile.read_domains
    monkeypatch.setitem(
        MODEL_PROFILES,
        "H7001",
        replace(
            profile,
            name="Software-only video reuse",
            status_grammar="test-h6099-video-status",
        ),
    )
    monkeypatch.setitem(_STATUS_ROOTS, "test-h6099-video-status", ("test-h6099-video-status", H6099StatusReply))
    assert build_black_border(True, "H7001") == build_black_border(True, "H6099")
    assert build_subordinate_query(0x21, "H7001") == frame("aa21")
    assert decode_status_frame(frame("aaa90b0101"), "H7001") is not None
    with pytest.raises(ValueError):
        build_black_border(True, "H6199")


def test_h8604_black_border_packet_arms_typed_expectation(hass) -> None:
    profile = get_profile("H8604")
    packet = build_black_border(True, "H8604")

    assert packet == frame("33a90b0101")
    require_profile_packet(packet, profile)
    assert parse_command(packet, "H8604", profile=profile) is not None
    assert expectations_from_packet(packet, "H8604", profile=profile) == {"black_border": True}

    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H8604", configuration_url=None)
    coordinator.profile = profile
    coordinator._arm_expected(packet)
    coordinator._notify_callback(None, bytearray(frame("aaa90b0100")))
    assert coordinator._field_revisions.get("black_border", 0) == 0

    coordinator._notify_callback(None, bytearray(frame("aaa90b0101")))
    assert coordinator.black_border is True
    assert coordinator._field_revisions["black_border"] == 1


@pytest.mark.parametrize(
    ("version", "state"),
    [
        (None, "evidence_gap"),
        ("malformed", "evidence_gap"),
        ("1.00.10", "unsupported"),
        ("1.00.11", "supported"),
        ("2.00.00", "supported"),
    ],
)
async def test_border_only_gate_and_physical_recheck(version, state) -> None:
    device = coordinator(version)
    states = video_control_states(device.profile, device)
    assert states["black_border"] == state
    assert all(
        value == "supported"
        for key, value in states.items()
        if key not in {"black_border", "whole_relative_brightness", "hdr_contrast"}
    )
    validate_video_request(device, content())
    compiled = compile_video_profile(LibraryItem.new("Video only", content()), "H6099")
    writer = AsyncMock()
    await async_apply_compiled_profile(device, compiled, writer=writer, verify=False)
    assert writer.await_count == 1
    border = replace(content(), black_border=True)
    if state != "supported":
        with pytest.raises(ValueError, match="black_border"):
            validate_video_request(device, border)
        with pytest.raises(ValueError, match="black_border"):
            await apply_black_border(device, True, writer=writer)
        assert writer.await_count == 1
    else:

        async def disconnected(packet, *, write_guard, **kwargs):
            device.subordinate_21_version = None
            device._confirmed_identity_fields.discard("subordinate_21_version")
            write_guard()

        with pytest.raises(ValueError, match="black_border"):
            await apply_black_border(device, True, writer=disconnected)
        assert not hasattr(device, "black_border")


def test_h66a0_hdr_exact_wire_and_public_contract() -> None:
    profile = get_profile("H66A0")
    assert profile.supports_hdr_contrast
    assert profile.video_hdr_contrast_min == 1
    assert profile.video_hdr_contrast_max == 4
    assert video_control_states(profile, SimpleNamespace())["hdr_contrast"] == "supported"
    assert build_hdr_contrast_query("H66A0") == frame("aaa911")
    video_settings = MODEL_EFFECT_CATALOGUES["H66A0"].to_dict(profile=profile)["video_settings"]
    assert isinstance(video_settings, list)
    assert "hdr_contrast" in video_settings
    for enabled in (False, True):
        for contrast in (1, 4):
            packet = build_hdr_contrast(enabled, contrast, "H66A0")
            assert packet == frame(f"33a91102{int(enabled):02x}{contrast:02x}")
            parsed = parse_command(packet, "H66A0")
            assert parsed is not None
            assert parsed.body.setting == 17
            assert bool(parsed.body.payload.is_enabled) is enabled
            assert parsed.body.payload.contrast == contrast
            require_profile_packet(packet, profile)
            decoded = decode_status_frame(frame(f"aaa91102{int(enabled):02x}{contrast:02x}"), "H66A0")
            assert decoded is not None
            assert bool(decoded.generated.body.payload.is_enabled) is enabled
            assert decoded.generated.body.payload.contrast == contrast
    authored = VideoProfile(
        "H66A0",
        "movie",
        None,
        100,
        False,
        50,
        None,
        None,
        None,
        hdr_enabled=True,
        hdr_contrast=4,
    )
    compiled = compile_video_profile(LibraryItem.new("HDR", authored), "H66A0")
    assert compiled.hdr == (True, 4)
    round_trip = effect_content_from_dict(effect_content_to_dict(authored))
    assert round_trip == authored
    with pytest.raises(EffectValidationError, match="both"):
        replace(authored, hdr_contrast=None)
    with pytest.raises(EffectValidationError, match="hdr_contrast"):
        replace(authored, hdr_contrast=5)
    with pytest.raises(ValueError, match="does not support"):
        build_hdr_contrast(True, 2, "H6099")


def test_hdr_codec_is_selected_by_profile_capability(monkeypatch) -> None:
    monkeypatch.setitem(
        MODEL_PROFILES,
        "H7001",
        replace(get_profile("H6099"), name="HDR shared-route fixture", supports_hdr_contrast=True),
    )
    assert build_hdr_contrast(False, 3, "H7001") == frame("33a911020003")
    assert build_hdr_contrast_query("H7001") == frame("aaa911")
    require_profile_packet(build_hdr_contrast(False, 3, "H7001"), MODEL_PROFILES["H7001"])
    require_profile_packet(build_hdr_contrast_query("H7001"), MODEL_PROFILES["H7001"])


async def test_h66a0_hdr_observation_write_and_recovery(hass, monkeypatch) -> None:
    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H66A0", configuration_url="test")
    device._client = MagicMock(is_connected=True)
    device._notify_callback(None, bytearray(frame("aaa911020104")))
    assert device.hdr_enabled is True
    assert device.hdr_contrast == 4
    captured = device.capture_effect_control_state()
    assert captured.hdr_enabled is True
    assert captured.hdr_contrast == 4
    assert PriorControlState.from_dict(captured.to_dict()).hdr_contrast == 4

    writer = AsyncMock()
    await apply_hdr_contrast(device, False, 2, writer=writer, verify=False)
    writer_call = writer.await_args
    assert writer_call is not None
    assert writer_call.args[0] == frame("33a911020002")
    assert writer_call.kwargs["state_values"] == {"hdr_enabled": False, "hdr_contrast": 2}

    device.hdr_enabled, device.hdr_contrast = False, 1
    restore = AsyncMock(return_value=True)
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.coordinator_recovery.apply_hdr_contrast",
        restore,
    )
    permitted, complete = await device._restore_video_controls(
        replace(captured, mode="colour", video_restore_controls=("hdr_contrast",))
    )
    assert permitted == {"hdr_contrast"}
    assert complete is True
    restore.assert_awaited_once_with(device, True, 4)


async def test_policy_edit_toggle_retention_and_race() -> None:
    device = coordinator("1.00.11")

    async def refresh(_request):
        for field in (
            "blank_screen_detection",
            "blank_screen_low_brightness_duration_seconds",
            "blank_screen_same_tone_duration_seconds",
        ):
            device._field_revisions[field] = device._field_revisions.get(field, 0) + 1
        return True

    device.refresh_state.side_effect = refresh
    writer = AsyncMock()
    await apply_blank_screen(device, True, writer=writer)
    assert writer.call_args.args[0] == build_blank_screen(True, "H6099", 2, 10, 120)
    assert writer.call_args.kwargs["state_values"] == {"blank_screen": True}
    device.blank_screen_detection = 1
    with pytest.raises(ValueError, match="policy changed"):
        writer.call_args.kwargs["write_guard"]()
    device.blank_screen_detection = None
    await apply_blank_screen(device, False, policy=(1, 300, 600), writer=writer)
    assert writer.call_args.args[0] == frame("33a90a0600012c015802")
    assert writer.call_args.kwargs["expected_values"] == {
        "blank_screen": False,
        "blank_screen_detection": 1,
        "blank_screen_low_brightness_duration_seconds": 300,
        "blank_screen_same_tone_duration_seconds": 600,
    }
    device.refresh_state.assert_awaited_with(RefreshRequest(blank_screen=False, blank_screen_policy=(1, 300, 600)))
    with pytest.raises(ValueError, match="not been read"):
        await apply_blank_screen(device, True, writer=writer)


def test_h8604_video_registers_preserve_exact_wire_and_readback(hass) -> None:
    profile = device_profile("H8604", 2, 1)
    sensitivity = build_video_sensitivity(42, "H8604", profile=profile)
    hdmi_input = build_hdmi_input(4, "H8604", profile=profile)
    box_light = build_hdmi_box_light(True, 10, True, 1, "H8604", profile=profile)
    calibration = build_video_color_calibration((10, 20, 30), "H8604", profile=profile)
    red_calibration = build_video_color_calibration((10, 20, 30, 40), "H8604", profile=profile)
    blank_screen = build_blank_screen(False, "H8604", duration_seconds=120)
    sensitivity_query = build_video_sensitivity(None, "H8604", profile=profile)
    hdmi_query = build_hdmi_input(None, "H8604", profile=profile)
    box_light_query = build_hdmi_box_light_query("H8604", profile=profile)
    calibration_query = build_video_color_calibration(None, "H8604", profile=profile)
    blank_screen_query = build_blank_screen_query("H8604")

    assert sensitivity == frame("33a901012a")
    assert hdmi_input == frame("33a9030104")
    assert box_light == frame("33b6010a0001")
    assert calibration == frame("33a905030a141e")
    assert red_calibration == frame("33a905040a141e28")
    assert blank_screen == frame("33a90c03007800")
    assert sensitivity_query == frame("aaa901")
    assert hdmi_query == frame("aaa903")
    assert box_light_query == frame("aa0708")
    assert calibration_query == frame("aaa905")
    assert blank_screen_query == frame("aaa90c")
    for packet in (
        sensitivity,
        hdmi_input,
        box_light,
        calibration,
        red_calibration,
        blank_screen,
        sensitivity_query,
        hdmi_query,
        box_light_query,
        calibration_query,
        blank_screen_query,
    ):
        require_profile_packet(packet, profile)
    for packet in (sensitivity, hdmi_input, box_light, calibration, red_calibration, blank_screen):
        assert parse_command(packet, "H8604", profile=profile) is not None
    assert decode_status_frame(frame("aaa90a0600020a007800"), "H8604", profile=profile) is None
    for invalid in (0, 5):
        with pytest.raises(ValueError, match="outside"):
            build_hdmi_input(invalid, "H8604", profile=profile)
    assert decode_status_frame(frame("aaa9030200f0"), "H8604", profile=profile) is None

    device = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = 2, 1
    device._resolve_device_profile()
    device._notify_callback(None, bytearray(frame("aaa901012a")))
    device._notify_callback(None, bytearray(frame("aaa9030203f0")))
    device._notify_callback(None, bytearray(frame("aaa905040a141e28")))
    device._notify_callback(None, bytearray(frame("aaa90c03017800")))
    device._notify_callback(None, bytearray(frame("aa0708000e010a0001000001020300")))
    assert device.video_sensitivity == 42
    assert device.video_hdmi_input == 3
    assert device.video_hdmi_inputs_connected == (True, True, True, True)
    assert device.boolean_control_state == {}
    assert (
        device.hdmi_box_light,
        device.hdmi_box_brightness,
        device.hdmi_box_automatic,
        device.hdmi_box_effect,
    ) == (True, 10, True, 1)
    assert device.video_color_calibration == (10, 20, 30, 40)
    assert device.blank_screen is True
    assert device.blank_screen_duration_seconds == 120
    assert device._field_revisions["video_sensitivity"] == 1
    assert device._field_revisions["video_hdmi_input"] == 1
    assert device._field_revisions["video_color_calibration"] == 1
    assert device._field_revisions["blank_screen_duration_seconds"] == 1


def test_h8604_blank_screen_policy_is_hdmi_duration_only() -> None:
    legacy = effect_content_to_dict(
        VideoProfile(
            "H6099",
            "movie",
            True,
            50,
            False,
            50,
            None,
            None,
            True,
            blank_screen_detection=2,
            blank_screen_low_brightness_duration_seconds=10,
            blank_screen_same_tone_duration_seconds=120,
        )
    )
    legacy["model"] = "H8604"
    migrated, changed = migrate_persisted_effect_content(legacy)
    assert changed and isinstance(migrated, VideoProfile)
    assert migrated.blank_screen is True
    assert migrated.blank_screen_duration_seconds is None
    assert migrated.blank_screen_detection is None

    authored = replace(migrated, blank_screen_duration_seconds=15)
    item = LibraryItem.new("HDMI blank", authored)
    assert compile_video_profile(item, "H8604").blank_screen_policy == 15
    assert effect_content_from_dict(effect_content_to_dict(authored)) == authored
    for duration in (14, 301):
        with pytest.raises(EffectValidationError, match="duration"):
            replace(authored, blank_screen_duration_seconds=duration)
    with pytest.raises(EffectValidationError, match="camera"):
        replace(authored, blank_screen_detection=1)
    assert build_blank_screen(True, "H8604", duration_seconds=14) == frame("33a90c03010e00")


async def test_h8604_hdr_saturation_uses_sole_register_source_and_acquires_identity(hass, monkeypatch) -> None:
    profile = device_profile("H8604", 2, 1)
    assert build_video_saturation(50, "H8604", profile=profile) == frame("33a90e0132")
    assert build_video_saturation(None, "H8604", profile=profile) == frame("aaa90e")
    require_profile_packet(build_video_saturation(50, "H8604", profile=profile), profile)
    with pytest.raises(ValueError, match="saturation"):
        build_video_saturation(0, "H8604", profile=profile)

    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = 2, 1
    device._resolve_device_profile()
    device._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    device._notification_token = object()
    device._notify_started_monotonic = 0.0

    async def acquire(_client, fields):
        assert fields == frozenset({"subordinate_20_version", "subordinate_21_version"})
        device.subordinate_20_version = "2.02.11"
        device.subordinate_21_version = "2.01.11"
        device._confirmed_identity_fields.update(fields)

    monkeypatch.setattr(device, "_ensure_connected", AsyncMock(return_value=device._client))
    acquire_identity = AsyncMock(side_effect=acquire)
    monkeypatch.setattr(device, "_async_require_identity", acquire_identity)
    await async_require_video_controls(device, ("saturation",))
    acquire_identity.assert_awaited_once()
    assert video_saturation_route(device.profile, device) is VideoSaturationRoute.REGISTER

    device._notify_callback(None, bytearray(frame("aaa90e014b")))
    assert device.video_saturation == 75
    assert device.source_field_fresh("video_saturation")
    device._notify_callback(None, bytearray(frame("aa0500000832000200")))
    assert device.video_saturation == 75
    assert device.video_mode_saturation_byte == 50
    mode_packet = build_video_mode("movie", True, 40, False, 50, "H8604", profile=device.profile)
    assert (
        expectations_from_packet(
            mode_packet,
            "H8604",
            profile=device.profile,
            identity=device,
        )["video_mode_saturation_byte"]
        == 40
    )

    device.is_on = True
    writer = AsyncMock()
    monkeypatch.setattr(device, "async_admit_effect_selection", AsyncMock())
    await apply_active_video_mode(
        device,
        mode="movie",
        requested_values={
            "full_screen": True,
            "saturation": 60,
            "sound_effects": False,
            "sound_effects_softness": 50,
        },
        writer=writer,
        verify=False,
    )
    assert [call.args[0] for call in writer.await_args_list] == [
        build_video_mode("movie", True, 50, False, 50, "H8604", profile=device.profile),
        build_video_saturation(60, "H8604", profile=device.profile),
    ]
    assert writer.await_args_list[1].kwargs["state_values"] == {"video_saturation": 60}

    async def refresh(_request=None):
        device._notify_callback(None, bytearray(frame("aa0500000832000200")))
        return True

    refresh = AsyncMock(side_effect=refresh)
    monkeypatch.setattr(device, "refresh_state", refresh)
    authored = VideoProfile("H8604", "movie", True, 60, False, 50, None, None, None)
    compiled = compile_video_profile(LibraryItem.new("HDR saturation", authored), "H8604", profile=device.profile)
    await async_preflight_compiled_profile(device, compiled)
    refresh_call = refresh.await_args
    assert refresh_call is not None
    assert refresh_call.args[0].display_settings == frozenset({"saturation"})

    monkeypatch.setattr(device, "refresh_state", AsyncMock(return_value=None))
    with pytest.raises(RuntimeError, match="not confirmed"):
        await apply_video_saturation(device, 60, writer=AsyncMock())


@pytest.mark.parametrize("explicit_saturation", [None, 55])
async def test_h8604_register_route_keeps_inline_saturation_separate(
    hass,
    monkeypatch,
    explicit_saturation,
) -> None:
    device = qualified_h8604(hass)
    device.video_saturation = 70

    async def refresh(_request=None):
        device._notify_callback(None, bytearray(frame("aa0500000828000200")))
        return True

    monkeypatch.setattr(device, "refresh_state", AsyncMock(side_effect=refresh))
    authored = VideoProfile(
        "H8604",
        "movie",
        True,
        explicit_saturation,
        False,
        50,
        None,
        None,
        None,
    )
    compiled = compile_video_profile(
        LibraryItem.new("H8604 retained inline saturation", authored),
        "H8604",
        profile=device.profile,
    )
    prepared = await async_preflight_compiled_profile(device, compiled)
    writer = AsyncMock()
    monkeypatch.setattr(device, "async_admit_effect_selection", AsyncMock())

    await apply_active_video_mode(
        device,
        mode="movie",
        requested_values={
            field: value
            for field in ("full_screen", "saturation", "sound_effects", "sound_effects_softness")
            if (value := getattr(compiled, field)) is not None
        },
        writer=writer,
        verify=False,
        prepared=prepared,
    )

    assert writer.await_args_list[0].args[0] == build_video_mode(
        "movie", True, 40, False, 50, "H8604", profile=device.profile
    )
    register_packet = build_video_saturation(55, "H8604", profile=device.profile)
    assert ([call.args[0] for call in writer.await_args_list].count(register_packet)) == (
        1 if explicit_saturation is not None else 0
    )


@pytest.mark.parametrize("explicit_saturation", [None, 55])
async def test_h8604_register_route_enters_video_from_static_colour(
    hass,
    monkeypatch,
    explicit_saturation,
) -> None:
    device = qualified_h8604(hass)
    device._observed_color_mode = ParsedMode.COLOUR
    device.video_mode = "off"

    async def refresh(_request=None):
        device._notify_callback(None, bytearray(frame("aa05150107d0")))
        return True

    monkeypatch.setattr(device, "refresh_state", AsyncMock(side_effect=refresh))
    compiled = compile_video_profile(
        LibraryItem.new(
            "Cold H8604 Video entry",
            VideoProfile(
                "H8604",
                "movie",
                True,
                explicit_saturation,
                False,
                50,
                None,
                None,
                None,
            ),
        ),
        "H8604",
        profile=device.profile,
    )

    prepared = await async_preflight_compiled_profile(device, compiled)

    assert prepared.mode_packet == build_video_mode("movie", True, 100, False, 50, "H8604", profile=device.profile)
    expected_register = (
        build_video_saturation(explicit_saturation, "H8604", profile=device.profile)
        if explicit_saturation is not None
        else None
    )
    assert prepared.saturation_packet == expected_register


async def test_h8604_resident_video_does_not_skip_register_saturation(hass) -> None:
    device = qualified_h8604(hass)
    selection = ResidentVideoSelection("movie", {"saturation": 60})

    async with async_control_intent(device, ControlIntent.USER):
        assert await selection.async_resume_guard(device) is None


async def test_h8604_mode_route_requires_fresh_inline_saturation(hass, monkeypatch) -> None:
    device = qualified_h8604(hass, register=False)
    monkeypatch.setattr(device, "refresh_state", AsyncMock(return_value=True))
    compiled = compile_video_profile(
        LibraryItem.new(
            "Cold H8604 mode",
            VideoProfile("H8604", "movie", True, None, False, 50, None, None, None),
        ),
        "H8604",
        profile=device.profile,
    )

    with pytest.raises(ValueError, match="fresh readback"):
        await async_preflight_compiled_profile(device, compiled)

    cast(MagicMock, device._client).write_gatt_char.assert_not_awaited()


async def test_h8604_unknown_route_is_acquired_before_preparation(hass, monkeypatch) -> None:
    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = 2, 1
    device._resolve_device_profile()
    device._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    device._notification_token = object()
    device._notify_started_monotonic = 0.0
    events: list[str] = []

    async def acquire(_client, fields):
        events.append("identity")
        assert fields == frozenset({"subordinate_20_version", "subordinate_21_version"})
        device.subordinate_20_version = "2.02.11"
        device.subordinate_21_version = "2.01.11"
        device._confirmed_identity_fields.update(fields)

    async def refresh(_request=None):
        assert events == ["identity"]
        events.append("mode")
        device._notify_callback(None, bytearray(frame("aa0500000828000200")))
        return True

    monkeypatch.setattr(device, "_ensure_connected", AsyncMock(return_value=device._client))
    monkeypatch.setattr(device, "_async_require_identity", AsyncMock(side_effect=acquire))
    monkeypatch.setattr(device, "refresh_state", AsyncMock(side_effect=refresh))
    compiled = compile_video_profile(
        LibraryItem.new(
            "Route acquisition",
            VideoProfile("H8604", "movie", True, None, False, 50, None, None, None),
        ),
        "H8604",
        profile=device.profile,
    )

    prepared = await async_preflight_compiled_profile(device, compiled)

    assert events == ["identity", "mode"]
    assert prepared.mode_values["saturation"] == 40


async def test_h8604_video_entry_ignores_stale_inline_saturation_from_prior_subscription(hass, monkeypatch) -> None:
    device = qualified_h8604(hass)
    device._notify_started_monotonic = 1.0
    device._notify_callback(None, bytearray(frame("aa0500000828000200")))
    assert device.video_mode_saturation_byte == 40
    device._field_received_at["video_mode_saturation_byte"] = 1.0

    device._notification_token = object()
    device._notify_started_monotonic = 2.0

    async def refresh(_request=None):
        device._notify_callback(None, bytearray(frame("aa05150107d0")))
        return True

    monkeypatch.setattr(device, "refresh_state", AsyncMock(side_effect=refresh))
    compiled = compile_video_profile(
        LibraryItem.new(
            "HDR entry",
            VideoProfile("H8604", "movie", True, 55, False, 50, None, None, None),
        ),
        "H8604",
        profile=device.profile,
    )

    prepared = await async_preflight_compiled_profile(device, compiled)

    assert prepared.mode_values["saturation"] == 100
    assert prepared.mode_packet == build_video_mode("movie", True, 100, False, 50, "H8604", profile=device.profile)
    prepared.mode_guard()
    device._notify_callback(None, bytearray(frame("aa0500000828000200")))
    with pytest.raises(ValueError, match="Retained video settings changed"):
        prepared.mode_guard()


async def test_h8604_unknown_mode_reply_does_not_authorize_default_video_entry_byte(hass, monkeypatch) -> None:
    device = qualified_h8604(hass)
    device._notify_started_monotonic = 1.0

    async def refresh(_request=None):
        # Video status frame with an unrecognised video source resolves to ParsedMode.UNKNOWN.
        device._notify_callback(None, bytearray(frame("aa050000ff28000200")))
        return True

    monkeypatch.setattr(device, "refresh_state", AsyncMock(side_effect=refresh))
    compiled = compile_video_profile(
        LibraryItem.new(
            "HDR entry",
            VideoProfile("H8604", "movie", True, 55, False, 50, None, None, None),
        ),
        "H8604",
        profile=device.profile,
    )

    with pytest.raises(ValueError, match="Cannot preserve omitted video settings"):
        await async_preflight_compiled_profile(device, compiled)
    assert device._observed_color_mode is ParsedMode.UNKNOWN


async def test_h8604_non_video_apply_confirms_video_route_before_capturing_rollback(hass, monkeypatch) -> None:
    from custom_components.ha_govee_led_ble.effect_deployments import (
        DeploymentPhase,
        EffectDeploymentRepository,
    )
    from custom_components.ha_govee_led_ble.effect_domain import MusicProfile
    from custom_components.ha_govee_led_ble.effect_runtime import EffectDeploymentEngine

    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = 2, 1
    device._resolve_device_profile()
    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    device._client = client
    device._notification_token = object()
    device._notification_subscription_ready = True
    device._notify_started_monotonic = 1.0
    # Video reply arrives before firmware identity confirms inline vs register saturation route.
    device._notify_callback(None, bytearray(frame("aa0101")))
    device._notify_callback(None, bytearray(frame("aa0432")))
    device._notify_callback(None, bytearray(frame("aa0500000928000202")))
    assert device.video_mode == "movie"
    assert not device._confirmed_identity_fields

    current_mode_reply = frame("aa0500000928000202")

    async def acquire(_client, fields):
        device._notify_callback(None, bytearray(frame("aa20312e30302e3030")))
        device._notify_callback(None, bytearray(frame("aa21312e30302e3030")))
        assert fields <= device._confirmed_identity_fields

    async def refresh(_request=None):
        device._notify_callback(None, bytearray(frame("aa0101")))
        device._notify_callback(None, bytearray(frame("aa0432")))
        device._notify_callback(None, bytearray(current_mode_reply))
        return True

    async def write_char(_uuid, packet, **_kwargs):
        nonlocal current_mode_reply
        if packet[:3] == bytes.fromhex("330500"):
            body = bytearray(packet)
            body[0] = 0xAA
            current_mode_reply = frame(body[:19].hex())
            device._notify_callback(None, bytearray(current_mode_reply))

    client.write_gatt_char.side_effect = write_char
    monkeypatch.setattr(device, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(device, "_async_require_identity", AsyncMock(side_effect=acquire))
    monkeypatch.setattr(device, "refresh_state", AsyncMock(side_effect=refresh))
    monkeypatch.setattr(device, "async_admit_effect_selection", AsyncMock())

    async def fail_music(*_args, on_write=None, **_kwargs):
        nonlocal current_mode_reply
        if on_write is not None:
            on_write()
        device.control_write_attempts += 1
        current_mode_reply = frame("aa0513033200")
        device._notify_callback(None, bytearray(current_mode_reply))
        raise RuntimeError("music write failed")

    monkeypatch.setattr(device, "async_write_music_sequence", AsyncMock(side_effect=fail_music))
    repository = EffectDeploymentRepository(hass)
    await repository.async_load()
    engine = EffectDeploymentEngine(repository)

    with pytest.raises(RuntimeError, match="music write failed"):
        await engine.async_apply_snapshot(
            device,
            LibraryItem.new("Rhythm", MusicProfile("H8604", "rhythm", 50, None, False)),
            config_entry_id="entry-a",
            updated_at="2026-09-15T00:00:00Z",
        )

    result = repository.snapshot().records[0]
    assert result.phase is DeploymentPhase.FAILED
    assert result.prior_state is not None
    assert "saturation" in (result.prior_state.video_restore_controls or ())
    assert result.prior_state.video_saturation == 40
    writes = [call.args[1] for call in client.write_gatt_char.await_args_list]
    assert build_video_mode("movie", True, 40, False, 2, "H8604", profile=device.profile) in writes


async def test_h8604_register_packet_is_admitted_before_any_video_write(hass, monkeypatch) -> None:
    device = qualified_h8604(hass)
    device._notify_callback(None, bytearray(frame("aa0500000828000200")))
    monkeypatch.setattr(device, "async_admit_effect_selection", AsyncMock())
    register_packet = build_video_saturation(55, "H8604", profile=device.profile)

    def admit(packet, profile):
        if packet == register_packet:
            raise ValueError("register rejected")
        return require_profile_packet(packet, profile)

    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.native_profile_controls.require_profile_packet",
        admit,
    )
    writer = AsyncMock()

    with pytest.raises(ValueError, match="register rejected"):
        await apply_active_video_mode(
            device,
            mode="movie",
            requested_values={"saturation": 55},
            writer=writer,
            verify=False,
        )

    writer.assert_not_awaited()


async def test_h8604_mode_route_does_not_build_register_packet(hass, monkeypatch) -> None:
    device = qualified_h8604(hass, register=False)
    device._notify_callback(None, bytearray(frame("aa0500000828000200")))
    monkeypatch.setattr(device, "async_admit_effect_selection", AsyncMock())
    register_builder = MagicMock(side_effect=AssertionError("register packet was built"))
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.native_profile_controls.build_video_saturation",
        register_builder,
    )
    writer = AsyncMock()

    await apply_active_video_mode(
        device,
        mode="movie",
        requested_values={"saturation": 55},
        writer=writer,
        verify=False,
    )

    register_builder.assert_not_called()
    writer.assert_awaited_once()


@pytest.mark.parametrize("current_saturation", [40, 75])
@pytest.mark.parametrize("mode", ["colour", "video"])
async def test_h8604_register_saturation_restores_across_modes(
    hass,
    monkeypatch,
    current_saturation,
    mode,
) -> None:
    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = 2, 1
    device._resolve_device_profile()
    client = MagicMock(is_connected=True)
    device._client = client
    device._notification_token = object()
    device.video_saturation = current_saturation
    state = PriorControlState(
        mode=mode,
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        video_saturation=75,
        video_saturation_register=75,
        video_restore_controls=("saturation",),
    )
    apply_register = AsyncMock()
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.coordinator_recovery.apply_video_saturation",
        apply_register,
    )

    async def acquire(_client, fields):
        device.subordinate_20_version = "2.02.11"
        device.subordinate_21_version = "2.01.11"
        device._confirmed_identity_fields.update(fields)

    monkeypatch.setattr(device, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(device, "_async_require_identity", AsyncMock(side_effect=acquire))
    permitted, complete = await device._restore_video_controls(state)
    assert permitted == {"saturation"}
    assert complete
    apply_register.assert_awaited_once_with(device, 75)


async def test_h8604_legacy_recovery_has_no_register_write_authority(hass, monkeypatch) -> None:
    device = qualified_h8604(hass)
    state = PriorControlState(
        mode="colour",
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        video_saturation=100,
        video_restore_controls=("saturation",),
    )
    apply_register = AsyncMock()
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.coordinator_recovery.apply_video_saturation",
        apply_register,
    )

    permitted, complete = await device._restore_video_controls(state)

    assert "saturation" not in permitted
    assert not complete
    apply_register.assert_not_awaited()


async def test_h8604_video_recovery_uses_register_proof_only(hass, monkeypatch) -> None:
    device = qualified_h8604(hass)
    device._notify_callback(None, bytearray(frame("aa0500000828000200")))
    monkeypatch.setattr(device, "send_command", AsyncMock())
    monkeypatch.setattr(device, "refresh_state", AsyncMock(return_value=True))
    apply_mode = AsyncMock(return_value=True)
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.coordinator_recovery.apply_active_video_mode",
        apply_mode,
    )
    state = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        video_mode="movie",
        video_saturation=100,
        video_saturation_register=75,
        video_restore_controls=("saturation",),
    )

    assert await device._restore_video_mode(state, {"saturation"}, complete=True)

    apply_mode.assert_awaited_once()
    assert apply_mode.await_args is not None
    assert apply_mode.await_args.kwargs["requested_values"] == {}


async def test_h8604_register_recovery_stops_on_unknown_route(hass, monkeypatch) -> None:
    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = 2, 1
    device._resolve_device_profile()
    device._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    device._notification_token = object()
    monkeypatch.setattr(device, "_ensure_connected", AsyncMock(return_value=device._client))
    monkeypatch.setattr(
        device,
        "_async_require_identity",
        AsyncMock(side_effect=ValueError("identity unavailable")),
    )
    state = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        video_mode="movie",
        video_saturation_register=75,
        video_restore_controls=("saturation",),
    )
    apply_register = AsyncMock()
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.coordinator_recovery.apply_video_saturation",
        apply_register,
    )
    send_command = AsyncMock()
    monkeypatch.setattr(device, "send_command", send_command)

    permitted, complete = await device._restore_video_controls(state)

    assert not complete and "saturation" not in permitted
    assert not await device._restore_video_mode(state, permitted, complete)
    apply_register.assert_not_awaited()
    send_command.assert_not_awaited()


def test_h8604_bare_video_mode_requires_current_saturation_route(hass) -> None:
    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = 2, 1
    device._resolve_device_profile()
    with pytest.raises(ValueError, match="identity"):
        prepare_video_mode(
            device,
            mode="movie",
            requested_values={},
        )


async def test_h8604_final_observer_reads_each_requested_video_setting(hass) -> None:
    device = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = 2, 1
    device._resolve_device_profile()
    responses = {
        build_video_sensitivity(None, "H8604", profile=device.profile): frame("aaa901012a"),
        build_hdmi_input(None, "H8604", profile=device.profile): frame("aaa9030203f0"),
        build_hdmi_box_light_query("H8604", profile=device.profile): frame("aa0708000e010a0001000001020300"),
        build_video_color_calibration(None, "H8604", profile=device.profile): frame("aaa905040a141e28"),
    }
    packets: list[bytes] = []

    async def write_gatt_char(_uuid, packet, **_kwargs):
        packet = bytes(packet)
        packets.append(packet)
        device._notify_callback(None, bytearray(responses[packet]))

    device._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write_gatt_char))
    device._notification_token = object()
    expected = {
        "video_sensitivity": 42,
        "video_hdmi_input": 3,
        "hdmi_box_light": True,
        "hdmi_box_brightness": 10,
        "hdmi_box_automatic": True,
        "hdmi_box_effect": 1,
        "video_color_calibration": (10, 20, 30, 40),
    }

    assert await device.async_observe_effect(expected, timeout=0.1) is True
    assert packets == list(responses)


@pytest.mark.parametrize(
    ("requested", "reply"),
    [
        ((10, 20, 30), (10, 20, 30, 99)),
        ((10, 20, 30, 40), (10, 20, 30, 40)),
    ],
)
async def test_h8604_calibration_verification_matches_only_requested_channels(hass, requested, reply) -> None:
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    coordinator.pact_type, coordinator.pact_code = 3, 1
    coordinator._resolve_device_profile()
    query = build_video_color_calibration(None, "H8604", profile=coordinator.profile)
    writes: list[bytes] = []

    async def write_gatt_char(_uuid, packet, **_kwargs):
        writes.append(bytes(packet))
        if bytes(packet) == query:
            coordinator._notify_callback(
                None,
                bytearray(frame("aaa90504" + bytes(reply).hex())),
            )

    coordinator._client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write_gatt_char))
    coordinator._notification_token = object()

    assert (
        await coordinator.async_observe_effect(
            {"video_color_calibration": requested},
            timeout=0.1,
        )
        is True
    )
    assert coordinator.video_color_calibration == reply
    assert writes == [query]


@pytest.mark.parametrize("pact", [(1, 1), (2, 1), (3, 1)])
async def test_h8604_default_movie_writes_complete_profile_through_coordinator(hass, monkeypatch, pact) -> None:
    device = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = pact
    device._resolve_device_profile()
    device.subordinate_20_version = "1.00.00"
    device.subordinate_21_version = "1.00.00"
    device._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    content = next(
        template.content
        for template in MODEL_EFFECT_CATALOGUES["H8604"].templates
        if isinstance(template.content, VideoProfile)
    )
    compiled = compile_video_profile(
        LibraryItem.new(
            "Default movie",
            replace(
                content,
                black_border=True,
                blank_screen_duration_seconds=120,
            ),
        ),
        "H8604",
        profile=device.profile,
    )
    packets: list[bytes] = []

    async def write_gatt_char(_uuid, packet, **_kwargs):
        packets.append(bytes(packet))

    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(side_effect=write_gatt_char))
    device._client = client
    device._notification_token = object()
    device.is_on = True
    device.video_sensitivity = 50
    device.video_hdmi_input = 1
    device.video_color_calibration = (50, 50, 50)
    device.hdmi_box_light = False
    device.hdmi_box_brightness = 1
    device.hdmi_box_automatic = False
    device.hdmi_box_effect = 0
    device.blank_screen = False
    device.blank_screen_duration_seconds = 120
    device.black_border = False
    for zone in device.profile.video_brightness_zones:
        setattr(device, f"relative_brightness_{zone}", 100)
    monkeypatch.setattr(device, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(device, "_async_prepare_control_identity", AsyncMock())
    monkeypatch.setattr(device, "async_prepare_static_baseline", AsyncMock(return_value=_known_static_baseline(device)))
    monkeypatch.setattr(device, "refresh_state", AsyncMock(return_value=True))

    await async_apply_compiled_profile(device, compiled, verify=False)

    assert build_video_mode("movie", True, 100, False, 50, "H8604", profile=device.profile) in packets
    assert build_video_sensitivity(50, "H8604", profile=device.profile) in packets
    assert build_hdmi_input(1, "H8604", profile=device.profile) in packets
    assert build_video_color_calibration((50, 50, 50), "H8604", profile=device.profile) in packets
    assert build_blank_screen(False, "H8604", duration_seconds=120) in packets
    assert build_black_border(True, "H8604") in packets


async def test_h8604_complete_video_profile_is_admitted_before_first_coordinator_write(hass, monkeypatch) -> None:
    device = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    device.pact_type, device.pact_code = 1, 1
    device._resolve_device_profile()
    device.subordinate_20_version = "1.00.00"
    device.subordinate_21_version = "1.00.00"
    device._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    content = next(
        template.content
        for template in MODEL_EFFECT_CATALOGUES["H8604"].templates
        if isinstance(template.content, VideoProfile)
    )
    content = replace(
        content,
        blank_screen_duration_seconds=120,
    )
    compiled = replace(
        compile_video_profile(LibraryItem.new("Invalid movie", content), "H8604", profile=device.profile),
        video_sensitivity=101,
    )
    device.is_on = True
    monkeypatch.setattr(device, "_ensure_connected", AsyncMock())
    monkeypatch.setattr(device, "refresh_state", AsyncMock(return_value=True))
    client = MagicMock(is_connected=True)
    device._client = client
    device._notification_token = object()

    with pytest.raises(ValueError, match="sensitivity"):
        await async_apply_compiled_profile(device, compiled, verify=False)

    assert client.write_gatt_char.call_count == 0
    device._ensure_connected.assert_not_awaited()


def test_h8604_video_template_uses_one_based_hdmi_inputs() -> None:
    content = next(
        template.content
        for template in MODEL_EFFECT_CATALOGUES["H8604"].templates
        if isinstance(template.content, VideoProfile)
    )
    assert content.hdmi_input == 1
    assert replace(content, hdmi_input=4).hdmi_input == 4
    with pytest.raises(EffectValidationError):
        replace(content, hdmi_input=0)


def test_h8604_video_softness_preserves_exact_declared_range() -> None:
    profile = device_profile("H8604", 2, 1)
    packet = build_video_mode(
        "movie",
        False,
        50,
        False,
        0,
        "H8604",
        profile=profile,
    )
    assert packet == frame("330500000832000200")
    decoded = decode_status_frame(frame("aa0500000832000200"), "H8604", profile=profile)
    assert decoded is not None
    assert (
        parse_color_mode(
            decoded.generated,
            "H8604",
            profile=profile,
        ).video_sound_effects_softness
        == 0
    )

    for invalid in (-1, 100):
        with pytest.raises(ValueError, match="softness"):
            build_video_mode(
                "movie",
                False,
                50,
                False,
                invalid,
                "H8604",
                profile=profile,
            )
    invalid_status = decode_status_frame(frame("aa0500000832000264"), "H8604", profile=profile)
    assert invalid_status is not None
    with pytest.raises(ValueError, match="softness"):
        parse_color_mode(
            invalid_status.generated,
            "H8604",
            profile=profile,
        )


@pytest.mark.parametrize("softness", [None, 100])
@pytest.mark.parametrize("is_on", [False, True])
async def test_h8604_recovery_rejects_unusable_softness_before_writes(hass, monkeypatch, softness, is_on) -> None:
    device = qualified_h8604(hass)
    send_command = AsyncMock()
    monkeypatch.setattr(device, "send_command", send_command)
    state = PriorControlState(
        mode="video",
        is_on=is_on,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        video_mode="movie",
        video_sound_effects=False,
        video_sound_effects_softness=softness,
        video_restore_controls=("sound_effects",),
    )

    assert not video_restore_target_available(device.profile, state)
    assert not device.preview_recovery_target_available(state)
    assert not await device.async_restore_effect_control_state(state, overwritten_diy_code=None)
    send_command.assert_not_awaited()


async def test_h8604_recovery_restores_explicit_zero_softness(hass, monkeypatch) -> None:
    device = qualified_h8604(hass)
    device._notify_callback(None, bytearray(frame("aa0500000832000200")))
    monkeypatch.setattr(device, "send_command", AsyncMock())
    monkeypatch.setattr(device, "refresh_state", AsyncMock(return_value=True))
    apply_mode = AsyncMock(return_value=True)
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.coordinator_recovery.apply_active_video_mode",
        apply_mode,
    )
    state = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        video_mode="movie",
        video_sound_effects=False,
        video_sound_effects_softness=0,
        video_restore_controls=("sound_effects",),
    )

    assert video_restore_target_available(device.profile, state)
    assert await device._restore_video_mode(state, {"sound_effects"}, complete=True)

    assert apply_mode.await_args is not None
    assert apply_mode.await_args.kwargs["requested_values"] == {
        "sound_effects": False,
        "sound_effects_softness": 0,
    }
    assert apply_mode.await_args.kwargs["prepared"] is not None


async def test_h8604_recovery_prepares_omitted_inline_fields_before_writes(hass, monkeypatch) -> None:
    device = qualified_h8604(hass)
    device.video_sound_effects_softness = 0
    monkeypatch.setattr(device, "refresh_state", AsyncMock(return_value=True))
    send_command = AsyncMock()
    monkeypatch.setattr(device, "send_command", send_command)
    state = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=50,
        rgb_color=(1, 2, 3),
        video_mode="movie",
        video_restore_controls=(),
    )

    with pytest.raises(ValueError, match="omitted video settings"):
        await device._restore_video_mode(state, set(), complete=True)

    send_command.assert_not_awaited()


@pytest.mark.parametrize("initial_identity", [None, InitialDeviceIdentity(pact_type=2, pact_code=1)])
async def test_h8604_video_selector_defaults_to_supported_softness(hass, initial_identity) -> None:
    device = GoveeBLECoordinator(
        hass,
        "AA:BB:CC:DD:EE:FF",
        "H8604",
        configuration_url=None,
        initial_identity=initial_identity,
    )
    if initial_identity is None:
        device.pact_type, device.pact_code = 2, 1
        device._resolve_device_profile()
    assert device.video_sound_effects_softness == 99

    device._client = MagicMock(is_connected=True)
    device._notification_token = object()
    device._notify_started_monotonic = 0.0
    device.subordinate_20_version = "1.00.00"
    device.subordinate_21_version = "1.00.00"
    device._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    device._notify_callback(None, bytearray(frame("aa0500000832000263")))
    light = GoveeBLELight(device)

    assert callable(await light._prepare_effect("Video: Movie"))


def test_h8604_static_reply_observes_gradual(hass) -> None:
    device = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    device.profile = device_profile("H8604", 2, 1)

    device._notify_callback(None, bytearray(frame("aa05150107d0")))

    assert device.color_mode is ParsedMode.COLOUR
    assert device.color_temp_kelvin == 2000
    assert device.static_gradual is True


def test_h8604_zero_kelvin_readback_projects_observed_rgb_segments(hass) -> None:
    device = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    device.profile = device_profile("H8604", 2, 1)
    light = GoveeBLELight(device)

    device._notify_callback(None, bytearray(frame("aa0515010fa0")))
    assert (light.color_mode, light.color_temp_kelvin) == (ColorMode.COLOR_TEMP, 4000)

    device._notify_callback(None, bytearray(frame("aa0515010000")))
    for page in (
        "aaa501" + "64ff0000" * 4,
        "aaa502" + "64ff0000" * 4,
        "aaa503" + "64ff0000" * 4,
        "aaa504" + "64ff0000" * 2 + "00000000" * 2,
    ):
        device._notify_callback(None, bytearray(frame(page)))

    assert (light.color_mode, light.rgb_color, light.color_temp_kelvin) == (
        ColorMode.RGB,
        (255, 0, 0),
        None,
    )


def test_h8604_hdmi_reply_is_atomic_and_connectivity_expires(hass) -> None:
    device = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    device.profile = device_profile("H8604", 2, 1)
    device.video_hdmi_input = 2
    device.video_hdmi_inputs_connected = (False, False, False, False)
    device._expected_state["video_hdmi_input"] = (2, float("inf"))
    reply = bytearray(frame("aaa9030203f0"))

    device._notify_callback(None, reply)
    assert device.video_hdmi_input == 2
    assert device.video_hdmi_inputs_connected == (False, False, False, False)
    assert "video_hdmi_inputs_connected" not in device._field_revisions

    device._expected_state.clear()
    device._notify_callback(None, reply)
    assert device.video_hdmi_input == 3
    assert device.video_hdmi_inputs_connected == (True, True, True, True)

    client = MagicMock()
    device._client = client
    device._clear_client_state(client)
    assert device.video_hdmi_inputs_connected is None


async def test_h8604_red_calibration_recovery_fails_closed_without_qualified_identity(hass, monkeypatch) -> None:
    device = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    device.profile = device_profile("H8604", 2, 1)
    device.subordinate_20_version = "2.02.10"
    device.subordinate_21_version = "2.01.11"
    state = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=50,
        rgb_color=(255, 255, 255),
        video_color_calibration=(10, 20, 30, 40),
        video_restore_controls=("color_calibration", "color_calibration_red"),
    )
    writer = AsyncMock()
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.coordinator_recovery.apply_video_color_calibration",
        writer,
    )

    permitted, complete = await device._restore_video_controls(state)

    assert not complete
    assert "color_calibration" not in permitted
    assert "color_calibration_red" not in permitted
    writer.assert_not_awaited()


async def test_h8604_three_channel_recovery_preserves_unrequested_red(hass, monkeypatch) -> None:
    device = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    device.profile = device_profile("H8604", 2, 1)
    device.video_color_calibration = (11, 21, 31, 99)
    state = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=50,
        rgb_color=(255, 255, 255),
        video_color_calibration=(10, 20, 30, 40),
        video_restore_controls=("color_calibration",),
    )
    writer = AsyncMock()
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.coordinator_recovery.apply_video_color_calibration",
        writer,
    )

    permitted, complete = await device._restore_video_controls(state)

    assert "color_calibration" in permitted and complete
    writer.assert_awaited_once_with(device, (10, 20, 30))
    assert device.video_color_calibration == (11, 21, 31, 99)


@pytest.mark.parametrize(
    ("subordinate_20", "subordinate_21", "red_state"),
    [
        (None, None, "evidence_gap"),
        ("2.02.10", "2.01.11", "unsupported"),
        ("2.02.11", "2.01.10", "unsupported"),
        ("2.02.11", "2.01.11", "supported"),
    ],
)
def test_h8604_colour_calibration_red_is_revision_qualified(subordinate_20, subordinate_21, red_state) -> None:
    identity = SimpleNamespace(
        subordinate_20_version=subordinate_20,
        subordinate_21_version=subordinate_21,
    )
    states = video_control_states(get_profile("H8604"), identity)
    assert states["color_calibration"] == "supported"
    assert states["color_calibration_red"] == red_state
    assert states["video_sensitivity"] == "supported"
    assert states["hdmi_input"] == "supported"
    assert states["hdmi_box_light"] == "supported"


async def test_h8604_video_registers_use_shared_guarded_writer() -> None:
    confirmed = {"subordinate_20_version", "subordinate_21_version"}
    writer = AsyncMock()
    device = SimpleNamespace(
        _control_arbiter=BLEControlArbiter(),
        _confirmed_identity_fields=confirmed,
        identity_fields_confirmed=lambda fields: fields <= confirmed,
        _ensure_connected=AsyncMock(),
        model="H8604",
        profile=device_profile("H8604", 2, 1),
        subordinate_20_version="2.02.11",
        subordinate_21_version="2.01.11",
        _lock=asyncio.Lock(),
        _client=MagicMock(is_connected=True),
        _notification_token=object(),
        _authorization_generation=0,
    )

    assert await apply_video_sensitivity(device, 42, writer=writer, verify=False)
    assert await apply_hdmi_input(device, 4, writer=writer, verify=False)
    assert await apply_hdmi_box_light(device, (True, 10, True, 1), writer=writer, verify=False)
    assert await apply_video_color_calibration(device, (10, 20, 30, 40), writer=writer, verify=False)
    assert [call.args[0] for call in writer.await_args_list] == [
        frame("33a901012a"),
        frame("33a9030104"),
        frame("33b6010a0001"),
        frame("33a905040a141e28"),
    ]
    assert writer.await_args_list[0].kwargs["state_values"] == {"video_sensitivity": 42}
    assert writer.await_args_list[1].kwargs["state_values"] == {"video_hdmi_input": 4}
    assert writer.await_args_list[2].kwargs["state_values"] == {
        "hdmi_box_light": True,
        "hdmi_box_brightness": 10,
        "hdmi_box_automatic": True,
        "hdmi_box_effect": 1,
    }
    assert writer.await_args_list[3].kwargs["state_values"] == {"video_color_calibration": (10, 20, 30, 40)}


def test_optional_fields_hash_observation_and_recovery() -> None:
    legacy = content()
    assert "black_border" not in effect_content_to_dict(legacy)
    edited = replace(
        legacy,
        black_border=False,
        blank_screen=True,
        blank_screen_detection=1,
        blank_screen_low_brightness_duration_seconds=300,
        blank_screen_same_tone_duration_seconds=600,
    )
    assert effect_content_from_dict(effect_content_to_dict(edited)) == edited
    compiled = compile_video_profile(LibraryItem.new("Edited", edited), "H6099")
    assert compiled.blank_screen_policy == (1, 300, 600) and compiled.progress_total == 3
    expected, confidence = compiled_observation(compiled)
    assert confidence.value == "settings_match"
    assert expected is not None and expected["black_border"] is False
    assert expected["blank_screen_low_brightness_duration_seconds"] == 300
    different = compile_video_profile(LibraryItem.new("Edited", replace(edited, blank_screen_detection=2)), "H6099")
    assert different.artifact_sha256 != compiled.artifact_sha256
    for template in MODEL_EFFECT_CATALOGUES["H6099"].templates:
        if isinstance(template.content, VideoProfile):
            assert template.content.black_border is None
    # Persisted preview snapshots keep policy and border without becoming observations.
    prior = PriorControlState(
        mode="video",
        is_on=True,
        brightness_pct=50,
        rgb_color=(255, 255, 255),
        black_border=False,
        blank_screen=True,
        blank_screen_detection=1,
        blank_screen_low_brightness_duration_seconds=300,
        blank_screen_same_tone_duration_seconds=600,
        video_restore_controls=("black_border", "blank_screen"),
    )
    assert PriorControlState.from_dict(prior.to_dict()) == prior


@pytest.mark.parametrize(
    "changes",
    [
        {"blank_screen_detection": 1},
        {"blank_screen": True, "blank_screen_detection": 1},
        {"black_border": 1},
        {
            "blank_screen": True,
            "blank_screen_detection": 3,
            "blank_screen_low_brightness_duration_seconds": 1,
            "blank_screen_same_tone_duration_seconds": 1,
        },
        {
            "blank_screen": True,
            "blank_screen_detection": 1,
            "blank_screen_low_brightness_duration_seconds": -1,
            "blank_screen_same_tone_duration_seconds": 1,
        },
    ],
)
def test_reject_invalid_profile(changes) -> None:
    with pytest.raises(EffectValidationError):
        replace(content(), **changes)


@pytest.mark.parametrize("policy", [(0, 1, 1), (True, 1, 1), (1, -1, 1), (1, 65536, 1), (1, 1, False)])
def test_reject_invalid_wire_policy(policy) -> None:
    with pytest.raises(ValueError):
        build_blank_screen(True, "H6099", *policy)


async def test_h6099_condition_identity_is_connection_scoped(hass, monkeypatch) -> None:
    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H6099", configuration_url="test")
    device._notify_callback(None, bytearray(frame("aa20312e30302e3030")))
    device._notify_callback(None, bytearray(frame("aa21312e30302e3131")))
    assert device.subordinate_20_version == "1.00.00"
    assert video_control_states(device.profile, device)["black_border"] == "supported"

    async def reconnect(*args, **kwargs):
        assert device.subordinate_21_version == "1.00.11"
        assert not device.identity_fields_confirmed(frozenset({"subordinate_21_version"}))
        raise BleakError("offline")

    monkeypatch.setattr("custom_components.ha_govee_led_ble.coordinator.async_establish_ble_connection", reconnect)
    with pytest.raises(BleakError):
        await device._ensure_connected()
    assert device.subordinate_21_version == "1.00.11"
    assert not device.identity_fields_confirmed(frozenset({"subordinate_21_version"}))
    assert video_control_states(device.profile, device)["black_border"] == "supported"
    validate_video_request(device, content())


@pytest.mark.parametrize("model,minimum", [("H6099", 1), ("H6199", 0), ("H8604", 1)])
async def test_saturation_range_at_every_write_entry(hass, monkeypatch, model, minimum) -> None:
    profile = get_profile(model)
    assert profile.video_saturation_min == minimum
    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", model, configuration_url="test")
    device._client = MagicMock(is_connected=True)
    if model == "H6199":
        from tests.test_h6199_capabilities import set_qualified_identity

        set_qualified_identity(device)
    elif model == "H8604":
        device.pact_type, device.pact_code = 2, 1
        device._resolve_device_profile()
        device.subordinate_20_version = "1.00.00"
        device.subordinate_21_version = "1.00.00"
        device._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    device._field_received_at["video_saturation"] = float("inf")
    device.is_on = False
    writer = AsyncMock()
    monkeypatch.setattr(device, "async_write_effect_sequence", writer)
    light = GoveeBLELight(device)
    monkeypatch.setattr(light, "_async_supersede_preview", AsyncMock())
    monkeypatch.setattr(light, "_notify_state_changed", lambda: None)
    monkeypatch.setattr(light, "_refresh_with_retry", AsyncMock(return_value=True))
    authored = replace(content(), model=model, saturation=minimum)
    compiled = compile_video_profile(LibraryItem.new("Saturation", authored), model)
    parsed = parse_command(build_video_mode("movie", True, minimum, False, 50, model), model)
    assert parsed is not None and parsed.body.detail.saturation == minimum
    if minimum:
        with pytest.raises(ValueError, match="saturation"):
            build_video_mode("movie", True, 0, False, 50, model)
        with pytest.raises(EffectValidationError, match="saturation"):
            replace(authored, saturation=0)
        with pytest.raises(ValueError, match="saturation"):
            await apply_active_video_mode(device, mode="movie", requested_values={"saturation": 0}, writer=writer)
        with pytest.raises(ValueError, match="saturation"):
            await async_apply_compiled_profile(device, replace(compiled, saturation=0), writer=writer, verify=False)
        device.video_saturation = 0
        with pytest.raises(ValueError, match="saturation"):
            await light.async_turn_on(effect="Video: Movie", brightness=50)
        light._async_supersede_preview.assert_not_awaited()
        writer.assert_not_awaited()
        assert device.is_on is False and not device._expected_state
    else:

        async def write(packets, **kwargs):
            vars(device).update(kwargs.get("state_values") or {})

        writer.side_effect = write
        monkeypatch.setattr(device, "refresh_state", AsyncMock(return_value=True))
        monkeypatch.setattr(
            device, "async_prepare_static_baseline", AsyncMock(return_value=_known_static_baseline(device))
        )
        device.video_saturation = 0
        await light.async_turn_on(effect="Video: Movie")
        written = [parse_command(packet, model) for call in writer.await_args_list for packet in call.args[0]]
        video = [item for item in written if item is not None and type(item.body).__name__ == "ModeBody"]
        assert len(video) == 1
        assert video[0].body.detail.saturation == 0
    catalogue = MODEL_EFFECT_CATALOGUES[model]
    controls = catalogue.to_dict()["video_controls"]
    assert isinstance(controls, dict) and controls["saturation_min"] == minimum
    assert all(
        template.content.saturation == (100 if minimum else 50)
        for template in catalogue.templates
        if isinstance(template.content, VideoProfile)
    )


def test_effective_saturation_minimum_is_not_a_model_allowlist() -> None:
    authored = replace(content(), model="H6199", saturation=0)
    item = LibraryItem.new("Old range", authored)
    profile = replace(get_profile("H6199"), video_saturation_min=1)
    with pytest.raises(ValueError, match="saturation"):
        compile_video_profile(item, "H6199", profile=profile)
    with pytest.raises(ValueError, match="saturation"):
        validate_video_request(SimpleNamespace(profile=profile), authored)


@pytest.mark.parametrize("model,accepted", [("H6099", False), ("H6199", True)])
def test_zero_saturation_readback_keeps_sibling_video_fields(hass, model, accepted) -> None:
    packet = frame("aa0500010800010237" if model == "H6099" else "aa05000001000137")
    decoded = decode_status_frame(packet, model)
    assert decoded is not None
    parsed = parse_color_mode(decoded.generated, model)
    assert parsed.mode is ParsedMode.VIDEO and parsed.video_mode == "game"
    assert parsed.video_saturation == (0 if accepted else None)
    device = GoveeBLECoordinator(hass, "11:22:33:44:55:66", model, configuration_url="test")
    if model == "H6199":
        from tests.test_h6199_capabilities import set_qualified_identity

        set_qualified_identity(device)
    device._notify_callback(None, bytearray(packet))
    assert device.video_mode == "game" and device.video_full_screen is False
    assert device.video_sound_effects is True
    assert device.video_saturation == (0 if accepted else 100)
    assert ("video_saturation" in device._field_revisions) is accepted
    assert device._field_revisions["video_mode"] > 0
