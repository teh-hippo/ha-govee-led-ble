"""Invariants that hold a profile's declarations against the wire grammar it routes to.

Every check here exists because the suite once passed while the thing it checks was broken.
A profile can declare a capability the grammar cannot express, and nothing fails until a real
device answers: the reply parses as raw bytes, a reader reaches for a field, and the exception
lands inside the BLE notification callback where it is swallowed. These tests do on every
profile what only hardware used to do.
"""

from collections.abc import Callable
from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.ha_govee_led_ble import generated_protocol_adapter as a
from custom_components.ha_govee_led_ble import protocol_core, protocol_music_params
from custom_components.ha_govee_led_ble import switch as switch_platform
from custom_components.ha_govee_led_ble.const import (
    KELVIN_RANGE_1000_10000,
    MODEL_PROFILES,
    WHOLE_BULB_GRAMMARS,
    LightSource,
    ModelProfile,
    ReadDomain,
    device_profile,
)
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_expectations import expectations_from_packet
from custom_components.ha_govee_led_ble.coordinator_status import (
    _STATUS_DOMAIN_NAMES,
    ParsedMode,
    ParsedStatusEnvelope,
    parse_color_mode,
    status_is_authorized,
)
from custom_components.ha_govee_led_ble.coordinator_status import (
    decode_status_frame as decode_single_status_frame,
)
from custom_components.ha_govee_led_ble.light_commands import (
    build_color_rgb,
    build_color_temp,
    build_segment_brightness,
    build_segment_color,
    build_segment_color_temp,
)
from custom_components.ha_govee_led_ble.low_blue_light import build_query as build_low_blue_light_query
from custom_components.ha_govee_led_ble.low_blue_light import parse_setting
from custom_components.ha_govee_led_ble.music_commands import (
    prepare_music_profile_writes,
    prepare_music_request,
)
from custom_components.ha_govee_led_ble.music_protocol import (
    H60b0MusicBody,
    music_code_for,
    music_mode_has_parameter_write,
)
from custom_components.ha_govee_led_ble.music_semantics import (
    music_parameters_available,
    music_variant,
)
from custom_components.ha_govee_led_ble.native_scenes import build_native_scene_packets
from custom_components.ha_govee_led_ble.protocol_semantics import ParsedProtocolStatus
from custom_components.ha_govee_led_ble.scenes import (
    MODEL_SCENES,
    SceneEntry,
    scene_key_for_code,
    scene_selector_code,
    scene_supported,
)
from custom_components.ha_govee_led_ble.transport import fragment_a3, reassemble_a3, xor_checksum


def _xor(frame: bytes) -> bytes:
    return frame + bytes([xor_checksum(frame)])


def _status(domain: int, body: bytes = b"", *, profile: ModelProfile | None = None) -> bytes:
    if profile is not None and profile.bulk_status_grammar and domain == 0x05:
        record = bytes([domain, len(body)]) + body
        assert len(record) <= 12
        return _xor(b"\xac\x00\x01\x00" + bytes([len(record)]) + b"\x03\x00" + record.ljust(12, b"\x00"))
    return _xor(bytes([0xAA, domain]) + body.ljust(17, b"\x00"))


def _parse_status(frame: bytes, model: str, profile: ModelProfile):
    if a.is_bulk_status_frame(frame, profile):
        result = a.BulkStatusCollector(profile.bulk_status_grammar).feed(frame)
        assert result.rejection is None and result.parsed is not None
        assert len(result.parsed.records) == 1
        return protocol_core.ProtocolParseResult(result.parsed.records[0], result.parser, None)
    return a.parse_status_result(frame, model, profile=profile)


def decode_status_frame(frame: bytes, model: str, *, profile: ModelProfile):
    if a.is_bulk_status_frame(frame, profile):
        record = _parse_status(frame, model, profile).parsed
        return ParsedStatusEnvelope(ReadDomain.COLOUR_MODE, int(record.domain), record._raw_body, record)
    return decode_single_status_frame(frame, model, profile=profile)


def _consume_status(coordinator: GoveeBLECoordinator, frame: bytes) -> None:
    if a.is_bulk_status_frame(frame, coordinator.profile) and coordinator._bulk_collector is None:
        coordinator._bulk_collector = a.BulkStatusCollector(coordinator.profile.bulk_status_grammar)
        coordinator._bulk_query_incomplete = True
    coordinator._notify_callback(None, bytearray(frame))


def _qualified_coordinator(hass, model: str, profile: ModelProfile) -> GoveeBLECoordinator:
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", model, configuration_url="http://x")
    coordinator.profile = profile
    if profile.configured_string_scene_geometry and profile.physical_ic_count in {15, 30}:
        coordinator.configured_strings = profile.physical_ic_count // profile.bulbs_per_string
        coordinator._configured_strings_confirmed = True
    coordinator._confirmed_identity_fields.update(
        profile.profile_identity_fields | profile.effect_identity_fields | profile.scene_identity_fields
    )
    if MODEL_PROFILES[model].requires_pact_confirmation:
        coordinator._confirmed_identity_fields.add("pact")
    return coordinator


def _qualify_segment_observation(coordinator: GoveeBLECoordinator, profile: ModelProfile) -> None:
    if profile.configured_string_counts:
        coordinator._configured_strings_confirmed = True
        coordinator._segment_query_generation = coordinator._profile_generation
    elif profile.segment_count_ic_divisor is not None:
        assert profile.physical_ic_count is not None
        _consume_status(coordinator, _status(0x40, profile.physical_ic_count.to_bytes(2, "big")))


def _bar_profile(command_operations: frozenset[str] | None) -> ModelProfile:
    return ModelProfile(
        "Synthetic bar profile",
        command_grammar="H6046",
        command_ack_grammar="H6046",
        command_operations=command_operations,
        status_grammar="H6046",
        setting_grammar="H6046",
        boolean_controls=frozenset({"left_bar_enabled", "right_bar_enabled"}),
        light_sources=(
            LightSource("left_bar", "left_bar_enabled", (1,)),
            LightSource("right_bar", "right_bar_enabled", (2,)),
        ),
        segment_count=2,
    )


def _bar_packet(profile: ModelProfile, operation: str) -> bytes:
    if operation == "bar_enable":
        return a.build_boolean_control(
            "left_bar_enabled",
            True,
            "synthetic",
            profile=profile,
            sibling_enabled=False,
            native_mask=0x80,
        )
    assert operation == "swap_bars"
    return a.build_swap_bars(profile)


# Runtime qualification contexts that produce distinct effective profiles through device_profile().
_QUALIFIED_CONTEXTS: tuple[tuple[str, str, int | None, int | None, str | None, str | None], ...] = (
    ("H618A-bootstrap", "H618A", None, None, None, None),
    ("H618A-legacy", "H618A", 2, 1, "1.05.99", "1.00.02"),
    ("H618A-pact3-readback", "H618A", 3, 1, "1.00.11", "3.08.01"),
    ("H6093-original", "H6093", 1, 1, "1.00.16", "3.03.02"),
    ("H6093-expanded-pact1", "H6093", 1, 2, "1.00.16", "3.03.02"),
    ("H619A-bootstrap", "H619A", None, None, None, None),
    ("H619A-legacy", "H619A", 2, 1, "1.05.99", "1.00.02"),
    ("H60B0-bootstrap", "H60B0", None, None, None, None),
    ("H60B0-pact1", "H60B0", 1, 1, "1.00.12", "3.05.01"),
    ("H60B0-pact2", "H60B0", 1, 2, "1.00.12", "3.05.01"),
    ("H60B0-pact3", "H60B0", 1, 3, "1.00.12", "3.05.01"),
    ("H605C-bootstrap", "H605C", None, None, None, None),
    ("H605C-group-v2", "H605C", 1, 2, "1.01.00", "3.02.01"),
    ("H607C-bootstrap", "H607C", None, None, None, None),
    ("H6072-bootstrap", "H6072", None, None, None, None),
    ("H6072-legacy", "H6072", 1, 1, "1.00.10", None),
    ("H6072-new-scenes-old-static", "H6072", 1, 1, "1.01.00", "1.00.00"),
    ("H6072-new-static-old-scenes", "H6072", 1, 1, "1.00.11", "1.00.01"),
    ("H6072-new-static-and-scenes", "H6072", 1, 1, "1.01.00", "1.00.01"),
    ("H6072-pact1-companions", "H6072", 1, 1, "1.03.00", "1.00.01"),
    ("H6072-companions-unknown-static", "H6072", 1, 1, "1.03.00", None),
    ("H6072-low-blue-unknown-static", "H6072", None, None, "2.04.07", None),
    ("H6072-low-blue-legacy-static", "H6072", 2, 1, "2.04.07", "1.00.00"),
    ("H6046-unqualified", "H6046", None, None, None, None),
    ("H6053-bootstrap", "H6053", None, None, None, None),
    ("H6053-pact1-identity-pending", "H6053", 1, 1, None, None),
    ("H6053-pact2-identity-pending", "H6053", 2, 1, None, None),
    ("H6053-pact1-legacy-static", "H6053", 1, 1, "1.00.11", "1.00.00"),
    ("H6053-pact2-legacy-static", "H6053", 2, 1, "1.00.12", "0.99.99"),
    ("H6053-pact1-modern-static", "H6053", 1, 1, "1.00.12", "1.00.00"),
    ("H6053-pact2-modern-scenes", "H6053", 2, 1, "1.01.00", "1.00.00"),
    ("H6053-pact1-reported-firmware", "H6053", 1, 1, "1.08.05", "1.00.00"),
    ("H6053-pact2-expanded-music", "H6053", 2, 1, "1.08.00", "2.00.00"),
    ("H60A1-2200k", "H60A1", None, None, None, "1.04.02"),
    ("H60A1-segmented", "H60A1", 1, 1, "1.02.20", "1.04.03"),
    ("H60A1-segmented-2200k", "H60A1", 2, 1, "1.02.20", "1.04.02"),
    ("H60A6-pact-1-1", "H60A6", 1, 1, None, None),
    ("H60A6-pact-1-2", "H60A6", 1, 2, None, None),
    ("H60A6-unqualified", "H60A6", None, None, None, None),
    ("H60A6-pact-1-4", "H60A6", 1, 4, None, None),
    ("H6076-unqualified", "H6076", None, None, None, None),
    ("H6076-pact1-unidentified-fw", "H6076", 1, 1, None, None),
    ("H6076-pact1-legacy-music", "H6076", 1, 1, "1.01.00", "3.01.01"),
    ("H6076-pact2-legacy-music", "H6076", 2, 1, "1.01.00", "3.01.01"),
    ("H6076-pact2-music", "H6076", 2, 1, "1.04.05", "3.05.00"),
    ("H6097-bootstrap", "H6097", None, None, None, None),
    ("H6102-bootstrap", "H6102", None, None, None, None),
    ("H6102-pact1-basic", "H6102", 1, 1, None, None),
    ("H6102-pact1-intermediate-selector-scenes", "H6102", 1, 1, "1.03.01", "1.00.03"),
    ("H6102-pact1-intermediate-uploaded-scenes", "H6102", 1, 1, "1.04.00", "1.00.03"),
    ("H6102-pact1-intermediate-expanded-music", "H6102", 1, 1, "1.07.00", "1.00.02"),
    ("H6102-pact1-extended", "H6102", 1, 1, "1.06.00", "1.00.03"),
    ("H6102-pact1-extended-expanded-music", "H6102", 1, 1, "1.08.08", "1.00.03"),
    ("H6102-pact10-basic", "H6102", 10, 1, None, None),
    ("H6102-pact10-basic-limit", "H6102", 10, 1, "3.00.00", "3.01.01"),
    ("H6125-power-only", "H6125", None, None, None, None),
    ("H6117-bootstrap", "H6117", None, None, None, None),
    ("H6117-whole-device", "H6117", 1, 1, "1.03.17", "1.00.01"),
    ("H6117-first-segments", "H6117", 1, 1, "1.03.18", "1.00.01"),
    ("H6117-intermediate", "H6117", 1, 1, "1.05.99", "1.00.02"),
    ("H6117-extended", "H6117", 1, 1, "1.06.00", "1.00.02"),
    ("H6117-owner-candidate", "H6117", 1, 1, "1.08.06", "1.00.02"),
    ("H6117-modern-whole-device", "H6117", 2, 1, "1.03.17", "1.00.01"),
    ("H6117-modern-legacy-rgb", "H6117", 2, 1, "1.03.18", "1.00.01"),
    ("H6117-modern-legacy-rgb-uploaded-scenes", "H6117", 2, 1, "1.05.99", "1.00.02"),
    ("H6117-modern-raw-register", "H6117", 2, 1, "1.08.06", "1.00.02"),
    ("H6117-bk-basic", "H6117", 2, 1, "2.03.99", "2.01.01"),
    ("H6117-bk-expanded", "H6117", 2, 1, "2.04.00", "2.01.01"),
    ("H6125-legacy", "H6125", 1, 1, "1.00.11", "1.00.01"),
    ("H6125-intermediate-selector-scenes", "H6125", 1, 1, "1.03.01", "1.00.04"),
    ("H6125-intermediate-uploaded-scenes", "H6125", 1, 1, "1.04.08", "1.00.04"),
    ("H6125-current-basic-music", "H6125", 1, 2, "1.06.00", "1.00.03"),
    ("H6125-hw-1.00.03", "H6125", 1, 2, "1.07.00", "1.00.03"),
    ("H6125-hw-1.00.04", "H6125", 1, 2, "1.07.01", "1.00.04"),
    ("H6125-modern-basic-music", "H6125", 10, 1, "2.03.99", "2.01.01"),
    ("H6125-modern-full", "H6125", 10, 2, "3.04.37", "3.01.10"),
    ("H6127-bootstrap", "H6127", None, None, None, None),
    ("H6127-original", "H6127", 1, 1, "1.01.15", "1.00.01"),
    ("H6127-inline-diy", "H6127", 1, 1, "1.01.16", "1.00.01"),
    ("H6127-uploaded-diy", "H6127", 1, 1, "1.01.20", "1.00.01"),
    ("H6127-selector-scenes", "H6127", 1, 1, "1.03.01", "1.00.01"),
    ("H6127-reported-revision", "H6127", 1, 1, "1.05.01", "1.00.01"),
    ("H6127-v1-scenes-v0-preparation", "H6127", 1, 2, "1.06.00", "1.00.02"),
    ("H6127-extended", "H6127", 1, 2, "1.06.00", "1.00.03"),
    ("H6127-expanded-music", "H6127", 1, 2, "1.07.00", "1.00.04"),
    ("H6127-modern-basic", "H6127", 10, 1, "2.03.99", "2.01.01"),
    ("H6127-modern-expanded", "H6127", 10, 2, "3.01.00", "3.01.01"),
    ("H6138-bootstrap", "H6138", None, None, None, None),
    ("H6138-owner-revision", "H6138", None, None, "1.07.02", "1.00.01"),
    ("H6139-bootstrap", "H6139", None, None, None, None),
    ("H6139-firmware-pending", "H6139", 10, 1, None, "2.01.01"),
    ("H6139-original", "H6139", None, None, "1.02.99", "1.00.01"),
    ("H6139-rgb-scenes", "H6139", 1, 1, "1.03.00", "1.00.01"),
    ("H6139-owner-revision", "H6139", None, None, "1.07.02", "1.00.01"),
    ("H6139-modern-basic", "H6139", 10, 1, "2.03.99", "2.01.01"),
    ("H6139-modern-palette", "H6139", 10, 2, "2.04.00", "2.01.01"),
    ("H6159-bootstrap", "H6159", None, None, None, None),
    ("H6159-original", "H6159", None, None, "1.02.02", "1.00.01"),
    ("H6159-mixed", "H6159", None, None, "1.02.03", "1.00.01"),
    ("H6159-rgb-scenes", "H6159", 1, 1, "1.03.00", "1.00.01"),
    ("H6159-owner-revision", "H6159", 1, 1, "1.07.02", "1.00.02"),
    ("H6159-modern-basic", "H6159", 2, 1, "2.03.99", "2.01.01"),
    ("H6159-modern-palette", "H6159", 2, 1, "2.04.00", "2.01.01"),
    ("H6182-bootstrap", "H6182", None, None, None, None),
    ("H6182-hardware-only", "H6182", 1, 1, None, "1.00.01"),
    ("H6182-later-hardware-only", "H6182", 2, 1, None, "2.01.01"),
    ("H6182-later-local-scenes", "H6182", 2, 1, "1.02.99", "2.01.01"),
    ("H6182-later-rgb-scenes", "H6182", 2, 1, "1.03.00", "2.01.01"),
    ("H6182-later-palette-music", "H6182", 2, 1, "2.04.00", "2.01.01"),
    ("H6195-bootstrap", "H6195", None, None, None, None),
    ("H6195-owner-revision", "H6195", None, None, "1.07.01", "1.00.01"),
    ("H6195-pact1", "H6195", 1, 1, "1.07.01", "1.00.01"),
    ("H6199-pact1", "H6199", 1, 1, None, None),
    ("H6179-unqualified", "H6179", None, None, None, None),
    ("H6179-newer", "H6179", 10, 1, None, None),
    ("H6181-legacy", "H6181", None, None, "1.03.00", "1.00.03"),
    ("H6181-later-static-scenes", "H6181", 10, 1, "1.02.99", "1.00.03"),
    ("H6181-later-rgb-scenes", "H6181", 10, 1, "1.03.00", "1.00.03"),
    ("H6181-later-raw-register", "H6181", 10, 3, "1.03.00", "1.00.03"),
    ("H6199-pact1-new-group", "H6199", 1, 1, "1.09.00", "3.02.01"),
    ("H6199-pact2-baseline-group", "H6199", 2, 1, None, None),
    ("H6199-unqualified-group", "H6199", None, None, None, None),
    ("H7020-unqualified", "H7020", None, None, None, None),
    ("H705A-refresh", "H705A", 1, 1, None, None),
    ("H705A-strings", "H705A", 1, 2, None, None),
)


def _effective_profiles() -> tuple[tuple[str, str, ModelProfile], ...]:
    cases: list[tuple[str, str, ModelProfile]] = [
        (model, model, profile) for model, profile in sorted(MODEL_PROFILES.items())
    ]
    seen = {(model, profile) for _, model, profile in cases}
    for case_id, model, pact_type, pact_code, firmware, hardware in _QUALIFIED_CONTEXTS:
        profile = device_profile(model, pact_type, pact_code, firmware=firmware, hardware=hardware)
        if (model, profile) not in seen:
            seen.add((model, profile))
            cases.append((case_id, model, profile))
    return tuple(cases)


_EFFECTIVE_PROFILES = _effective_profiles()


@pytest.mark.parametrize("model", ["H6093", "H60A6", "H60B0"])
@pytest.mark.parametrize("subtype", [0x02, 0x04])
def test_native_codec_rejects_unregistered_upload_subtypes(model: str, subtype: int) -> None:
    with pytest.raises(ValueError, match="does not support this operation|outside profile"):
        a.require_profile_packet(fragment_a3(subtype, b"\0")[0], MODEL_PROFILES[model])


_STATUS_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.status_grammar is not None
)

# Raw MODEL_PROFILES["H6125"] is a static template without a brightness register range; runtime
# coordinators always resolve H6125 through device_profile() to power-only or a ranged profile.
_RUNTIME_STATUS_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.status_grammar is not None and profile is not MODEL_PROFILES["H6125"]
)

_SEGMENT_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.supports_segments and profile.can_read(ReadDomain.SEGMENTS) and profile.status_grammar is not None
)

_SCALAR_WHITE_BALANCE_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.supports_white_balance_readback and profile.video_white_balance_representation == "scalar"
)

_COMMAND_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.command_grammar is not None and profile is not MODEL_PROFILES["H6125"]
)

_VIDEO_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.supports_video_mode
)

_MUSIC_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.music_modes and profile is not MODEL_PROFILES["H6125"]
)

_MUSIC_READBACK_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.music_modes
    and profile.supports_color_mode_readback
    and not profile.music_readback_ambiguous
    and profile is not MODEL_PROFILES["H6125"]
)

_SCENE_PROFILES = tuple(
    pytest.param(model, qualified_profile, id=qualified_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.supports_scenes and profile is not MODEL_PROFILES["H6125"]
    for qualified_id, qualified_profile in (
        (
            (f"{case_id}-15", replace(profile, segment_count=15, physical_ic_count=15)),
            (f"{case_id}-30", replace(profile, segment_count=30, physical_ic_count=30)),
        )
        if profile.configured_string_scene_geometry
        else ((case_id, profile),)
    )
)

_DIY_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.supports_custom_effects
    and profile.effect_readback == "diy_code_only"
    and profile.diy_upload_transport != "single"
    and profile is not MODEL_PROFILES["H6125"]
)

_COLOUR_MODE_READBACK_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.supports_color_mode_readback and profile is not MODEL_PROFILES["H6125"]
)

_BOOLEAN_CONTROL_PROFILES = tuple(
    pytest.param(model, profile, id=case_id)
    for case_id, model, profile in _EFFECTIVE_PROFILES
    if profile.boolean_controls and profile is not MODEL_PROFILES["H6125"]
)


def _status_root_type(profile: ModelProfile):
    assert profile.status_grammar in protocol_core._STATUS_ROOTS
    return protocol_core._STATUS_ROOTS[profile.status_grammar][1]


def _status_color_mode_enum(profile: ModelProfile):
    if profile.status_grammar == "H1A43":
        return protocol_core.H1a42StatusReply.ColorMode
    if profile.status_grammar == "H6139":
        return protocol_core.H6159StatusReply.ColorMode
    if profile.status_grammar == "H6093":
        return protocol_core.H600aStatusReply.ColorMode
    if profile.status_grammar == "H6046":
        return protocol_core.H6046CommandWrite.ModeSel
    if profile.bulk_status_grammar == "H1771":
        return protocol_core.H1771StatusReply.ModeCode
    if profile.bulk_status_grammar:
        return protocol_core.H60aBulk.Mode
    if profile.status_grammar == "H6097":
        return protocol_core.H6099StatusReply.ModeSel
    root_type = _status_root_type(profile)
    return getattr(
        root_type,
        "ColorMode",
        getattr(root_type, "ModeSel", getattr(root_type, "ModeSelector", protocol_core.H6102StatusReply.ColorMode)),
    )


def _status_music_enum(profile: ModelProfile):
    if profile.status_grammar == "H1A43":
        return protocol_core.H1a42StatusReply.MusicMode
    if profile.status_grammar == "H6199-Pact1":
        return protocol_core.H6199Pact1WireWrite.MusicMode
    if profile.status_grammar == "H1AB2":
        return protocol_core.H1ab2MusicWrite.MusicMode
    if profile.status_grammar in {"H6139", "H6159", "H6182"}:
        return protocol_core.H6159WireWrite.MusicMode
    if profile.status_grammar == "H60B0":
        return H60b0MusicBody.MusicMode
    if profile.status_grammar == "H60B2":
        return protocol_core.H60b2MusicBody.MusicMode
    if profile.status_grammar == "H1771":
        return protocol_core.H1771MusicBody.MusicMode
    if profile.status_grammar == "H607C":
        return protocol_core.H607cMusicWrite.MusicMode
    if profile.status_grammar == "H705A":
        return protocol_core.H705aMusicWrite.MusicMode
    if profile.status_grammar in {"H6046", "H6053", "H6053-legacy"}:
        return protocol_core.H6046CommandWrite.MusicMode
    if profile.status_grammar == "H6097":
        return protocol_core.H6097MusicWrite.MusicMode
    if profile.status_grammar in {"H6072", "H6076"}:
        return protocol_core.H6076MusicWrite.MusicMode
    if profile.status_grammar in {"H6125-intermediate", "H6127-intermediate", "H6127"}:
        return protocol_core.H6125StatusReply.MusicMode
    root_type = _status_root_type(profile)
    return getattr(root_type, "MusicMode", getattr(root_type, "MusicEffect", protocol_core.GoveeCommon.MusicMode))


def _segment_domain_byte(profile: ModelProfile) -> int:
    if profile.status_grammar == "H6053-legacy":
        return 0x05
    root_type = _status_root_type(profile)
    domain_enum = getattr(root_type, "AaDomain", getattr(root_type, "StatusDomain", None))
    assert domain_enum is not None
    return int(domain_enum["segments" if "segments" in domain_enum.__members__ else "legacy_segments"])


def _segment_pages(profile: ModelProfile) -> list[bytes]:
    """Full segment pages: segment 0 is a real black/off record, remaining meaningful
    records carry distinct R/G/B channels, and unused slots are zero-filled."""
    domain_byte = _segment_domain_byte(profile)
    if domain_byte == 0x05:
        return [_status(0x05, bytes.fromhex("0d00000000000203040000"))]
    rgb_only = domain_byte == 0xA2
    pages = []
    for group in range(1, profile.segment_group_count + 1):
        offset = (group - 1) * profile.segment_group_size
        meaningful = min(profile.segment_group_size, profile.segment_count - offset)
        records = b""
        for index in range(profile.segment_group_size):
            segment = offset + index
            if index >= meaningful or segment == 0:
                records += bytes(3 if rgb_only else 4)
            elif rgb_only:
                records += bytes([segment + 1, segment + 2, segment + 3])
            else:
                records += bytes([50 + segment, segment + 1, segment + 2, segment + 3])
        body = bytes([group]) + records
        pages.append(_status(domain_byte, body))
    return pages


def _status_frames_for_domain(domain: ReadDomain, model: str, profile: ModelProfile) -> tuple[bytes, ...]:
    if profile.bulk_status_grammar == "H1771" and domain in {
        ReadDomain.FIRMWARE,
        ReadDomain.HARDWARE,
        ReadDomain.WIRELESS_FIRMWARE,
        ReadDomain.WIRELESS_HARDWARE,
    }:
        main = domain in {ReadDomain.FIRMWARE, ReadDomain.HARDWARE}
        record = bytes.fromhex("07111001020304050607080302180301010000" if main else "070d11010203040506010009010204")
        return (
            _xor(bytes.fromhex(f"ac000200{len(record) - 12:02x}0300") + record[:12]),
            _xor(bytes.fromhex("acff") + record[12:].ljust(17, b"\x00")),
        )
    if domain is ReadDomain.POWER:
        if profile.status_grammar == "H6093":
            return (_status(0x34, b"\x40\x32\x00\x00\x32"),)
        return (_status(0x01, b"\x01"),)
    if domain is ReadDomain.BRIGHTNESS:
        return (_status(0x04, b"\x32"),)
    if domain in {ReadDomain.COLOUR_MODE, ReadDomain.MODE}:
        if profile.status_grammar == "H601C":
            return (_status(0x05, bytes.fromhex("0dff00000000000000")),)
        if profile.status_grammar == "H6199-Pact1":
            return (_status(0x05, bytes.fromhex("0b00")),)
        return (_status(0x05, bytes.fromhex("0a2003"), profile=profile),)
    if domain is ReadDomain.FIRMWARE:
        return (bytes.fromhex("aa06332e30322e3234000000000000000000009b"),)
    if domain is ReadDomain.HARDWARE:
        if model == "H6199":
            return (bytes.fromhex("aa0703332e30322e30310000000000000000009e"),)
        return (bytes.fromhex("aa0703332e30312e30310000000000000000009d"),)
    if domain is ReadDomain.PACT:
        return (_status(0xEF, b"\x00\x01\x02"),)
    if domain is ReadDomain.SUBORDINATE_20:
        return (_status(0x20, b"1.03.00\x00"),)
    if domain is ReadDomain.SUBORDINATE_21:
        return (_status(0x21, b"1.00.33\x00"),)
    if domain is ReadDomain.DISPLAY_SETTING:
        frames: list[bytes] = []
        if profile.supports_white_balance_readback:
            if profile.video_white_balance_representation == "scalar":
                frames.append(_status(0xA9, bytes([0x06, 0x01, 0x32])))
            else:
                frames.append(_status(0xA9, bytes([0x00, 0x06, 0x01, 0x10, 0x03, 0x01, 0x15, 0x05])))
        if profile.supports_blank_screen:
            frames.append(
                _status(
                    0xA9,
                    bytes([0x0C, 0x03, 0x01, 0x78, 0x00])
                    if profile.blank_screen_representation == "hdmi"
                    else bytes([0x0A, 0x06, 0x01, 0x02, 0x0A, 0x00, 0x78, 0x00]),
                )
            )
        if any(condition.control == "saturation_register" for condition in profile.video_firmware_conditions):
            frames.append(_status(0xA9, bytes([0x0E, 0x01, 0x64])))
        if profile.supports_black_border:
            frames.append(_status(0xA9, bytes([0x0B, 0x01, 0x01])))
        return tuple(frames)
    if domain is ReadDomain.RELATIVE_BRIGHTNESS:
        return (_status(0xAE, bytes([0x01, len(profile.video_brightness_zones), 10, 20, 30, 40, 0, 0])),)
    if domain is ReadDomain.SEGMENTS:
        return tuple(_segment_pages(profile))
    if domain is ReadDomain.CONFIGURED_STRINGS:
        return (_status(0x0F, bytes((profile.configured_string_counts[0],))),)
    if domain is ReadDomain.PHYSICAL_IC_COUNT:
        count = profile.physical_ic_capacity or 50
        return (_status(0x40, count.to_bytes(2, "big")),)
    if domain is ReadDomain.INSTALLATION_DIRECTION:
        return (_status(0x30, b"\x02"),)
    if domain is ReadDomain.CAMERA_HEALTH:
        return (_status(0x32, b"\x01"),)
    if domain is ReadDomain.LOW_BLUE_LIGHT:
        return (_status(0xBA, bytes.fromhex("0101255650")),)
    raise AssertionError(f"no representative status frame defined for {domain}")


def test_every_registered_model_is_covered_by_effective_profiles() -> None:
    """No registered SKU in MODEL_PROFILES or qualified context may be silently omitted."""
    covered = {model for _, model, _ in _EFFECTIVE_PROFILES}
    assert covered == set(MODEL_PROFILES)
    for _case_id, model, pact_type, pact_code, firmware, hardware in _QUALIFIED_CONTEXTS:
        profile = device_profile(model, pact_type, pact_code, firmware=firmware, hardware=hardware)
        assert any(
            case_model == model and case_profile == profile for _, case_model, case_profile in _EFFECTIVE_PROFILES
        )
    assert len(_SEGMENT_PROFILES) >= 10
    h6125_grammars = {
        profile.status_grammar
        for _, model, profile in _EFFECTIVE_PROFILES
        if model == "H6125" and profile.status_grammar is not None
    }
    assert h6125_grammars == {"H6125", "H6125-legacy", "H6125-intermediate", "H6125-modern"}


@pytest.mark.parametrize(("model", "profile"), _STATUS_PROFILES)
def test_every_claimed_read_domain_has_a_typed_body(model: str, profile: ModelProfile) -> None:
    """A claimed domain whose body falls through to raw bytes is the `.text`/`.value` bug:
    the reply parses, the reader reaches for a field, and AttributeError is raised inside the
    notification callback, losing the notification rather than degrading."""
    assert profile.status_grammar in protocol_core._STATUS_ROOTS, (
        f"{model} status_grammar {profile.status_grammar} is unrouted"
    )
    expected_parser = protocol_core._STATUS_ROOTS[profile.status_grammar][0]
    for domain in sorted(profile.read_domains, key=lambda d: d.value):
        frames = _status_frames_for_domain(domain, model, profile)
        assert frames, f"{model} claims {domain.value} but has no representative status frames"
        if profile.bulk_status_grammar == "H1771" and domain in {
            ReadDomain.FIRMWARE,
            ReadDomain.HARDWARE,
            ReadDomain.WIRELESS_FIRMWARE,
            ReadDomain.WIRELESS_HARDWARE,
        }:
            collector = a.BulkStatusCollector("H1771")
            for frame in frames:
                raw = collector.feed(frame)
            assert raw.parsed is not None and raw.rejection is None
            assert raw.parsed.records[0].domain.name == "identity"
            assert not isinstance(raw.parsed.records[0].body.detail, bytes)
            continue
        for frame in frames:
            raw = _parse_status(frame, model, profile)
            assert raw.rejection is None and raw.parsed is not None, (
                f"{model} ({profile.name}) rejected {domain.value} frame: {raw.rejection}"
            )
            parser = (
                f"{(profile.bulk_status_grammar or '').lower()}_bulk.payload"
                if a.is_bulk_status_frame(frame, profile)
                else expected_parser
            )
            if domain is ReadDomain.LOW_BLUE_LIGHT:
                parser = "h6072_low_blue_light"
            assert raw.parser == parser
            assert not isinstance(raw.parsed.body, (bytes, bytearray)), (
                f"{model} ({profile.name}) leaves {domain.value} as raw bytes in {expected_parser}"
            )
            decoded = decode_status_frame(frame, model, profile=profile)
            assert decoded is not None
            expected_domain = (
                ReadDomain.COLOUR_MODE
                if domain is ReadDomain.SEGMENTS and profile.status_grammar == "H6053-legacy"
                else domain
            )
            assert decoded.domain is expected_domain and decoded.raw_domain == (
                int(raw.parsed.domain) if a.is_bulk_status_frame(frame, profile) else frame[1]
            )
            if profile.status_grammar == "H6179":
                assert isinstance(decoded.generated, ParsedProtocolStatus) and decoded.generated.values
            elif domain is ReadDomain.FIRMWARE:
                assert decoded.generated.body.text == "3.02.24"
            elif domain is ReadDomain.HARDWARE:
                assert decoded.generated.body.text == ("3.02.01" if model == "H6199" else "3.01.01")


@pytest.mark.parametrize(("model", "profile"), _SEGMENT_PROFILES)
def test_declared_segment_paging_matches_the_grammar_it_reads_through(model: str, profile: ModelProfile) -> None:
    """A profile can declare a page shape its status root does not read, and nothing fails
    until a device answers: the pages are discarded, segment state never leaves "optimistic",
    and every segment service then reports failure after the write has already applied."""
    pages = _segment_pages(profile)
    assert len(pages) == profile.segment_group_count > 0
    for group, page in enumerate(pages, start=1):
        result = a.parse_status_result(page, model, profile=profile)
        assert result.parsed is not None, (
            f"{model} ({profile.name}) page {group} is rejected by its {profile.status_grammar} root "
            f"({getattr(result.rejection, 'value', None)}): the profile declares "
            f"{profile.segment_count} segments at {profile.segment_group_size} a page"
        )
        body = result.parsed.body
        if profile.status_grammar == "H6053-legacy":
            assert len(body.detail.sources) == profile.segment_count
            assert len(parse_color_mode(result.parsed, model, profile=profile).segment_colors) == profile.segment_count
            continue
        offset = (group - 1) * profile.segment_group_size
        meaningful = min(profile.segment_group_size, profile.segment_count - offset)
        capacity = profile.segment_count_capacity or profile.segment_count
        envelope_count = min(profile.segment_group_size, capacity - offset)
        assert int(body.num_segments) == len(body.segments) == envelope_count and meaningful <= envelope_count, (
            f"{model} ({profile.name}) page {group}: root reads {body.num_segments} records "
            f"where the qualified envelope holds {envelope_count} and the installed layout requires {meaningful}"
        )
        if _segment_domain_byte(profile) in {0xA2, 0x05}:
            assert len(body.segments) * 3 + len(body.unknown_tail) == 16
        else:
            assert len(body.segments) * 4 + len(body.unused) == 16


@pytest.mark.parametrize(("model", "profile"), _SEGMENT_PROFILES)
def test_segment_pages_reach_observed_state(hass, model: str, profile: ModelProfile) -> None:
    """The same pages, end to end through the notification path across every segment-capable
    effective profile, including runtime-qualified ceiling and strip profiles."""
    coordinator = _qualified_coordinator(hass, model, profile)
    coordinator._client = MagicMock(is_connected=True)
    _qualify_segment_observation(coordinator, profile)
    coordinator.segment_colors = [(255, 255, 255)] * profile.segment_count
    coordinator.segment_brightness = [100] * profile.segment_count
    for page in _segment_pages(profile):
        coordinator._notify_callback(None, bytearray(page))
    assert coordinator.segment_state_source == "observed", (
        f"{model} ({profile.name}) declares {profile.segment_count} segments at {profile.segment_group_size} a page, "
        f"which its {profile.status_grammar} root does not read back"
    )
    expected_colors = [(0, 0, 0)] + [(index + 1, index + 2, index + 3) for index in range(1, profile.segment_count)]
    expected_brightness = [0] + [50 + index for index in range(1, profile.segment_count)]
    assert coordinator.segment_colors == expected_colors
    if _segment_domain_byte(profile) in {0xA2, 0x05}:
        assert not coordinator.segment_brightness_readable
        assert coordinator.segment_brightness == [100] * profile.segment_count
    else:
        assert coordinator.segment_brightness_readable
        assert coordinator.segment_brightness == expected_brightness


def _query_builders(model: str, profile: ModelProfile) -> dict[ReadDomain, tuple[Callable[[], bytes], ...]]:
    """Every way this profile can ask for a domain, so 'claimed but never asked' or a broken
    sibling display/segment query shows up immediately."""
    display_queries: list[Callable[[], bytes]] = []
    if profile.supports_white_balance_readback:
        display_queries.append(lambda: a.build_white_balance_query(model, profile=profile))
    if profile.supports_blank_screen:
        display_queries.append(lambda: a.build_blank_screen_query(model, profile=profile))
    if profile.supports_black_border:
        display_queries.append(lambda: a.build_black_border_query(model, profile=profile))
    return {
        ReadDomain.POWER: (lambda: a.build_power_query(model, profile=profile),),
        ReadDomain.BRIGHTNESS: (lambda: a.build_brightness_query(model, profile=profile),),
        ReadDomain.COLOUR_MODE: (lambda: a.build_colour_mode_query(model, profile=profile),),
        ReadDomain.MODE: (lambda: a.build_colour_mode_query(model, profile=profile),),
        ReadDomain.FIRMWARE: (
            (lambda: a.build_bulk_status_query(profile, domains=()))
            if profile.bulk_status_grammar == "H1771"
            else (lambda: a.build_firmware_query(model, profile=profile)),
        ),
        ReadDomain.HARDWARE: (
            (lambda: a.build_bulk_status_query(profile, domains=()))
            if profile.bulk_status_grammar == "H1771"
            else (lambda: a.build_hardware_query(model, profile=profile)),
        ),
        ReadDomain.WIRELESS_FIRMWARE: (lambda: a.build_bulk_status_query(profile, domains=()),),
        ReadDomain.WIRELESS_HARDWARE: (lambda: a.build_bulk_status_query(profile, domains=()),),
        ReadDomain.PACT: (lambda: a.build_pact_query(profile),),
        ReadDomain.SUBORDINATE_20: (lambda: a.build_subordinate_query(0x20, model, profile=profile),),
        ReadDomain.SUBORDINATE_21: (lambda: a.build_subordinate_query(0x21, model, profile=profile),),
        ReadDomain.SEGMENTS: tuple(
            (lambda group=group: a.build_segment_query(group, model, profile=profile))
            for group in range(1, profile.segment_group_count + 1)
        ),
        ReadDomain.CONFIGURED_STRINGS: (lambda: a.build_configured_strings_query(profile),),
        ReadDomain.PHYSICAL_IC_COUNT: (lambda: a.build_physical_ic_count_query(model, profile=profile),),
        ReadDomain.DISPLAY_SETTING: tuple(display_queries),
        ReadDomain.RELATIVE_BRIGHTNESS: (lambda: a.build_relative_brightness_query(model, profile=profile),),
        ReadDomain.INSTALLATION_DIRECTION: (lambda: a.build_installation_direction_query(model, profile=profile),),
        ReadDomain.CAMERA_HEALTH: (lambda: a.build_camera_health_query(model, profile=profile),),
        ReadDomain.LOW_BLUE_LIGHT: (lambda: build_low_blue_light_query(profile),),
    }


@pytest.mark.parametrize(("model", "profile"), _STATUS_PROFILES)
def test_every_claimed_read_domain_can_actually_be_asked_for(model: str, profile: ModelProfile) -> None:
    """Every claimed read domain (and every claimed display subsetting or segment group) must
    emit a profile-authorised 20-byte frame that parses through the command grammar's query root."""
    builders = _query_builders(model, profile)
    for domain in sorted(profile.read_domains, key=lambda d: d.value):
        candidates = builders.get(domain)
        assert candidates, f"{model} ({profile.name}) claims {domain.value} but has no query builders"
        for build in candidates:
            query = build()
            assert len(query) == 20 and xor_checksum(query) == 0
            a.require_profile_packet(query, profile)
            if domain is ReadDomain.LOW_BLUE_LIGHT:
                parsed_setting = parse_setting(query, profile, "query")
                assert parsed_setting.parsed is not None and parsed_setting.rejection is None
                assert parsed_setting.parsed.opcode.name == domain.value
                continue
            if a.is_bulk_status_frame(query, profile):
                root = protocol_core.H1771Bulk if profile.bulk_status_grammar == "H1771" else protocol_core.H60aBulk
                bulk_query = root.Query.from_bytes(query)
                bulk_query._read()
                if profile.bulk_status_grammar == "H1771":
                    if domain is ReadDomain.COLOUR_MODE:
                        assert {item.name for item in bulk_query.domains} == a.bulk_status_domains(profile)
                    else:
                        assert domain in {
                            ReadDomain.FIRMWARE,
                            ReadDomain.HARDWARE,
                            ReadDomain.WIRELESS_FIRMWARE,
                            ReadDomain.WIRELESS_HARDWARE,
                        }
                        assert not bulk_query.domains
                    continue
                assert domain in {ReadDomain.COLOUR_MODE, ReadDomain.MODE}
                assert {item.name for item in bulk_query.domains} == a.bulk_status_domains(profile)
                continue
            parsed = protocol_core._parse_xor_frame(query, profile.command_grammar, protocol_core._STATUS_QUERY_ROOTS)
            assert parsed.rejection is None and parsed.parsed is not None, (
                f"{model} ({profile.name}) {domain.value} query rejected by {profile.command_grammar} query root"
            )
            domain_name = getattr(parsed.parsed.domain, "name", "")
            assert (
                _STATUS_DOMAIN_NAMES.get(domain_name) is domain
                or (domain is ReadDomain.MODE and _STATUS_DOMAIN_NAMES.get(domain_name) is ReadDomain.COLOUR_MODE)
                or (
                    domain is ReadDomain.SEGMENTS
                    and profile.status_grammar == "H6053-legacy"
                    and domain_name == "colour_mode"
                )
            )
            transform = (
                profile.status_query_transform or profile.outbound_transform
                if query[:1] == b"\xaa"
                else profile.outbound_transform
            )
            if transform is not None:
                wire = transform(query)
                assert len(wire) == 20 and xor_checksum(wire) == 0
                if wire != query and domain is ReadDomain.SEGMENTS and _segment_domain_byte(profile) == 0xA2:
                    legacy_query = protocol_core.H6125LegacySegmentQuery.from_bytes(wire)
                    legacy_query._read()
                    assert legacy_query.domain.name == "segments"


@pytest.mark.parametrize(("model", "profile"), _RUNTIME_STATUS_PROFILES)
def test_every_claimed_read_domain_is_consumed(hass, model: str, profile: ModelProfile) -> None:
    """Every claimed read domain must reach a handler in `coordinator._notify_callback` and
    advance both domain and field observation revisions."""
    for domain in sorted(profile.read_domains, key=lambda d: d.value):
        coordinator = _qualified_coordinator(hass, model, profile)
        coordinator._client = MagicMock(is_connected=True)
        if domain is ReadDomain.PACT:
            coordinator._notification_token = object()
            coordinator._notify_started_monotonic = 0.0
        if domain is ReadDomain.LOW_BLUE_LIGHT:
            coordinator._confirmed_identity_fields.add("fw_version")
        if profile.configured_string_counts:
            _qualify_segment_observation(coordinator, profile)
        elif domain is ReadDomain.SEGMENTS:
            _qualify_segment_observation(coordinator, profile)
        if domain is ReadDomain.SEGMENTS:
            coordinator._field_revisions.clear()
        coordinator.segment_colors = [(255, 255, 255)] * profile.segment_count
        coordinator.segment_brightness = [100] * profile.segment_count
        for frame in _status_frames_for_domain(domain, model, profile):
            _consume_status(coordinator, frame)
        assert coordinator._domain_revisions.get(domain, 0) > 0, (
            f"{model} ({profile.name}) did not record receipt for {domain.value}"
        )
        assert coordinator._field_revisions or (
            domain is ReadDomain.PHYSICAL_IC_COUNT and coordinator.profile.physical_ic_count == 50
        ), f"{model} ({profile.name}) parsed {domain.value} but observed no state fields"


@pytest.mark.parametrize(("model", "profile"), _SCALAR_WHITE_BALANCE_PROFILES)
def test_scalar_white_balance_readback_has_a_typed_payload(model: str, profile: ModelProfile) -> None:
    """Declaring the scalar representation arms a reader that takes `.value` off the display
    setting payload. Where the root leaves that payload raw the reader raises AttributeError
    inside the BLE notification callback."""
    decoded = decode_status_frame(_status(0xA9, bytes([0x06, 0x01, 0x32])), model, profile=profile)
    assert decoded is not None, f"{model} cannot parse its own `aa a9 06` reply"
    payload = decoded.generated.body.payload
    assert not isinstance(payload, (bytes, bytearray)), (
        f"{model} claims scalar white-balance readback, but its {profile.status_grammar} root "
        f"leaves the setting-6 payload as raw bytes"
    )
    assert int(payload.value) == 0x32


@pytest.mark.parametrize(("model", "profile"), _COMMAND_PROFILES)
def test_every_declared_basic_command_can_be_built_and_parsed(model: str, profile: ModelProfile) -> None:
    """Every profile with a command grammar (including H601C and restricted Pact 1
    profiles) must build valid, profile-authorised basic commands that round-trip through its
    command parser and outbound transform."""
    commands: list[tuple[bytes, str, object]] = [(a.build_power(True, model, profile=profile), "is_on", True)]
    if profile.command_operations is None or "brightness" in profile.command_operations:
        commands.append((a.build_brightness(50, model, profile=profile), "brightness_pct", 50))
    if profile.supports_rgb:
        commands.append((build_color_rgb(10, 20, 30, model, profile=profile), "rgb_color", (10, 20, 30)))
    if profile.supports_color_temperature:
        kelvin = profile.min_color_temp_kelvin
        commands.append((build_color_temp(kelvin, model, profile=profile), "color_temp_kelvin", kelvin))
    if profile.supports_segments:
        commands.append((build_segment_color([profile.segment_count], 10, 20, 30, model, profile=profile), "", None))
        if profile.supports_segment_brightness:
            commands.append((build_segment_brightness([profile.segment_count], 50, model, profile=profile), "", None))
        if profile.supports_segment_color_temperature:
            commands.append(
                (
                    build_segment_color_temp(
                        [profile.segment_count], profile.min_color_temp_kelvin, model, profile=profile
                    ),
                    "",
                    None,
                )
            )
    for packet, expected_field, expected_value in commands:
        assert len(packet) == 20 and xor_checksum(packet) == 0
        a.require_profile_packet(packet, profile)
        parsed = a.parse_command_result(packet, model, profile=profile)
        assert parsed.rejection is None and parsed.parsed is not None
        if expected_field:
            expectations = expectations_from_packet(
                packet, model, static_echoes_color=profile.static_readback_echoes_color, profile=profile
            )
            assert expectations[expected_field] == expected_value
        if profile.outbound_transform is not None:
            wire = profile.outbound_transform(packet)
            assert len(wire) == 20 and xor_checksum(wire) == 0


@pytest.mark.parametrize(("model", "profile"), _VIDEO_PROFILES)
def test_every_declared_video_mode_can_be_built(hass, model: str, profile: ModelProfile) -> None:
    """Every declared video mode must build a profile-authorised command that parses through
    the selected grammar, produces the matching video_mode expectation, and (where colour-mode
    readback is supported) decodes back from its status root."""
    assert profile.video_modes, f"{model} claims video mode without naming any"
    values = (
        {"picture_preset": next(iter(protocol_core.H66a0VideoCommand.PicturePreset.__members__)), "opaque": 0}
        if profile.video_grammar == "H66A0-video"
        else {"left_percent": 10, "top_percent": 20, "right_percent": 30, "bottom_percent": 40}
        if profile.video_grammar == "H605C-video"
        else {}
    )
    saturation = max(50, profile.video_saturation_min)
    for mode in profile.video_modes:
        frame = a.build_video_mode(mode, True, saturation, False, 50, model, values=values, profile=profile)
        assert len(frame) == 20 and xor_checksum(frame) == 0
        a.require_profile_packet(frame, profile)
        if profile.video_grammar == "H66A0-video":
            assert a.parse_video_command(frame, model, profile=profile) is not None
        else:
            parsed = a.parse_command_result(frame, model, profile=profile)
            assert parsed.rejection is None and parsed.parsed is not None
        assert expectations_from_packet(frame, model, profile=profile)["video_mode"] == mode
        if profile.supports_color_mode_readback:
            color_mode_enum = _status_color_mode_enum(profile)
            video_byte = int(color_mode_enum.video)
            if profile.video_grammar == "H66A0-video":
                source_code = int(protocol_core.H66a0VideoCommand.VideoSource[mode])
                preset_code = int(protocol_core.H66a0VideoCommand.PicturePreset[values["picture_preset"]])
                body = bytes([video_byte, source_code, preset_code, saturation, 1, int(values["opaque"]), 50])
            else:
                assert profile.command_grammar is not None
                video_root = (
                    protocol_core.H605cVideoCommand
                    if profile.video_grammar == "H605C-video"
                    else protocol_core._COMMAND_ROOTS[profile.command_grammar][1]
                )
                source_code = int(video_root.VideoSource[mode])
                region_code = int(video_root.VideoRegion.all)
                body = (
                    bytes([video_byte, source_code, region_code, saturation, 1, 2, 50])
                    if profile.video_grammar == "H6099"
                    else bytes([video_byte, region_code, source_code, saturation, 1, 50, 0, 10, 20, 30, 40, 0])
                    if profile.video_grammar == "H605C-video"
                    else bytes([video_byte, region_code, source_code, saturation, 1, 50])
                )
            reply = _status(0x05, body)
            decoded = decode_status_frame(reply, model, profile=profile)
            assert decoded is not None
            parsed_reply = parse_color_mode(decoded.generated, model, profile=profile)
            assert parsed_reply.mode is ParsedMode.VIDEO and parsed_reply.video_mode == mode
            coordinator = _qualified_coordinator(hass, model, profile)
            coordinator._notify_callback(None, bytearray(reply))
            assert coordinator.color_mode is ParsedMode.VIDEO and coordinator.video_mode == mode


def _needs_ic_context(profile: ModelProfile) -> bool:
    return profile.physical_ic_count is None and any(
        variant.requires_physical_ic_count or any(spec.requires_physical_ic_count for spec in variant.parameters)
        for variant in profile.music_variants
    )


@pytest.mark.parametrize(("model", "profile"), _MUSIC_PROFILES)
def test_every_advertised_music_mode_has_a_way_to_be_applied(model: str, profile: ModelProfile) -> None:
    """Every advertised music mode must produce valid power, selector, and (when available)
    companion upload packets that round-trip through their selected Kaitai codecs."""
    contexts = (profile, replace(profile, physical_ic_count=60)) if _needs_ic_context(profile) else (profile,)
    for active_profile in contexts:
        for slug in active_profile.music_modes:
            mode_code = music_code_for(model, slug, profile=active_profile)
            variant = music_variant(active_profile, mode_code)
            available = variant is not None and music_parameters_available(active_profile, variant)
            include = bool(variant and (variant.template or variant.supports_style) and available)
            colour = variant.fixed_colour_default if variant is not None else None
            packets = prepare_music_request(
                model, slug, 50, colour, False, {}, include_parameters=include, profile=active_profile
            )
            writes = prepare_music_profile_writes(
                model, slug, 50, colour, False, {}, include_parameters=include, profile=active_profile
            )
            assert packets and tuple(packet for packet, _ in writes) == packets
            for packet in packets:
                assert len(packet) == 20 and xor_checksum(packet) == 0
                a.require_profile_packet(packet, active_profile)
            selector_index = len(packets) - 1 if active_profile.music_upload_before_selector else 1
            selector = packets[selector_index]
            assert writes[selector_index][1]["music_mode"] == slug
            parsed_cmd = a.parse_command_result(selector, model, profile=active_profile)
            assert parsed_cmd.rejection is None and parsed_cmd.parsed is not None
            assert expectations_from_packet(selector, model, profile=active_profile)["music_mode"] == slug
            if active_profile.music_grammar == "H6076":
                assert parsed_cmd.parsed.selector.mode_id.name == slug
            elif active_profile.music_grammar == "H7025":
                assert parsed_cmd.parsed.selector.mode_id.name == slug
            if active_profile.outbound_transform is not None:
                wire = active_profile.outbound_transform(selector)
                assert len(wire) == 20 and xor_checksum(wire) == 0
                if model == "H6125":
                    parsed_wire = protocol_core.H6125WireWrite.from_bytes(wire)
                    parsed_wire._read()
                    assert parsed_wire.body.sub_body.mode_id.name == slug
            if variant is not None and variant.template and available:
                assert len(packets) > 2, f"{model} music mode {slug} carries a template but sends no upload"
                upload = packets[1:-1] if active_profile.music_upload_before_selector else packets[2:]
                assert all(frame[0] == 0xA3 for frame in upload)
                envelope = reassemble_a3(list(upload))
                assert envelope[2] == 0x41
                companion_index = len(packets) - 2 if active_profile.music_upload_before_selector else len(packets) - 1
                assert writes.last_upload == companion_index and writes.body is not None
                mode_name, body = writes.body
                assert mode_name == slug
                parsed_body = protocol_music_params.parse_music_parameters(variant, body)
                assert int(parsed_body.mode) == variant.mode_code
                assert envelope[3:] == body.ljust(len(envelope) - 3, b"\x00")


def test_the_parameter_write_table_agrees_with_the_profiles_it_gates() -> None:
    """`music_mode_has_parameter_write` decides whether a mode's `a3 00` upload is sent at all,
    and `variant.template` is what holds the payload. Both the advertised mode roster and the
    declared variant list must agree with the parameter-write gate."""
    for _, model, profile in _EFFECTIVE_PROFILES:
        if not profile.music_modes:
            continue
        for slug in profile.music_modes:
            code = music_code_for(model, slug, profile=profile)
            variant = music_variant(profile, code)
            gated = music_mode_has_parameter_write(model, code, profile=profile)
            has_template = bool(variant and variant.template)
            assert gated == has_template, (
                f"{model} ({profile.name}) mode {slug} (0x{code:02x}): parameter-write gate says {gated} "
                f"but variant template is {has_template}"
            )
        for variant in profile.music_variants:
            gated = music_mode_has_parameter_write(model, variant.mode_code, profile=profile)
            assert gated == bool(variant.template), (
                f"{model} ({profile.name}) mode 0x{variant.mode_code:02x}: parameter-write gate says {gated} "
                f"but the variant {'carries' if variant.template else 'has'} "
                f"{'a' if variant.template else 'no'} template"
            )


@pytest.mark.parametrize(("model", "profile"), _MUSIC_READBACK_PROFILES)
def test_every_advertised_music_mode_resolves_from_status_reply(hass, model: str, profile: ModelProfile) -> None:
    """Every music mode advertised by a colour-mode-readable profile must resolve back from
    its status root's Kaitai enum through `decode_status_frame`, `parse_color_mode`, and
    `coordinator._notify_callback`, while unadvertised or unknown codes fail closed."""
    color_mode_enum = _status_color_mode_enum(profile)
    status_music_enum = _status_music_enum(profile)
    music_byte = int(color_mode_enum.music)
    coordinator = _qualified_coordinator(hass, model, profile)
    readable_modes = profile.readback_music_modes or profile.music_modes

    for slug in readable_modes:
        assert slug in status_music_enum.__members__, (
            f"{model} ({profile.name}) advertises {slug!r} but {profile.status_grammar} Kaitai enum lacks it"
        )
        status_code = int(status_music_enum[slug])
        reply = _status(0x05, bytes([music_byte, status_code, 50]))
        decoded = decode_status_frame(reply, model, profile=profile)
        assert decoded is not None
        parsed = parse_color_mode(decoded.generated, model, profile=profile)
        assert parsed.mode is ParsedMode.MUSIC
        assert parsed.music_mode == slug
        assert parsed.music_sensitivity == 50
        coordinator._notify_callback(None, bytearray(reply))
        assert coordinator.color_mode is ParsedMode.MUSIC
        assert coordinator.music_mode == slug
        assert coordinator.music_sensitivity == 50

    prior_mode = coordinator.music_mode
    if profile.status_grammar == "H6182":
        # Legacy music has no selector byte: its first field chooses automatic or fixed colour.
        assert readable_modes == ("dynamic",)
        return
    rejected_codes = [int(member) for member in status_music_enum if member.name not in readable_modes] + [0x7F]
    for bad_code in rejected_codes:
        bad_reply = _status(0x05, bytes([music_byte, bad_code, 50]))
        coordinator._notify_callback(None, bytearray(bad_reply))
        assert coordinator.packet_log[-1]["reason"] == "semantic_rejected"
        assert coordinator.music_mode == prior_mode


@pytest.mark.parametrize(("model", "profile"), _SCENE_PROFILES)
def test_every_supported_scene_round_trips_between_command_and_status(hass, model: str, profile: ModelProfile) -> None:
    """Supported scenes must resolve uniquely by selector code, build valid commands with
    matching expectations, and (where colour-mode readback is supported) decode back to the
    same scene key while unsupported scene codes fail closed or remain unknown."""
    assert profile.scene_catalogue_sku is not None and profile.scene_catalogue_sku in MODEL_SCENES
    root_type = _status_root_type(profile) if profile.status_grammar is not None else None
    if root_type is not None and hasattr(root_type, "SceneMode") and profile.scene_codes is not None:
        assert profile.scene_codes == {int(scene) for scene in root_type.SceneMode}

    catalogue = MODEL_SCENES[profile.scene_catalogue_sku]
    supported = [(key, scene) for key, scene in catalogue.items() if scene_supported(scene, profile)]
    unsupported = [(key, scene) for key, scene in catalogue.items() if not scene_supported(scene, profile)]
    assert supported, f"{model} ({profile.name}) claims scenes but supports none"

    for key, scene in supported:
        selector = scene_selector_code(model, scene, profile=profile)
        matches = [
            candidate
            for candidate, entry in catalogue.items()
            if scene_supported(entry, profile) and scene_selector_code(model, entry, profile=profile) == selector
        ]
        assert scene_key_for_code(model, selector, profile=profile) == (key if len(matches) == 1 else None)

    sampled: list[tuple[str, SceneEntry]] = [supported[0], supported[-1]]
    for candidate in supported:
        if candidate[1].selector_only and candidate not in sampled:
            sampled.append(candidate)
            break
    for candidate in supported:
        if not candidate[1].selector_only and candidate not in sampled:
            sampled.append(candidate)
            break

    for key, scene in sampled:
        selector = scene_selector_code(model, scene, profile=profile)
        packets = build_native_scene_packets(model, scene, profile=profile)
        assert packets
        for packet in packets:
            assert 4 <= len(packet) <= 20 if packet[:1] == b"\xa4" else len(packet) == 20
            assert xor_checksum(packet) == 0
            a.require_profile_packet(packet, profile)
        activation = packets[-1]
        ambiguous = scene_key_for_code(model, selector, profile=profile) is None
        assert expectations_from_packet(activation, model, profile=profile) == {
            "color_mode": (ParsedMode.SCENE, None),
            "scene_code": selector,
            "effect": None if ambiguous else key,
            "unknown_scene_code": selector if ambiguous else None,
        }
        if profile.supports_color_mode_readback:
            color_mode_enum = _status_color_mode_enum(profile)
            scene_bytes = (
                bytes([selector])
                if profile.status_grammar in {"H6125-legacy", "H6127-legacy"}
                else selector.to_bytes(2, "little")
            )
            reply = _status(0x05, bytes([int(color_mode_enum.scene)]) + scene_bytes, profile=profile)
            decoded = decode_status_frame(reply, model, profile=profile)
            assert decoded is not None
            parsed = parse_color_mode(decoded.generated, model, profile=profile)
            assert parsed.mode is ParsedMode.SCENE
            assert parsed.effect == (None if ambiguous else key)
            assert parsed.scene_code == selector
            coordinator = _qualified_coordinator(hass, model, profile)
            _consume_status(coordinator, reply)
            assert coordinator.color_mode is ParsedMode.SCENE
            assert coordinator.effect == (None if ambiguous else key)
            assert coordinator._scene_code == selector

    if unsupported:
        _, rejected_scene = unsupported[0]
        with pytest.raises(ValueError, match="not supported"):
            build_native_scene_packets(model, rejected_scene, profile=profile)

    if profile.supports_color_mode_readback:
        color_mode_enum = _status_color_mode_enum(profile)
        one_byte_scene = profile.status_grammar in {"H6125-legacy", "H6127-legacy"}
        unknown_code = 0xFE if one_byte_scene else 0x7FFE
        unknown_bytes = bytes([unknown_code]) if one_byte_scene else unknown_code.to_bytes(2, "little")
        unknown_reply = _status(0x05, bytes([int(color_mode_enum.scene)]) + unknown_bytes, profile=profile)
        coordinator = _qualified_coordinator(hass, model, profile)
        _consume_status(coordinator, unknown_reply)
        assert coordinator.color_mode is ParsedMode.SCENE
        assert coordinator.effect is None
        assert coordinator._scene_code == unknown_code


@pytest.mark.parametrize(("model", "profile"), _DIY_PROFILES)
def test_diy_commands_and_status_readback(hass, model: str, profile: ModelProfile) -> None:
    """Profiles with DIY-code activation/readback must build valid DIY activation commands
    and decode DIY status replies back to the same code."""
    diy_code = profile.a1_diy_selector or profile.advanced_diy_selector or 0x0320
    packet = a.build_diy_activation(diy_code, model, profile=profile)
    assert len(packet) == 20 and xor_checksum(packet) == 0
    a.require_profile_packet(packet, profile)
    parsed_cmd = a.parse_command_result(packet, model, profile=profile)
    assert parsed_cmd.rejection is None and parsed_cmd.parsed is not None
    assert expectations_from_packet(packet, model, profile=profile)["color_mode"] == (ParsedMode.DIY, diy_code)
    if profile.supports_color_mode_readback:
        color_mode_enum = _status_color_mode_enum(profile)
        reply = _status(0x05, bytes([int(color_mode_enum.diy)]) + diy_code.to_bytes(2, "little"), profile=profile)
        decoded = decode_status_frame(reply, model, profile=profile)
        assert decoded is not None
        parsed = parse_color_mode(decoded.generated, model, profile=profile)
        assert parsed.mode is ParsedMode.DIY and parsed.diy_code == diy_code
        coordinator = _qualified_coordinator(hass, model, profile)
        _consume_status(coordinator, reply)
        assert coordinator.color_mode is ParsedMode.DIY and coordinator.diy_code == diy_code


def test_kelvin_writes_carry_constant_white_direct_rgb():
    for packet in (
        build_color_temp(2700, "H6046"),
        build_segment_color_temp(range(1, 6), 2700, "H6046"),
        build_color_temp(2700, "H6076"),
    ):
        assert packet[2:9] == bytes.fromhex("1501ffffff0a8c")


@pytest.mark.parametrize("hardware", ["1.00.01", "1.00.04"])
def test_legacy_strip_register_and_rgb_commands_follow_exact_product_policy(hardware):
    profile = device_profile("H6127", 1, 1, firmware="1.05.01", hardware=hardware)
    assert profile.outbound_transform is not None
    for percent, register in ((1, 6), (50, 128), (100, 254)):
        packet = profile.outbound_transform(a.build_brightness(percent, "H6127", profile=profile))
        assert packet == _xor(bytes((0x33, 4, register)).ljust(19, b"\0"))
    colour = build_segment_color([1, 3, 15], 10, 20, 30, "H6127", profile=profile)
    assert profile.outbound_transform(colour) == _xor(bytes.fromhex("33050b0a141e0540").ljust(19, b"\0"))
    query = a.build_segment_query(4, "H6127", profile=profile)
    assert profile.outbound_transform(query) == _xor(bytes.fromhex("aaa204").ljust(19, b"\0"))
    music = a.build_music_mode(3, 42, (1, 2, 3), True, "H6127", profile=profile)
    assert profile.outbound_transform(music) == _xor(bytes.fromhex("330511112a0101010203").ljust(19, b"\0"))
    gradual = a.build_boolean_control("gradual", True, "H6127", profile=profile)
    assert profile.outbound_transform(gradual) == _xor(bytes.fromhex("331401").ljust(19, b"\0"))
    with pytest.raises(ValueError, match="colour temperature"):
        build_color_temp(4000, "H6127", profile=profile)


@pytest.mark.parametrize(
    ("model", "firmware", "hardware"),
    [
        ("H618A", "1.05.99", "1.00.02"),
        ("H618A", "1.06.00", "1.00.02"),
        ("H619A", "1.06.00", "1.00.02"),
        ("H6127", "1.05.01", "1.00.01"),
    ],
)
def test_segment_queries_reject_groups_outside_effective_geometry(model, firmware, hardware):
    profile = device_profile(model, 2 if model != "H6127" else 1, 1, firmware=firmware, hardware=hardware)
    for group in (0, profile.segment_group_count + 1):
        with pytest.raises(ValueError, match="selected geometry"):
            a.build_segment_query(group, model, profile=profile)


@pytest.mark.parametrize("pact", [1, 2])
@pytest.mark.parametrize(
    "firmware,hardware,modern",
    [
        ("1.00.11", "1.00.00", False),
        ("1.00.12", "0.99.99", False),
        ("1.00.12", "1.00.00", True),
        ("1.08.05", "1.00.00", True),
    ],
)
def test_bar_static_revision_and_music_pact_select_independent_wire_shapes(pact, firmware, hardware, modern):
    profile = device_profile("H6053", pact, 1, firmware=firmware, hardware=hardware)
    assert profile.outbound_transform is not None
    for percent, register in ((1, 20), (50, 136), (100, 254)):
        packet = profile.outbound_transform(a.build_brightness(percent, "H6053", profile=profile))
        assert packet == _xor(bytes((0x33, 4, register if pact == 1 else percent)).ljust(19, b"\0"))
    colour = build_segment_color(profile.light_sources[1].segments, 12, 34, 56, "H6053", profile=profile)
    expected = "330515010c22380000000000c00f" if modern else "33050d100c22380000"
    assert profile.outbound_transform(colour) == _xor(bytes.fromhex(expected).ljust(19, b"\0"))
    music = a.build_music_mode(5, 99, None, False, "H6053", profile=profile)
    assert profile.outbound_transform(music) == bytes.fromhex(
        "33050c0063000000000000000000000000000059" if pact == 1 else "3305130563000000000000000000000000000043"
    )
    query = a.build_colour_mode_query("H6053", profile=profile)
    assert query == _xor(bytes.fromhex("aa0501").ljust(19, b"\0"))


def test_original_whole_strip_colour_and_music_use_their_own_wire_shapes():
    profile = device_profile("H6127", 1, 1, firmware="1.01.20", hardware="1.00.01")
    assert profile.outbound_transform is not None
    rgb = build_color_rgb(10, 20, 30, "H6127", profile=profile)
    assert profile.outbound_transform(rgb) == _xor(bytes.fromhex("3305020a141e00000000").ljust(19, b"\0"))
    kelvin = build_color_temp(4000, "H6127", profile=profile)
    assert profile.outbound_transform(kelvin) == _xor(bytes.fromhex("330502ffffff01ffd5a1").ljust(19, b"\0"))
    music = a.build_music_mode(4, 42, (10, 20, 30), False, "H6127", profile=profile)
    assert profile.outbound_transform(music) == _xor(bytes.fromhex("330501012a0a141e").ljust(19, b"\0"))
    with pytest.raises(ValueError, match="per-segment"):
        build_segment_color([1], 10, 20, 30, "H6127", profile=profile)


def test_inline_diy_notification_is_independent_mode_readback(hass):
    profile = device_profile("H6127", 1, 1, firmware="1.01.16", hardware="1.00.01")
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H6127", configuration_url=None)
    coordinator.profile = replace(profile, profile_identity_fields=frozenset())
    coordinator._notify_callback(None, bytearray(bytes.fromhex("aa050718000000000000000000000000000000b0")))
    assert coordinator.color_mode is ParsedMode.DIY and coordinator.diy_code == 24
    assert coordinator._field_revisions["color_mode"] > 0


@pytest.mark.parametrize(
    "firmware,hardware",
    [
        ("1.01.20", "1.00.01"),
        ("1.05.01", "1.00.01"),
        ("1.06.00", "1.00.03"),
    ],
)
def test_observed_rgb_reply_preserves_unknown_suffix_without_inventing_white_fields(hass, firmware, hardware):
    profile = device_profile("H6127", 1, 1, firmware=firmware, hardware=hardware)
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H6127", configuration_url=None)
    coordinator.profile = replace(profile, profile_identity_fields=frozenset())
    coordinator.static_gradual = True
    reply = _status(5, bytes.fromhex("0dff000001234567"))
    decoded = decode_status_frame(reply, "H6127", profile=profile)
    assert decoded is not None
    parsed = parse_color_mode(decoded.generated, "H6127", profile=profile)
    assert parsed.rgb_color == (255, 0, 0) and parsed.color_temp_kelvin is None
    assert decoded.generated.body.mode_body.unknown_tail[:4] == bytes.fromhex("01234567")
    coordinator._notify_callback(None, bytearray(reply))
    assert coordinator.color_mode is ParsedMode.COLOUR and coordinator.rgb_color == (255, 0, 0)
    assert coordinator.rgb_color_source == "observed"
    assert coordinator.static_gradual is True and "static_gradual" not in coordinator._field_revisions


@pytest.mark.parametrize("status_mode", [2, 0x0D])
@pytest.mark.parametrize("matching", [False, True])
async def test_original_rgb_write_accepts_matching_independent_reply_without_a_selector_echo(
    hass, status_mode, matching
):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H6127", configuration_url=None)
    coordinator.profile = replace(
        device_profile("H6127", 1, 1, firmware="1.01.20", hardware="1.00.01"),
        profile_identity_fields=frozenset(),
    )
    coordinator.rgb_color = (255, 255, 255)
    colour = (255, 0, 0) if matching else (0, 0, 255)
    client = MagicMock(is_connected=True)

    async def write(_uuid, packet, **_kwargs):
        coordinator._notify_callback(None, bytearray(_status(5, bytes([status_mode, *colour]))))

    client.write_gatt_char = AsyncMock(side_effect=write)
    coordinator._client = client
    await coordinator._async_write_packet(
        client, build_color_rgb(255, 0, 0, "H6127", profile=coordinator.profile), arm_expected=True
    )
    assert coordinator.rgb_color == (255, 0, 0)
    assert ("rgb_color" in coordinator._field_revisions) is matching
    assert (coordinator.rgb_color_source == "observed") is matching


@pytest.mark.parametrize(("model", "profile"), _COLOUR_MODE_READBACK_PROFILES)
def test_static_colour_and_kelvin_status_readback(hass, model: str, profile: ModelProfile) -> None:
    """Profiles with colour-mode readback must decode static colour replies and enforce
    their declared Kelvin bounds on static temperature readback."""
    color_mode_enum = _status_color_mode_enum(profile)
    static_byte = int(getattr(color_mode_enum, "static", getattr(color_mode_enum, "static_colour", None)))
    if profile.status_grammar in WHOLE_BULB_GRAMMARS | {
        "H6093",
        "H6179",
        "H60B0",
        "H6139",
        "H6159",
        "H6181-modern",
        "H6182",
        "H6182-modern",
        "H6127-legacy",
    }:
        rgb_body = bytes([static_byte, 10, 20, 30, 0, 0])
    else:
        rgb_body = bytes([static_byte, 0, 0, 0])
    rgb_reply = _status(0x05, rgb_body, profile=profile)
    decoded_rgb = decode_status_frame(rgb_reply, model, profile=profile)
    assert decoded_rgb is not None
    parsed_rgb = parse_color_mode(decoded_rgb.generated, model, profile=profile)
    assert parsed_rgb.mode is ParsedMode.COLOUR
    if profile.static_readback_echoes_color:
        assert parsed_rgb.rgb_color == (10, 20, 30)

    if profile.static_readback_kelvin:
        coordinator = _qualified_coordinator(hass, model, profile)
        min_kelvin = profile.min_color_temp_kelvin
        for kelvin in (min_kelvin, profile.max_color_temp_kelvin):
            kelvin_bytes = kelvin.to_bytes(2, "big")
            body = (
                bytes([static_byte, 255, 255, 255]) + kelvin_bytes
                if profile.status_grammar
                in WHOLE_BULB_GRAMMARS | {"H6093", "H6179", "H60B0", "H6139", "H6159", "H6181-modern", "H6182-modern"}
                else bytes([static_byte, 1]) + kelvin_bytes
            )
            if profile.status_grammar in {"H6046", "H6053", "H6053-legacy"}:
                body += kelvin_bytes
            if profile.status_grammar in {"H6181", "H6182"}:
                body = bytes([static_byte, 255, 255, 255, 1, *a.table_kelvin_rgb(kelvin)])
            reply = _status(0x05, body)
            decoded = decode_status_frame(reply, model, profile=profile)
            assert decoded is not None
            parsed = parse_color_mode(decoded.generated, model, profile=profile)
            assert parsed.mode is ParsedMode.COLOUR and parsed.color_temp_kelvin == kelvin
            coordinator._notify_callback(None, bytearray(reply))
            assert coordinator.color_mode is ParsedMode.COLOUR and coordinator.color_temp_kelvin == kelvin

        if profile.status_grammar in {"H6181", "H6182"}:
            return
        for out_of_range in (min_kelvin - 1, profile.max_color_temp_kelvin + 1):
            bad_bytes = out_of_range.to_bytes(2, "big")
            bad_body = (
                bytes([static_byte, 255, 255, 255]) + bad_bytes
                if profile.status_grammar
                in WHOLE_BULB_GRAMMARS | {"H6093", "H6179", "H60B0", "H6139", "H6159", "H6181-modern", "H6182-modern"}
                else bytes([static_byte, 1]) + bad_bytes
            )
            if profile.status_grammar in {"H6046", "H6053", "H6053-legacy"}:
                bad_body += bad_bytes
            bad_reply = _status(0x05, bad_body)
            coordinator._notify_callback(None, bytearray(bad_reply))
            if KELVIN_RANGE_1000_10000[0] <= out_of_range <= KELVIN_RANGE_1000_10000[1]:
                assert coordinator.color_temp_kelvin == out_of_range
            else:  # no device range contains it, so it is not a Kelvin reading
                assert coordinator.packet_log[-1]["reason"] == "semantic_rejected"


async def test_native_sources_without_gradual_do_not_expose_or_write_it(hass, monkeypatch) -> None:
    model = "H60B2"
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", model, configuration_url=None)
    entry = MagicMock(runtime_data=coordinator)
    add_entities = MagicMock()
    await switch_platform.async_setup_entry(hass, entry, add_entities)
    assert "gradual" not in {entity.translation_key for entity in add_entities.call_args.args[0]}

    connect = AsyncMock()
    monkeypatch.setattr(coordinator, "_ensure_connected", connect)
    for enabled in (False, True):
        with pytest.raises(ValueError, match="does not support"):
            await coordinator.async_set_boolean_control("gradual", enabled)
        with pytest.raises(ValueError):
            a.build_boolean_control("gradual", enabled, model, profile=coordinator.profile)
    connect.assert_not_awaited()
    assert coordinator.control_write_attempts == 0


@pytest.mark.parametrize("pact", [(1, 1), (1, 2), (2, 1)])
def test_partial_notifications_observe_only_their_qualified_fields(hass, pact):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H6093", configuration_url=None)
    coordinator.profile = device_profile("H6093", *pact)
    _consume_status(coordinator, _status(0x34, bytes([0xEE, 100, 128, 18, 67])))
    settings = dict(coordinator.boolean_control_state)
    for payload, fields in (
        ("ee2014", {"brightness_pct"}),
        ("ee30010100", {"is_on"}),
        ("ee30010001", {"is_on"}),
        ("ee30030100", {"is_on"}),
    ):
        before = dict(coordinator._field_revisions)
        _consume_status(coordinator, _xor(bytes.fromhex(payload).ljust(19, b"\0")))
        changed = {field for field, revision in coordinator._field_revisions.items() if revision != before.get(field)}
        assert changed == fields
        assert (coordinator.local_sound, coordinator.local_volume, coordinator.local_sound_playing) == (18, 67, True)
        assert coordinator.boolean_control_state == settings
        assert coordinator.projector_appearance is None
    assert coordinator.brightness_pct == 20
    assert coordinator.is_on is False


@pytest.mark.parametrize("model", ["H6093", "H600A"])
def test_partial_notifications_do_not_grant_unknown_or_malformed_state(hass, model):
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", model, configuration_url=None)
    for payload in ("ee2065", "aa300101", "ee310101"):
        _consume_status(coordinator, _xor(bytes.fromhex(payload).ljust(19, b"\0")))
        assert not coordinator._field_revisions
    valid = _xor(bytes.fromhex("ee2014").ljust(19, b"\0"))
    _consume_status(coordinator, valid[:-1] + bytes([valid[-1] ^ 1]))
    assert not coordinator._field_revisions
    if model == "H600A":
        _consume_status(coordinator, valid)
        assert not coordinator._field_revisions


@pytest.mark.parametrize(
    ("operations", "allowed"),
    [
        (None, frozenset({"bar_enable", "swap_bars"})),
        (frozenset(), frozenset()),
        (frozenset({"power"}), frozenset()),
        (frozenset({"bar_enable"}), frozenset({"bar_enable"})),
        (frozenset({"swap_bars"}), frozenset({"swap_bars"})),
        (frozenset({"bar_enable", "swap_bars"}), frozenset({"bar_enable", "swap_bars"})),
    ],
)
def test_bar_operation_authority_is_independent_of_shared_codec(
    operations: frozenset[str] | None, allowed: frozenset[str]
) -> None:
    profile = _bar_profile(operations)
    authoritative = _bar_profile(frozenset({"bar_enable", "swap_bars"}))
    for operation in ("bar_enable", "swap_bars"):
        expected_packet = _bar_packet(authoritative, operation)
        assert len(expected_packet) == 20 and xor_checksum(expected_packet) == 0
        if operation in allowed:
            packet = _bar_packet(profile, operation)
            assert len(packet) == 20 and xor_checksum(packet) == 0
            a.require_profile_packet(packet, profile)
            continue
        with pytest.raises(ValueError):
            _bar_packet(profile, operation)
        with pytest.raises(ValueError):
            a.require_profile_packet(expected_packet, profile)


@pytest.mark.parametrize("operations", [frozenset(), frozenset({"power"})])
def test_bar_readback_remains_available_without_write_authority(hass, operations: frozenset[str]) -> None:
    profile = _bar_profile(operations)
    query = a.build_boolean_control_query("left_bar_enabled", "synthetic", profile=profile)
    a.require_profile_packet(query, profile)
    reply = _status(0x33, b"\x01")
    decoded = decode_status_frame(reply, "synthetic", profile=profile)
    assert decoded is not None and status_is_authorized(decoded, profile)
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H6046", configuration_url=None)
    coordinator.profile = profile
    _consume_status(coordinator, reply)
    assert coordinator.boolean_control_state == {"left_bar_enabled": True, "right_bar_enabled": False}
    assert coordinator._field_revisions["boolean_left_bar_enabled"] > 0
    assert coordinator._field_revisions["boolean_right_bar_enabled"] > 0


@pytest.mark.parametrize(
    ("model", "pact", "firmware", "hardware"),
    [
        ("H6046", (1, 1), None, None),
        ("H6046", (None, None), None, None),
        ("H6053", (1, 1), "1.00.11", "1.00.00"),
        ("H6053", (2, 1), "1.01.00", "1.00.00"),
        ("H6053", (None, None), None, None),
    ],
)
def test_h6046_grammar_profiles_preserve_declared_bar_operations(
    model: str, pact: tuple[int | None, int | None], firmware: str | None, hardware: str | None
) -> None:
    profile = device_profile(model, *pact, firmware=firmware, hardware=hardware)
    operations = profile.command_operations
    for operation in ("bar_enable", "swap_bars"):
        allowed = operations is None or operation in operations
        if allowed:
            packet = _bar_packet(profile, operation)
            a.require_profile_packet(packet, profile)
        else:
            with pytest.raises(ValueError):
                _bar_packet(profile, operation)


@pytest.mark.parametrize(("model", "profile"), _BOOLEAN_CONTROL_PROFILES)
def test_declared_boolean_controls_round_trip(hass, model: str, profile: ModelProfile) -> None:
    """Every declared boolean control must build valid write and query frames and decode
    authorised status register replies while rejecting invalid flag values."""
    coordinator = _qualified_coordinator(hass, model, profile)
    for control in sorted(profile.boolean_controls):
        query = a.build_boolean_control_query(control, model, profile=profile)
        assert len(query) == 20 and xor_checksum(query) == 0
        a.require_profile_packet(query, profile)
        domain_byte = (profile.outbound_transform(query) if profile.outbound_transform is not None else query)[1]
        for enabled in (False, True):
            cmd = a.build_boolean_control(
                control,
                enabled,
                model,
                profile=profile,
                **({"sibling_enabled": True, "native_mask": 0x80} if profile.setting_grammar == "H6046" else {}),
            )
            assert len(cmd) == 20 and xor_checksum(cmd) == 0
            a.require_profile_packet(cmd, profile)
            if profile.setting_grammar == "H6093":
                expected = {name: name == control and enabled for name in profile.boolean_controls}
                flags = sum(
                    mask
                    for name, mask in (
                        ("pairing_prompt", 8),
                        ("quiet_start", 32),
                        ("local_sound_enabled", 4),
                        ("dreamview_laser", 2),
                    )
                    if expected.get(name)
                )
                reply = _status(domain_byte, bytes([flags | 64, 50, 128, 1, 50]))
                decoded = decode_status_frame(reply, model, profile=profile)
                assert decoded is not None and status_is_authorized(decoded, profile)
                assert a.parse_boolean_control(decoded.generated, model, profile=profile) == expected
                _consume_status(coordinator, reply)
                assert coordinator.boolean_control_state == expected
                assert all(coordinator._field_revisions[f"boolean_{name}"] > 0 for name in expected)
                continue
            if profile.setting_grammar == "H60B0":
                expected = {name: True for name in profile.boolean_controls} | {control: enabled}
                mask = 0x80 | sum(
                    flag
                    for name, flag in (("top_enabled", 0x40), ("side_enabled", 0x20), ("bottom_enabled", 0x10))
                    if expected[name]
                )
                reply = _status(domain_byte, bytes([mask]) + bytes.fromhex("0fa0280bb81e"))
                decoded = decode_status_frame(reply, model, profile=profile)
                assert decoded is not None and status_is_authorized(decoded, profile)
                assert a.parse_boolean_control(decoded.generated, model, profile=profile) == expected
                _consume_status(coordinator, reply)
                assert coordinator.boolean_control_state == expected
                assert coordinator.is_on
                continue
            if profile.setting_grammar == "H60B2":
                expected = {name: True for name in ("bottom_enabled", "middle_enabled", "top_enabled")} | {
                    control: enabled
                }
                reply = _status(
                    domain_byte,
                    bytes(int(expected[name]) for name in ("bottom_enabled", "middle_enabled", "top_enabled")),
                )
                decoded = decode_status_frame(reply, model, profile=profile)
                assert decoded is not None and status_is_authorized(decoded, profile)
                assert a.parse_boolean_control(decoded.generated, model, profile=profile) == expected
                _consume_status(coordinator, reply)
                assert {name: coordinator.boolean_control_state[name] for name in expected} == expected
                assert all(coordinator._field_revisions[f"boolean_{name}"] > 0 for name in expected)
                continue
            if profile.setting_grammar == "H1771":
                if control == "gradual":
                    record = bytes((0xA3, 1, int(enabled)))
                else:
                    flag = 2 if control == "source_0_enabled" else 4
                    record = bytes((0x36, 1, 1 | (flag if enabled else 0)))
                reply = _xor(bytes.fromhex("ac000100030300") + record.ljust(12, b"\x00"))
                _consume_status(coordinator, reply)
                assert coordinator.boolean_control_state[control] is enabled
                assert coordinator._field_revisions[f"boolean_{control}"] > 0
                continue
            if profile.setting_grammar == "H60A6":
                reply = _xor(b"\xee\x30\x01\x00" + bytes([int(enabled), int(enabled)]) + bytes(13))
                result = a.parse_zone_notification(reply, profile)
                assert result.parsed is not None and result.rejection is None
                assert getattr(result.parsed, control) is enabled
                _consume_status(coordinator, reply)
                assert coordinator.boolean_control_state[control] is enabled
                assert coordinator._field_revisions[f"boolean_{control}"] > 0
                continue
            if profile.setting_grammar == "H6046":
                reply = _status(domain_byte, cmd[2:3])
                decoded = decode_status_frame(reply, model, profile=profile)
                assert decoded is not None and status_is_authorized(decoded, profile)
                expected = {"left_bar_enabled": True, "right_bar_enabled": True} | {control: enabled}
                assert a.parse_boolean_control(decoded.generated, model, profile=profile) == expected
                _consume_status(coordinator, reply)
                assert coordinator.boolean_control_state == expected
                assert coordinator.bar_enable_mask == cmd[2]
                assert all(coordinator._field_revisions[f"boolean_{name}"] > 0 for name in expected)
                continue
            if profile.setting_grammar == "H607C" and control != "gradual":
                expected = {"pole_enabled": True, "base_enabled": True} | {control: enabled}
                mask = 0x81 | (2 if expected["pole_enabled"] else 0) | (4 if expected["base_enabled"] else 0)
                reply = _status(domain_byte, bytes((8, 37, mask)))
                decoded = decode_status_frame(reply, model, profile=profile)
                assert decoded is not None and status_is_authorized(decoded, profile)
                assert a.parse_boolean_control(decoded.generated, model, profile=profile) == expected
                _consume_status(coordinator, reply)
                assert {name: coordinator.boolean_control_state[name] for name in expected} == expected
                assert coordinator.is_on
                assert coordinator.hw_version is None
                assert all(coordinator._field_revisions[f"boolean_{name}"] > 0 for name in expected)
                continue
            if profile.setting_grammar == "H8604" and control != "gradual":
                expected = {
                    name: enabled if name == control else True
                    for name in ("left_bar_enabled", "middle_enabled", "right_bar_enabled")
                }
                mask = sum(
                    bit
                    for name, bit in (
                        ("left_bar_enabled", 1 << 1),
                        ("middle_enabled", 1 << 3),
                        ("right_bar_enabled", 1 << 2),
                    )
                    if expected[name]
                )
                reply = _status(domain_byte, bytes((8, 0, mask)))
                decoded = decode_status_frame(reply, model, profile=profile)
                assert decoded is not None and status_is_authorized(decoded, profile)
                assert a.parse_boolean_control(decoded.generated, model, profile=profile) == expected
                _consume_status(coordinator, reply)
                assert {name: coordinator.boolean_control_state[name] for name in expected} == expected
                assert all(coordinator._field_revisions[f"boolean_{name}"] > 0 for name in expected)
                continue
            reply = _status(domain_byte, bytes([int(enabled)]))
            decoded = decode_status_frame(reply, model, profile=profile)
            assert decoded is not None and status_is_authorized(decoded, profile)
            assert a.parse_boolean_control(decoded.generated, model, profile=profile) == {control: enabled}
            coordinator._notify_callback(None, bytearray(reply))
            assert coordinator.boolean_control_state[control] is enabled
            assert coordinator._field_revisions[f"boolean_{control}"] > 0

        if profile.setting_grammar == "H60B0":
            bad_reply = _status(domain_byte, bytes.fromhex("f00fa0ff0bb81e"))
            _consume_status(coordinator, bad_reply)
            assert coordinator.packet_log[-1]["reason"] == "semantic_rejected"
            assert coordinator.boolean_control_state[control] is True
            continue
        if profile.setting_grammar in {"H6046", "H6093"}:
            continue
        if profile.setting_grammar == "H60B2":
            bad_reply = _status(domain_byte, bytes((1, 2, 1)))
            _consume_status(coordinator, bad_reply)
            assert coordinator.packet_log[-1]["reason"] == "semantic_rejected"
            assert coordinator.boolean_control_state[control] is True
            continue
        if profile.setting_grammar == "H1771":
            record = bytes.fromhex("a30102") if control == "gradual" else bytes.fromhex("360101")
            bad_reply = _xor(bytes.fromhex("ac000100030300") + record.ljust(12, b"\x00"))
            if control != "gradual":
                bad_reply = bad_reply[:-1] + bytes((bad_reply[-1] ^ 1,))
            _consume_status(coordinator, bad_reply)
            assert coordinator.packet_log[-1]["reason"] in {"semantic_rejected", "invalid_checksum"}
            assert coordinator.boolean_control_state[control] is True
            coordinator._bulk_collector = None
            continue
        if profile.setting_grammar == "H607C" and control != "gradual":
            bad_reply = _status(domain_byte, bytes((8, 37, 0x80)))
            bad_reply = bad_reply[:-1] + bytes((bad_reply[-1] ^ 1,))
            coordinator._notify_callback(None, bytearray(bad_reply))
            assert coordinator.packet_log[-1]["reason"] == "invalid_checksum"
            assert coordinator.boolean_control_state[control] is True
            continue
        bad_reply = (
            _xor(b"\xee\x30\x02" + bytes(16)) if profile.setting_grammar == "H60A6" else _status(domain_byte, b"\x02")
        )
        coordinator._notify_callback(None, bytearray(bad_reply))
        assert coordinator.packet_log[-1]["reason"] in {"schema_rejected", "semantic_rejected"}
        assert coordinator.boolean_control_state[control] is True


def test_supports_music_color_matches_declared_music_variants() -> None:
    """Profile-level music colour flag must agree with declared per-mode colour capability."""
    for case_id, _model, profile in _EFFECTIVE_PROFILES:
        if not profile.music_variants:
            continue
        expected = any(variant.supports_fixed_colour for variant in profile.music_variants)
        assert profile.supports_music_color is expected, case_id


def _ack_frame(
    protocol: int,
    subtype: int,
    *,
    success: bool,
    profile: ModelProfile,
    mode: int | None = None,
) -> bytes:
    ack_grammar = profile.command_ack_grammar or profile.command_grammar
    status = 0 if success else 1
    if protocol == 0xA3 and mode is not None:
        prefix = bytes((protocol, subtype, mode, status))
    elif protocol == 0xA3 and (
        subtype == 0x41
        or (ack_grammar == "H60A6" and subtype == 0x58)
        or (profile.music_grammar == "H1771" and subtype == 0x58)
    ):
        prefix = bytes((protocol, subtype, int(success), status))
    else:
        prefix = bytes((protocol, subtype, status))
    return _xor(prefix.ljust(19, b"\x00"))


def test_every_acknowledged_upload_route_resolves_and_parses_ack() -> None:
    """Every effective route awaiting an upload ACK must qualify its upload and parse its ACK."""
    from custom_components.ha_govee_led_ble.effect_catalogue import MODEL_EFFECT_CATALOGUES
    from custom_components.ha_govee_led_ble.effect_compiler import (
        DIY_ACK_EVIDENCE,
        CompiledEffect,
        compile_application,
        compile_effect,
    )
    from custom_components.ha_govee_led_ble.effect_domain import (
        LibraryItem,
        NativeEffect,
        PaletteDiyEffect,
        SingleEffect,
    )
    from custom_components.ha_govee_led_ble.projector import ProjectorAppearance, ProjectorStars
    from custom_components.ha_govee_led_ble.projector_protocol import build_appearance

    tested_routes: set[tuple[str, str, int, int]] = set()
    mode_echo_grammars: set[str] = set()
    echo_music_grammars = {"H6076", "H6072", "H6046", "H607C", "H60B0"}

    def _verify(
        case_id: str,
        model: str,
        profile: ModelProfile,
        route: str,
        packets: tuple[bytes, ...],
        ack_index: int,
        *,
        expected_music_mode: int | None = None,
    ) -> None:
        protocol = packets[ack_index][0]
        subtype = a.upload_ack_subtype(packets, ack_index, model, profile=profile)
        mode = a.upload_ack_mode(packets, ack_index, model, profile=profile)
        if expected_music_mode is not None and profile.music_grammar in echo_music_grammars:
            assert mode == expected_music_mode, (
                f"{case_id} {route} expected mode {expected_music_mode:#x}, got {mode!r}"
            )
            reply_mode: int | None = expected_music_mode
        else:
            assert mode is None, f"{case_id} {route} unexpected mode echo {mode!r}"
            reply_mode = None
        tested_routes.add((case_id, route, protocol, subtype))
        for success in (True, False):
            ack = _ack_frame(protocol, subtype, success=success, profile=profile, mode=reply_mode)
            parsed = a.parse_command_ack_result(ack, model, profile=profile)
            assert parsed.parsed is not None, f"{case_id} {route} {protocol:#x}/{subtype:#x}"
            assert a.upload_ack_success(parsed.parsed, subtype, mode, protocol=protocol) is success, (
                f"{case_id} {route} {protocol:#x}/{subtype:#x} success={success}"
            )
        if reply_mode is not None:
            assert profile.music_grammar is not None
            mode_echo_grammars.add(profile.music_grammar)
            other_mode = next(
                candidate
                for candidate in (music_code_for(model, slug, profile=profile) for slug in profile.music_modes)
                if candidate != reply_mode
            )
            wrong = _ack_frame(protocol, subtype, success=True, profile=profile, mode=other_mode)
            parsed_wrong = a.parse_command_ack_result(wrong, model, profile=profile)
            assert parsed_wrong.parsed is not None, f"{case_id} {route} wrong-mode parse"
            assert a.upload_ack_success(parsed_wrong.parsed, subtype, mode, protocol=protocol) is None, (
                f"{case_id} {route} wrong-mode ignored"
            )

    for case_id, model, profile in _EFFECTIVE_PROFILES:
        if profile.requires_scene_upload_ack and profile.supports_scenes and model in MODEL_SCENES:
            scene_profile = (
                replace(
                    profile,
                    physical_ic_count=profile.configured_string_counts[0]
                    * (profile.configured_string_ic_count or profile.bulbs_per_string or 1),
                )
                if profile.configured_string_scene_geometry
                and profile.physical_ic_count is None
                and profile.configured_string_counts
                else profile
            )
            seen_scene_uploads: set[tuple[int, int]] = set()
            for entry in MODEL_SCENES[model].values():
                if not entry.param or not scene_supported(entry, scene_profile):
                    continue
                packets = tuple(build_native_scene_packets(model, entry, profile=scene_profile))
                if len(packets) > 1 and packets[-2][0] in {0xA3, 0xA4}:
                    upload_key = (packets[-2][0], packets[0][4] if packets[0][0] == 0xA3 else packets[0][3])
                    if upload_key in seen_scene_uploads:
                        continue
                    seen_scene_uploads.add(upload_key)
                    _verify(case_id, model, scene_profile, "scene", packets, len(packets) - 2)

        if profile.supports_custom_effects and model in MODEL_EFFECT_CATALOGUES:
            catalogue = MODEL_EFFECT_CATALOGUES[model]
            seen_diy: set[tuple[int, int | None]] = set()
            candidates: list[tuple[str, CompiledEffect]] = []
            if profile.effect_workflows is None or "palette_diy" in profile.effect_workflows:
                try:
                    candidates.append(
                        (
                            "palette_diy",
                            compile_effect(
                                LibraryItem.new(
                                    "Invariant palette DIY",
                                    PaletteDiyEffect(model, 0, 0, 20, ((30, 0, 0), (0, 30, 0))),
                                ),
                                model,
                                diy_code=73,
                                profile=profile,
                            ),
                        )
                    )
                except ValueError:
                    pass
            if profile.effect_workflows is None or "single" in profile.effect_workflows:
                single_item = LibraryItem.new("Invariant DIY", SingleEffect(0, 0, 50, ((1, 2, 3),)))
                for diy_code in (None, profile.a1_diy_selector or 1):
                    try:
                        candidates.append(
                            (
                                "diy",
                                compile_effect(single_item, model, diy_code=diy_code, profile=profile),
                            )
                        )
                        break
                    except ValueError:
                        continue
            for template in catalogue.templates:
                if template.id.startswith("template:native-diy:"):
                    try:
                        compiled = compile_application(
                            LibraryItem.new(template.label, template.content),
                            model,
                            profile=profile,
                        )
                    except ValueError:
                        continue
                    if isinstance(compiled, CompiledEffect):
                        candidates.append(("native_template", compiled))
                elif isinstance(template.content, NativeEffect):
                    try:
                        compiled = compile_application(
                            LibraryItem.new(template.label, template.content),
                            model,
                            profile=profile,
                        )
                    except ValueError:
                        try:
                            compiled = compile_application(
                                LibraryItem.new(template.label, template.content),
                                model,
                                diy_code=1,
                                profile=profile,
                            )
                        except ValueError:
                            continue
                    if isinstance(compiled, CompiledEffect):
                        candidates.append(("diy", compiled))
            for route, compiled in candidates:
                if not compiled.upload_packets or DIY_ACK_EVIDENCE not in compiled.evidence_codes:
                    continue
                key = (compiled.upload_packets[-1][0], compiled.upload_subtype)
                if key in seen_diy and route != "native_template":
                    continue
                seen_diy.add(key)
                _verify(case_id, model, profile, route, compiled.upload_packets, len(compiled.upload_packets) - 1)

        if profile.music_requires_upload_ack and profile.music_modes:
            for slug in profile.music_modes:
                mode_code = music_code_for(model, slug, profile=profile)
                variant = music_variant(profile, mode_code)
                if not (
                    music_mode_has_parameter_write(model, slug, profile=profile)
                    or (variant is not None and variant.template)
                ):
                    continue
                if variant is not None and variant.requires_physical_ic_count and profile.physical_ic_count is None:
                    continue
                writes = tuple(
                    prepare_music_request(
                        model,
                        slug,
                        42,
                        None,
                        bool(variant and variant.calm_default),
                        {},
                        profile=profile,
                    )
                )
                a3_indices = [index for index, packet in enumerate(writes) if packet[0] == 0xA3]
                if a3_indices:
                    _verify(
                        case_id,
                        model,
                        profile,
                        "music",
                        writes,
                        a3_indices[-1],
                        expected_music_mode=mode_code,
                    )
                    break

        if profile.projector_grammar == "H6093" and profile.projector_control_revision is not None:
            appearance = ProjectorAppearance(
                stars=ProjectorStars(True, 50, False, 0, False, 0),
                enabled=True,
                movement_speed=50,
                brightness=50,
                pattern=0,
                effect_speed=50,
                coarse=((1, 2, 3),),
            )
            packets = build_appearance(appearance, profile)
            _verify(case_id, model, profile, "projector", packets, len(packets) - 2)

        if model == "H60B0" and profile.native_effect_revision:
            rgbic_scene = tuple(fragment_a3(0x0A, bytes(18)))
            _verify(case_id, model, profile, "scene_0a", rgbic_scene, len(rgbic_scene) - 1)

    expected_routes = {
        ("H705A", "scene", 0xA3, 0x02),
        ("H705A", "diy", 0xA3, 0x04),
        ("H705A", "native_template", 0xA3, 0x02),
        ("H705A", "music", 0xA3, 0x41),
        ("H6199-pact1", "palette_diy", 0xA1, 0x02),
        ("H6199", "palette_diy", 0xA3, 0x04),
        ("H6093-original", "projector", 0xA3, 0x0C),
        ("H6093-expanded-pact1", "projector", 0xA3, 0x0C),
        ("H60B0-pact1", "scene", 0xA3, 0x5A),
        ("H60B0-pact1", "scene_0a", 0xA3, 0x0A),
        ("H60B0-pact1", "diy", 0xA3, 0x58),
        ("H60B0-pact1", "diy", 0xA3, 0x5A),
        ("H60B0-pact1", "music", 0xA3, 0x41),
        ("H6139-rgb-scenes", "diy", 0xA1, 0x02),
        ("H6159-owner-revision", "diy", 0xA1, 0x02),
        ("H6159-rgb-scenes", "diy", 0xA1, 0x02),
        ("H60A6", "diy", 0xA3, 0x58),
        ("H60A6", "diy", 0xA4, 0x58),
    }
    assert expected_routes <= tested_routes
    assert echo_music_grammars <= mode_echo_grammars
