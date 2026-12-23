"""Generic consistency over every model in models/."""

import json
import re
from collections import Counter
from dataclasses import replace
from enum import IntEnum
from hashlib import sha256
from itertools import permutations, product
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util.yaml import load_yaml_dict
from kaitaistruct import KaitaiStructError
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.effect_names import every_category, supported_categories
from custom_components.ha_govee_led_ble.effects.compiler import compile_content, reported_signatures
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.effects.layers import preset_layer_content
from custom_components.ha_govee_led_ble.effects.scenes import catalogue_content
from custom_components.ha_govee_led_ble.effects.templates import layered_template, music_template
from custom_components.ha_govee_led_ble.models import catalogue, registry
from custom_components.ha_govee_led_ble.models.catalogue import Scene as CatalogueScene
from custom_components.ha_govee_led_ble.models.catalogue import SceneType, scenes
from custom_components.ha_govee_led_ble.models.geometry import ConfiguredStrings
from custom_components.ha_govee_led_ble.models.layered_presets import DEFAULT_BLANK_LAYER
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    COLOUR_SEGMENTS,
    DISPLAY_SETTING_READS,
    EARLY_GRADUAL_QUERY,
    MUSIC_PALETTE,
    POWER_ON_STATE_QUERY,
    RGBIC_LOCAL_SCENES,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    WIFI_VERSION_READS,
    Capability,
    Case,
    Clock,
    ConnectRead,
    Control,
    EffectKind,
    EffectRoute,
    Evidence,
    Geometry,
    InlineVideoState,
    Model,
    Music,
    MusicMode,
    MusicModeOverride,
    MusicPreset,
    Outcome,
    PaintSpec,
    PictureStyle,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    Register,
    RgbicMusicOptions,
    Rule,
    Scenes,
    SectionLayout,
    Start,
    Transfer,
    VideoLayout,
    VideoMode,
    VideoSetting,
    VideoSubmode,
    When,
    WhiteBalanceScale,
    WholeColourLayout,
    any_identity,
    build,
    outcomes,
    part_mask_bits,
    resolve,
    resolve_rules,
    rgbic_layered_presets,
    rgbic_music,
)
from custom_components.ha_govee_led_ble.protocol.converters import segment_mask_pair
from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard, parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import (
    QUERY_PREFIX,
    BulkAssembly,
    fragment_byte_indexed,
    word_indexed_uploads,
    xor_checksum,
)
from custom_components.ha_govee_led_ble.protocol.writers import (
    bulk_status,
    early_commands,
    effect_bodies,
    paired_colour,
    parts,
    power_on,
    projector,
    standard_commands,
    standard_queries,
    video_settings,
)
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.intents import (
    DISPLAY_SETTING,
    DREAMVIEW_MODULE,
    DREAMVIEW_SAME_BRIGHTNESS,
    Brightness,
    MusicIntent,
    PaintDiy,
    PaletteDiy,
    PartPower,
    Power,
    Query,
    RefreshInstallation,
    Scene,
    SetLightCount,
    SetLogo,
    SetRegister,
    SetSceneGroupLayout,
    SwapParts,
    VideoIntent,
    cancel_light_count,
    evidence,
    frames,
    inline_video,
    picture_capture_video,
)
from custom_components.ha_govee_led_ble.studio import projection
from tests.fake_lamp import bulk_frames, frame
from tests.lamps import HPAGES, HRGBIC, HVIDEO, INDEXED_PARTS, PAIRED_MUSIC, PARTS, SIZED_PALETTE
from tests.models.check import _bar_colour_settings, _recipes, _settings, _templates, check
from tests.models.check import parts as check_parts


def test_sized_palette_variants_must_be_distinct_and_match_the_upload() -> None:
    family = next(iter(SIZED_PALETTE.native_families.values()))
    variant = family.variants[0]
    with pytest.raises(ValueError, match="distinct variants"):
        replace(family, variants=(variant, variant))
    with pytest.raises(ValueError, match="only sized palette"):
        replace(family, body=EffectKind.LAYERED)
    with pytest.raises(ValueError, match="sized palette families"):
        replace(family, transfer=Transfer.EARLY)
    with pytest.raises(ValueError, match="valid palette minimum"):
        replace(variant, palette_min=0)


MODELS = list(registry.MODELS.values())


@pytest.mark.parametrize(
    ("kind", "version", "operation", "default"),
    [
        (SceneType.PLAIN, 2, 0, False),
        (SceneType.PALETTE, 1, 1, False),
        (SceneType.LAYERED, 0, 2, True),
        (SceneType.LAYERED, 1, 3, False),
        (SceneType.LAYERED, 7, 3, False),
        (SceneType.GRAFFITI, 4, 4, True),
        (SceneType.NATIVE, 0, 5, True),
    ],
)
def test_scene_operation_admission(kind: SceneType, version: int, operation: int, default: bool) -> None:
    scene = CatalogueScene("Test", 23, kind, b"", scene_format=version)
    assert Scenes("test").accepts(scene) is default
    axis = Scenes("test", operations=frozenset({operation}))
    assert axis.accepts(scene)
    assert not replace(axis, operations=frozenset()).accepts(scene)
    assert not replace(axis, uploads=False).accepts(scene)


@pytest.mark.parametrize("sku", ["H617A", "H6020", "H6102", "H6125", "H60A6", "H7020", "H7029"])
def test_diy_report_preserves_unsigned_selector_identity(sku: str) -> None:
    model = registry.MODELS[sku]
    root = schema_root(model.schema)
    if model.status.bulk:
        payload = bytes.fromhex("05 03 0a fe ff")
        body = parse(root.BulkPayload, payload, model.segments, model.status.segment_group_size).records[0].body
        (packet,) = bulk_frames(payload)
        reply = status.decode(model, packet, BulkAssembly())
    else:
        packet = frame(0xAA, 5, 10, 0xFE, 0xFF)
        body = parse(root.Notify, packet, model.segments, model.status.segment_group_size).body.body
        reply = status.decode(model, packet)
    assert body.mode_body.signed_code == -2
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("diy", 65534)


@pytest.mark.parametrize(("firmware", "code"), [("1.03.00", 7), ("1.03.01", 263)])
def test_h6102_scene_report_uses_resolved_layout(firmware: str, code: int) -> None:
    model = resolve(registry.MODELS["H6102"], firmware, "1.00.03", ProtocolId(1, 1))
    reply = status.decode(model, frame(0xAA, 5, 4, 7, 1))
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("scene", code)


@pytest.mark.parametrize(
    ("slug", "count", "parameters", "body"),
    [
        ("rhythm", 1, (("soft", True),), "030101010203"),
        ("flowing_light", 2, (("direction", "up"),), "89020102030405060200"),
        ("flow", 1, (("groups", 3), ("direction", "reverse")), "5901010203010305"),
        ("light_waves", 1, (("sync", True),), "630101020301"),
        ("hopping", 4, (("background", (13, 14, 15)),), "48040102030405060708090a0b0c0d0e0f030000"),
    ],
)
def test_h7046_music_companions_and_sensitivity(
    slug: str, count: int, parameters: tuple[tuple[str, object], ...], body: str
) -> None:
    model = registry.MODELS["H7046"]
    data = bytes.fromhex(body)
    palette = ((1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12))
    intent = MusicIntent(slug, 90, palette=palette[:count], parameters=parameters, power_on=False)
    selector = frame(0x33, 0x05, 0x13, data[0], 90)
    assert frames(model, intent) == [*fragment_byte_indexed(0x41, data), selector]
    assert frames(model, MusicIntent(slug, 90, sensitivity_only=True)) == [selector]


@pytest.mark.parametrize("protocol", [ProtocolId(1, 1), ProtocolId(2, 1)])
def test_h6042_music_repeats_style_and_bass_in_the_selector(protocol: ProtocolId) -> None:
    model = resolve(registry.MODELS["H6042"], "1.00.06", "3.05.01", protocol)
    options = (("style", "soft"), ("heavy_bass", True))
    intent = MusicIntent("rhythm", 90, palette=((1, 2, 3),), parameters=options, power_on=False)
    selector = frame(0x33, 5, 0x13, 90, 75, 1, 1)
    assert frames(model, intent) == [*fragment_byte_indexed(0x41, bytes.fromhex("4b 01 01 02 03 01 01")), selector]
    assert frames(model, MusicIntent("rhythm", 90, parameters=options, sensitivity_only=True)) == [selector]
    reply = status.decode(model, frame(0xAA, 5, 0x13, 90, 75, 1, 1))
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("music", 75)


def test_h7046_music_reports_do_not_interpret_palette_bytes_as_inline_style() -> None:
    model = registry.MODELS["H7046"]
    reply = status.decode(model, frame(0xAA, 0x05, 0x13, 0x51, 0x63, 8, 1, 255, 0, 0))
    assert isinstance(reply, status.Reply)
    assert reply.fields == {"mode": ("music", 0x51)}
    (packet,) = bulk_frames(bytes.fromhex("05021348010101"))
    reply = status.decode(model, packet, BulkAssembly())
    assert isinstance(reply, status.Reply)
    assert reply.fields == {"mode": ("music", 0x48), "power": True}


def test_h7046_grouped_ack_has_no_native_scene_prefix() -> None:
    model = registry.MODELS["H7046"]
    assert status.decode(model, frame(0xA4, 0x62, 0, 1)) == status.Ack(("ack", 0xA4, 0x62), True)
    assert status.decode(model, frame(0xA4, 0x62, 1, 0)) == status.Ack(("ack", 0xA4, 0x62), False)


@pytest.mark.parametrize(
    ("sku", "scene", "start"),
    [
        ("H60A6", "sunrise", "a40000 01 0c00 58 20 010101"),
        ("H60A6", "graffiti", "a300 01 06 58 5400 02"),
        ("H7046", "peach blossom", "a300 01 02 58 09 64 04"),
        ("H7046", "lilac blossom b", "a300 01 02 58 0b 50 00"),
        ("H7046", "spring morning glow", "a40000 01 1c00 62 00 04 02"),
        ("H7046", "meteor", "a300 01 06 02 03 1a00"),
        ("H1771", "tranquility", "a300 01 02 58 1600 0600"),
    ],
)
def test_native_scenes_leave_out_the_catalogue_marker(sku: str, scene: str, start: str) -> None:
    model = resolve(registry.MODELS[sku], "1.01.26", "3.07.01", ProtocolId(1, 2))
    assert model.scenes is not None
    sent = frames(model, Scene(scene))
    assert sent[0].startswith(bytes.fromhex(start))
    assert sent[-1] == standard_commands.scene_selector(model.scenes.by_name[scene].code)


def test_a_native_scene_without_its_marker_is_refused() -> None:
    family = registry.MODELS["H60A6"].native_families[797]
    assert family.from_catalogue(family.to_catalogue(b"\x01")) == b"\x01"
    with pytest.raises(ValueError, match="no marker"):
        family.from_catalogue(b"\x01")


def test_combined_installed_count_uses_factory_limit_after_reconnect() -> None:
    base = registry.MODELS["H7046"]
    model = resolve(base, "1.01.26", "3.07.01", (1, 3), lights=554)
    assert model.segments == 10
    (packet,) = bulk_frames(bytes.fromhex("4003044c14010101"))
    reply = status.decode(model, packet, BulkAssembly(), factory_geometry=lambda: base.geometry)
    assert isinstance(reply, status.Reply)
    assert reply.fields == {"physical_ic_count": 1100, "power": True}
    assert reply.identity == {"physical_ic_count": "1100"}


@pytest.mark.parametrize(("payload", "sensitivity"), [("05021304", None), ("0503130442", 66)])
def test_bulk_music_sensitivity_stays_inside_its_record(payload: str, sensitivity: int | None) -> None:
    records = parse(schema_root("h60a6").BulkPayload, bytes.fromhex(payload + "010101"), 1, 1).records
    assert getattr(records[0].body.mode_body, "raw_sensitivity", None) == sensitivity
    assert records[1].domain == 1


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"sku": "OTHER"}, "invalid scene catalogue"),
        ({"speed": {"default_index": 0}}, "unsupported scene speed"),
        ({"speed": {"minimum": 1, "maximum": 10, "default": 11}}, "invalid matrix speed"),
    ],
)
def test_catalogue_refuses_misidentified_or_malformed_scenes(monkeypatch, change, message) -> None:
    row = {"name": "Rain", "category_id": 1, "code": 1, "scene_type": 2, "scene_id": 1, "effect_id": 1}
    data = {
        "schema_version": 1,
        "sku": change.get("sku", "HTEST"),
        "categories": [{"id": 1, "name": "Weather"}],
        "effects": [{**row, **change}],
    }
    monkeypatch.setattr(catalogue, "raw_catalogue", lambda _: data)
    with pytest.raises(ValueError, match=message):
        scenes("htest")


@pytest.mark.parametrize(
    "sku",
    (
        "H1771 H1A42 H1A43 H1AB2 H6006 H6008 H600A H600B H601C H6020 H6022 H6046 H6053 H605C H6072 H6076 H607C H6093 "
        "H6097 H6099 H60A1 H60A6 H60B0 H60B2 H6102 H6117 H6125 H6127 H612A H6138 H6139 H613B H613C H613D H613E "
        "H6159 H617A H617C H617E H617F "
        "H6181 H6182 H618A H6199 H619A H61E5 H61F5 H66A0 H7020 H7025 H7029 H705A H70C2 H8604"
    ).split(),
)
@pytest.mark.parametrize(("music", "expected"), [(b"\0\0", 0), (b"\x34\x12", 0x1234)])
def test_scene_activation_keeps_music_code_separate(sku: str, music: bytes, expected: int) -> None:
    packet = frame(0x33, 5, 4, 0x92, 1, music, 0xAB, 0xCD)
    write = parse(schema_root(registry.MODELS[sku].schema).Write, packet)
    scene = write.body.body.sub_body
    assert (scene.code, scene.music_code) == (402, expected)


@pytest.mark.parametrize("sku", ["H6099", "H66A0", "H8604", "H6199"])
def test_video_scene_uploads_exclude_graffiti_and_native_operations(sku: str) -> None:
    scenes = resolve(registry.MODELS[sku], "1.10.00", "1.00.02", ProtocolId(1, 1)).scenes
    assert scenes is not None
    assert scenes.accepts(CatalogueScene("Layered", 401, SceneType.LAYERED, b"", scene_format=1))
    for kind in (SceneType.GRAFFITI, SceneType.NATIVE):
        assert not scenes.accepts(CatalogueScene("Unsupported", 401, kind, b""))


@pytest.mark.parametrize("sku", ["H617A", "H617C", "H617E", "H617F", "H618A", "H619A"])
@pytest.mark.parametrize("firmware", ["1.05.99", "1.06.00"])
def test_segmented_scene_operations(sku: str, firmware: str) -> None:
    model = registry.MODELS[sku]
    scenes = resolve(model, firmware, "1.00.03", min(model.identity.protocol_ids)).scenes
    assert scenes is not None
    assert scenes.accepts(CatalogueScene("Original", 401, SceneType.LAYERED, b""))
    assert scenes.accepts(CatalogueScene("Extended", 402, SceneType.LAYERED, b"", scene_format=1)) == (
        firmware == "1.06.00"
    )
    assert not scenes.accepts(CatalogueScene("Graffiti", 403, SceneType.GRAFFITI, b""))


@pytest.mark.parametrize("protocol", [ProtocolId(1, 1), ProtocolId(2, 1)])
def test_h600b_scene_operations(protocol: ProtocolId) -> None:
    model = resolve(registry.MODELS["H600B"], "1.00.11", "4.01.01", protocol)
    assert model.scenes is not None
    for kind in (SceneType.PLAIN, SceneType.PALETTE):
        assert model.scenes.accepts(CatalogueScene("Supported", 401, kind, b""))
    for kind in (SceneType.LAYERED, SceneType.GRAFFITI, SceneType.NATIVE):
        assert not model.scenes.accepts(CatalogueScene("Unsupported", 401, kind, b""))


def test_h6046_held_poll_keeps_state_and_segments_fresh() -> None:
    model = registry.MODELS["H6046"]
    assert {
        PolledRead(Read.POWER, Clock.EVERY_POLL),
        PolledRead(Read.BRIGHTNESS, Clock.STATE),
        PolledRead(Read.COLOUR_MODE, Clock.STATE),
        PolledRead(Read.SEGMENTS, Clock.SEGMENTS),
    } <= set(model.status.polled)


@pytest.mark.parametrize(("sku", "firmware"), [("H6046", "1.00.00"), ("H6053", "1.00.11"), ("H6053", "1.00.12")])
def test_bar_part_flags_follow_the_reference(sku: str, firmware: str) -> None:
    model = resolve(registry.MODELS[sku], firmware, "1.00.00", (1, 1))
    for wire_mask in range(256):
        packet = frame(QUERY_PREFIX, 0x33, wire_mask)
        reply = status.decode(model, packet)
        mask = wire_mask if wire_mask in (0x00, 0x01, 0x10, 0x11) else 0
        assert reply == status.Reply(("parts", 0), {("part", 0): bool(mask & 0x01), ("part", 4): bool(mask & 0x10)})
        parsed = parse(schema_root(model.schema).Notify, packet, model.segments, model.status.segment_group_size)
        assert parsed.body.body.wire_mask == wire_mask


def test_h6046_whole_bar_mode_reads_segmented_kelvin() -> None:
    reply = status.decode(
        registry.MODELS["H6046"],
        frame(QUERY_PREFIX, 0x05, 0x0D, bytes.fromhex("000fa00000")),
    )
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("static", None)
    assert reply.fields[("bar_kelvin", 1)] == 4000
    assert reply.fields[("bar_kelvin", 2)] == 0
    assert all(reply.fields[("colour", section)] == 4000 for section in range(1, 6))
    assert all(("colour", section) not in reply.fields for section in range(6, 11))


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param("056301112233445566", id="without-style"),
        pytest.param("05630001112233445566", id="with-style"),
    ],
)
def test_h6046_music_mode_identity_ignores_ambiguous_style_layout(payload: str) -> None:
    reply = status.decode(registry.MODELS["H6046"], frame(QUERY_PREFIX, 0x05, 0x13, bytes.fromhex(payload)))
    assert isinstance(reply, status.Reply) and reply.fields == {"mode": ("music", 5)}


def test_h6046_accepts_a_palette_scene_upload_and_its_acknowledgement() -> None:
    model = registry.MODELS["H6046"]
    assert model.scenes is not None
    model = replace(model, scenes=replace(model.scenes, catalogue="h600a"))
    assert model.scenes is not None
    key, scene = next((key, scene) for key, scene in model.scenes.by_name.items() if scene.template == (1172, 1234))

    sent = frames(model, Scene(key))
    assert guard(model.schema, sent) == sent
    assert sent[0][4] == 0x01
    assert sent[-1] == standard_commands.scene_selector(scene.code)
    assert status.reply_keys(model, sent) == [None] * (len(sent) - 2) + [("ack", 0xA3, 0x01), ("ack", 0x33, 5)]
    assert status.decode(model, frame(0xA3, 0x01, 0, 1)) == status.Ack(("ack", 0xA3, 0x01), True)
    assert status.decode(model, frame(0xA3, 0x01, 1, 0)) == status.Ack(("ack", 0xA3, 0x01), False)


def test_h6046_admits_structural_graffiti_uploads() -> None:
    model = registry.MODELS["H6046"]
    sent = effect_bodies.graffiti_scene(bytes.fromhex("01000000000000000100000000"))
    assert guard(model.schema, sent) == sent
    assert status.reply_keys(model, sent) == [None] * (len(sent) - 1) + [("ack", 0xA3, 0x07)]
    with pytest.raises(RefusedFrameError):
        guard(HPAGES.schema, sent)


@pytest.mark.parametrize("index", [-1, 3, True])
def test_indexed_part_checker_rejects_invalid_indices(index) -> None:
    assert not check_parts(INDEXED_PARTS)
    model = replace(INDEXED_PARTS, parts=(replace(INDEXED_PARTS.parts[0], enable=index),))
    assert any("indexed parts need" in error for error in check_parts(model))


@pytest.mark.parametrize("combined", ["writer", "read", "default"])
def test_indexed_part_checker_keeps_combined_contract_separate(combined) -> None:
    model = INDEXED_PARTS
    if combined == "read":
        model = replace(model, status=replace(model.status, bulk=frozenset({Read.PARTS})))
    else:
        writers = (
            replace(model.commands.writers, part_mask=parts.combined)
            if combined == "writer"
            else PARTS.commands.writers
        )
        model = replace(model, commands=replace(model.commands, writers=writers))
    assert any("indexed parts need" in error for error in check_parts(model))


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_brightness_reports_use_the_resolved_register(model: Model) -> None:
    for resolved in outcomes(model):
        offset = b"\x02" if model.sku == "H607C" else b""  # its report puts another byte first
        raw = (bytes([0xEE, 0x20]) + offset + bytes([resolved.commands.brightness(50)])).ljust(19, b"\0")
        packet = raw + bytes([xor_checksum(raw)])
        assert status.decode(resolved, packet) == status.Reply((status.REPORT, 0x20), {"brightness": 50})


@pytest.mark.parametrize(
    ("pair", "hardware", "raw"),
    [
        ((1, 1), None, 254),
        ((1, 2), "2.01.00", 254),
        ((2, 1), "1.00.02", 100),
        ((2, 2), "1.00.02", 100),
        ((3, 1), "1.00.02", 100),
    ],
)
def test_h6117_brightness_follows_protocol(pair: tuple[int, int], hardware: str | None, raw: int) -> None:
    model = resolve(registry.MODELS["H6117"], "1.06.00", hardware, ProtocolId(*pair))
    assert frames(model, Brightness(100)) == [frame(0x33, 4, raw)]
    assert status.decode(model, frame(0xEE, 0x20, raw)) == status.Reply((status.REPORT, 0x20), {"brightness": 100})


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"inline_zones": True}, "picture/capture video cannot also use inline video"),
        ({"three_submodes": True}, "picture/capture video cannot also use inline video"),
        ({"modes": (VideoMode("movie", 2),)}, "picture/capture video requires movie/game sources and a mode read"),
    ],
)
def test_picture_capture_layout_rejects_incompatible_axes(changes, error) -> None:
    assert HVIDEO.video is not None
    model = replace(HVIDEO, video=replace(HVIDEO.video, layout=VideoLayout.PICTURE_CAPTURE, **changes))
    assert error in _settings(model)


@pytest.mark.parametrize(
    ("layout", "inline"),
    [
        (VideoLayout.PICTURE_CAPTURE, False),
        (VideoLayout.PICTURE_CAPTURE_NORMALISED, False),
        (VideoLayout.STANDARD, True),
    ],
)
@pytest.mark.parametrize("mode", ["movie", "game"])
@pytest.mark.parametrize("fields", [{}, {"saturation": 43}])
def test_fresh_video_templates_admit_partial_requests_without_physical_frames(layout, inline, mode, fields) -> None:
    assert HVIDEO.video is not None
    model = replace(HVIDEO, video=replace(HVIDEO.video, layout=layout, inline_zones=inline))
    content = {"kind": "video", "mode": mode, **fields}
    with patch("tests.models.check._authored", return_value={"partial": content}):
        assert _templates(model) == []
    with pytest.raises(ValueError, match="requires a fresh mode reply"):
        frames(model, compile_content(model, content).intent)


@pytest.mark.parametrize(
    ("fields", "error"),
    [
        ({"brightness": 43}, "has no video setting brightness"),
        ({"saturation": 0}, "saturation must be an integer from"),
        ({"sound_effects": True}, "does not support video sound_effects"),
        ({"black_border": True}, "does not support video black_border"),
    ],
)
def test_fresh_video_templates_refuse_invalid_fields_and_unsupported_settings(fields, error) -> None:
    assert HVIDEO.video is not None
    model = replace(HVIDEO, video=replace(HVIDEO.video, layout=VideoLayout.PICTURE_CAPTURE))
    content = {"kind": "video", "mode": "movie", **fields}
    with patch("tests.models.check._authored", return_value={"invalid": content}):
        assert any(error in alarm for alarm in _templates(model))


@pytest.mark.parametrize(("mode", "accepted"), [(0, True), (1, True), (0x30, False), (0x31, False)])
def test_h6179_accepts_only_inline_whole_music_writes(mode: int, accepted: bool) -> None:
    raw = bytes([0x33, 0x05, 0x0E, mode, 42]) + bytes(14)
    packet = raw + bytes([xor_checksum(raw)])
    if accepted:
        assert guard("h6179", [packet]) == [packet]
    else:
        with pytest.raises(RefusedFrameError):
            guard("h6179", [packet])


@pytest.mark.parametrize(("sensitivity", "colour_flag"), [(99, 2), (255, 0), (255, 255)])
def test_h6179_music_replies_accept_noncanonical_report_values(sensitivity: int, colour_flag: int) -> None:
    model = registry.MODELS["H6179"]
    raw = bytes([0xAA, 0x05, 0x0E, 0, sensitivity, colour_flag, 17, 34, 51]) + bytes(10)
    reply = status.decode(model, raw + bytes([xor_checksum(raw)]))
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("music", 0)


@pytest.mark.parametrize("lamp", ["H6179"], indirect=True)
def test_h6179_styled_report_identifies_music_and_its_settings(listening_device) -> None:
    device, notify = listening_device
    device.advertisement({0x8803: bytes.fromhex("ec000101")}, "ihoment_H6179_EEFF")
    device.identity.update({"firmware": "1.03.00", "hardware": "1.00.03"})
    raw = bytes.fromhex("aa 05 0e 01 25 01 12 34 56").ljust(19, b"\x00")
    notify(raw + bytes([xor_checksum(raw)]))
    assert device.state.reported("mode") == ("music", 1)
    observed = device.state.inline_music
    assert observed is not None and observed.sensitivity == 37 and observed.colour == (18, 52, 86)


@pytest.mark.parametrize("body", [b"", b"\x01", bytes(range(256))])
def test_h6179_refuses_all_byte_indexed_upload_bodies(body: bytes) -> None:
    with pytest.raises((KaitaiStructError, EOFError, ValueError)):
        parse(schema_root("h6179").UploadBody, body)


def test_models_found() -> None:
    assert MODELS


def test_rgbic_energetic_companion_precedes_selector_only_when_requested() -> None:
    music = Music(recipe=Recipe.RGBIC, rgbic=RgbicMusicOptions(energetic_companion=True))
    model = resolve(replace(HRGBIC, music=music), None, None)
    intent = MusicIntent("energetic", power_on=False)
    selector = frames(resolve(HRGBIC, None, None), intent)
    assert len(selector) == 1 and selector[0][:5] == bytes.fromhex("33 05 13 05 63")
    body = bytes.fromhex("05 07 ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff 8b00ff 01 00")
    assert frames(model, intent) == fragment_byte_indexed(0x41, body) + selector
    edited = replace(intent, palette=((1, 2, 3),))
    assert frames(model, edited) == fragment_byte_indexed(0x41, bytes.fromhex("05 01 010203 01 00")) + selector


def test_rgbic_music_recipe_preserves_declared_selector_codes() -> None:
    model = replace(
        HRGBIC,
        music=Music(
            recipe=Recipe.RGBIC,
            modes=(
                MusicMode("energetic", 0x10),
                MusicMode("rhythm", 0x11),
                MusicMode("spectrum", 0x12),
                MusicMode("rolling", 0x13),
            ),
        ),
    )
    resolved = resolve(model, "1.03.01", "1.00.03", ProtocolId(10, 1))
    assert resolved.music is not None
    assert [mode.code for mode in resolved.music.modes[:4]] == [0x10, 0x11, 0x12, 0x13]
    assert next(mode for mode in resolved.music.modes if mode.slug == "piano_keys").preset is not None


@pytest.mark.parametrize(
    ("sku", "count"),
    [("H1A43", 20), ("H617A", 15), ("H617C", 30), ("H617E", 30), ("H617F", 45), ("H618A", 15), ("H619A", 20)],
)
@pytest.mark.parametrize("protocol_id", [None, ProtocolId(10, 1)])
def test_physical_paint_requires_a_destination(sku, count, protocol_id) -> None:
    model = resolve(registry.MODELS[sku], "1.06.00", "1.00.03", protocol_id)
    content = {
        "kind": "painted",
        "effect": "clockwise",
        "speed": 50,
        "brightness": 80,
        "segments": [None] * (count - 1) + [[255, 0, 0]],
    }
    for code in (None, 0, 241, 800):
        with pytest.raises(EffectError, match="DIY destination"):
            compile_content(model, content, diy_code=code)
    for code in (1, 240):
        sent = frames(model, compile_content(model, content, diy_code=code).intent)
        assert sent[0].startswith(bytes.fromhex("a3000102030932500000000101ff0000") + bytes([count - 1]))
        assert sent[-1][:5] == bytes((0x33, 5, 0x0A, code, 0))


@pytest.mark.parametrize(
    ("style", "direction"),
    [("clockwise", 9), ("counter_clockwise", 10), ("cycle", 2), ("gradient", 19), ("twinkle", 15), ("breathe", 20)],
)
@pytest.mark.parametrize(
    ("sku", "protocol", "count", "slot", "start"),
    [
        ("H1A42", ProtocolId(1, 2), 12, 24, 24),
        ("H1A43", ProtocolId(1, 3), 20, 24, 24),
        ("H1AB2", ProtocolId(1, 2), 50, 37, 37),
    ],
)
def test_physical_paint_upload_uses_direction_not_catalogue_id(
    style: str, direction: int, sku: str, protocol: ProtocolId, count: int, slot: int | None, start: int
) -> None:
    model = resolve(registry.MODELS[sku], None, None, protocol)
    content = {
        "kind": "painted",
        "effect": style,
        "speed": 50,
        "brightness": 80,
        "segments": [None] * (count - 1) + [[255, 0, 0]],
    }
    sent = frames(model, compile_content(model, content, diy_code=slot).intent)
    assert sent[0][:8] == bytes((0xA3, 0, 1, 2, 3, direction, 50, 80))
    assert sent[0][8:17] == bytes.fromhex("0000000101ff0000") + bytes([count - 1])
    assert sent[-1][:5] == bytes((0x33, 5, 0x0A, start, 0))


def test_h60a6_native_paint_uses_its_own_family() -> None:
    model = registry.MODELS["H60A6"]
    preset = projection.templates(model)["template:native:15"]
    assert preset["family"] == 798
    sent = frames(model, compile_content(model, preset).intent)
    [(_, envelope)] = word_indexed_uploads(sent)
    assert envelope[3:].startswith(bytes.fromhex("58 20 000000 64 01 01"))
    assert sent[-1] == standard_commands.diy_selector(254)
    with pytest.raises(EffectError, match="native effect family"):
        compile_content(model, {**preset, "family": 774})


def test_paint_maps_the_centre_and_each_ring() -> None:
    model = registry.MODELS["H60A6"]
    paint = projection.catalogue(model)["painted"]
    assert paint["count"] == 133
    segments = [[1, 2, 3] if i in (0, 1, 13, 37, 73, 121) else None for i in range(paint["count"])]
    content = {"kind": "painted", **paint["defaults"], "segments": segments, "background": paint["background"]}
    sent = frames(model, compile_content(model, content).intent)
    [(_, envelope)] = word_indexed_uploads(sent)
    assert envelope == bytes.fromhex(
        "01 0300 58 20 ffffff 64 00 01 1a00 03 0d00 0100 0600 010203 847d6a4c2205 01326401 1027 00000000"
    )
    parse(schema_root(model.schema).WordIndexedUploadBody, envelope)
    assert sent[-1] == standard_commands.diy_selector(800)
    with pytest.raises(EffectError, match="133 lights"):
        compile_content(model, {**content, "segments": segments[:-1]})
    with pytest.raises(EffectError, match="only from code 800"):
        compile_content(model, content, diy_code=254)


@pytest.mark.parametrize(("firmware", "limit", "styles"), [("1.01.19", 4, [6, 7]), ("1.01.20", 8, [8, 6, 7])])
def test_h6127_original_palette_limits(firmware: str, limit: int, styles: list[int]) -> None:
    model = resolve(registry.MODELS["H6127"], firmware, "1.00.01", (1, 1))
    assert model.palette is not None
    assert {family.code: family.palette_max for family in model.palette.families} == dict.fromkeys(range(5), limit)
    assert [style.code for style in model.palette.families[-1].substyles] == styles


def _saved_palette(combined: bool) -> dict[str, object]:
    content: dict[str, object] = {"kind": "palette", "speed": 50, "palette": [[1, 2, 3], [4, 5, 6]]}
    if combined:
        content.update(kind="palette_combined", effects=[{"family": 0, "variant": 0}, {"family": 1, "variant": 0}])
    else:
        content.update(family=0, variant=0)
    return content


@pytest.mark.parametrize("sku", ["H1AB2", "H612A", "H61E5", "H61F5", "H6072", "H6076"])
def test_strip_editor_requires_a_confirmed_slot(sku: str) -> None:
    base = registry.MODELS[sku]
    for pair in base.identity.protocol_ids:
        model = resolve(base, "1.06.00", "1.00.03", pair)
        assert model.lights
        paint = {
            "kind": "painted",
            "effect": "clockwise",
            "speed": 50,
            "brightness": 80,
            "segments": [[255, 0, 0]] * model.lights,
        }
        for content, subtype in ((paint, 3), (_saved_palette(False), 4), (_saved_palette(True), 4)):
            for slot in (None, 0, 241):
                with pytest.raises(EffectError, match="DIY destination"):
                    compile_content(model, content, diy_code=slot)
            sent = frames(model, compile_content(model, content, diy_code=37).intent)
            assert sent[0][4] == subtype
            assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")


@pytest.mark.parametrize(
    ("sku", "protocol", "transport"),
    [
        ("H6179", (1, 1), 0xA1),
        ("H6182", None, 0xA1),
        ("H6182", (2, 1), 0xA3),
        ("H6046", (1, 1), 0xA3),
        ("H6046", (2, 1), 0xA3),
    ],
)
def test_rgb_palette_controller_and_saved_slot(sku, protocol, transport) -> None:
    model = resolve(registry.MODELS[sku], "1.03.00", "1.00.03", protocol)
    for combined in (False, True):
        content = _saved_palette(combined)
        with pytest.raises(EffectError, match="DIY destination"):
            compile_content(model, content)
        sent = frames(model, compile_content(model, content, diy_code=17).intent)
        assert sent[0][0] == transport
        assert sent[-1][:5] == bytes.fromhex("33050a1100")


def test_h607c_sketch_is_not_a_saved_palette() -> None:
    model = registry.MODELS["H607C"]
    content = {"kind": "painted", "effect": "clockwise", "speed": 50, "brightness": 80, "segments": [[255, 0, 0]] * 144}
    assert frames(model, compile_content(model, content).intent)[-1][:5] == bytes.fromhex("33050a2003")
    with pytest.raises(EffectError, match="only from code 800"):
        compile_content(model, content, diy_code=37)


@pytest.mark.parametrize("pact", [1, 2])
@pytest.mark.parametrize(("firmware", "prefix"), [("1.03.00", 37), ("1.03.01", 0xFE)])
@pytest.mark.parametrize("combined", [False, True])
def test_h6102_saved_palette_prefix_changes_at_remap(pact: int, firmware: str, prefix: int, combined: bool) -> None:
    model = resolve(registry.MODELS["H6102"], firmware, "1.00.03", (1, pact))
    sent = frames(model, compile_content(model, _saved_palette(combined), diy_code=37).intent)
    assert sent[1].startswith(bytes((0xA1, 2, 1, prefix)))
    assert sent[-1].startswith(bytes.fromhex("33 05 0a 25 00"))


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware"),
    [
        ("H6125", 1, "1.03.00"),
        ("H6125", 1, "1.06.00"),
        ("H6125", 10, "1.06.00"),
        ("H6127", 1, "1.06.00"),
        ("H6127", 10, "1.06.00"),
        ("H6117", 1, "1.06.00"),
        ("H6117", 2, "1.06.00"),
        ("H6117", 3, "1.06.00"),
        ("H617A", 10, "1.06.00"),
        ("H617C", 10, "1.06.00"),
        ("H617E", 10, "1.06.00"),
        ("H617F", 10, "1.06.00"),
        ("H618A", 2, "1.06.00"),
        ("H618A", 3, "1.06.00"),
        ("H619A", 2, "1.06.00"),
    ],
)
@pytest.mark.parametrize("combined", [False, True])
def test_saved_palette_destination_is_independent_of_upload_prefix(
    sku: str, protocol: int, firmware: str, combined: bool
) -> None:
    model = resolve(registry.MODELS[sku], firmware, "1.00.03", (protocol, 1))
    content = _saved_palette(combined)
    for code in (None, 0, 241):
        with pytest.raises(EffectError, match="DIY destination"):
            compile_content(model, content, diy_code=code)
    sent = frames(model, compile_content(model, content, diy_code=37).intent)
    if protocol == 1:
        assert sent[1].startswith(bytes.fromhex("a1 02 01 fe"))
    else:
        assert sent[0][0] == 0xA3
    assert sent[-1].startswith(bytes.fromhex("33 05 0a 25 00"))


def test_h6127_temperature_range_changes_with_the_controller() -> None:
    model = registry.MODELS["H6127"]
    original = resolve(model, "1.03.00", "1.00.03", (1, 1))
    remapped = resolve(model, "1.03.01", "1.00.03", (1, 1))
    for lamp, bounds in ((original, (2700, 6500)), (remapped, (2000, 9000))):
        kelvin = lamp.commands.kelvin
        assert kelvin is not None and kelvin.display_bounds == bounds
        assert (kelvin(1000)[0], kelvin(10000)[0]) == bounds


def test_h6127_protocol_10_3_blends_on_the_modern_register() -> None:
    model = resolve(registry.MODELS["H6127"], "2.04.00", "2.01.00", (10, 3))
    assert Read.GRADUAL in model.setting_reads
    assert frames(model, Query(Read.GRADUAL))[0][:2] == bytes.fromhex("aa a3")
    for value in (0, 1):
        assert frames(model, SetRegister(Register.GRADUAL, value))[0][:3] == bytes((0x33, 0xA3, value))


@pytest.mark.parametrize(
    "model",
    [
        registry.MODELS["H619A"],
        resolve(registry.MODELS["H617A"], "3.02.24", "3.01.01", (10, 1)),
        resolve(registry.MODELS["H6199"], "1.10.04", "3.02.01", (2, 1)),
        resolve(registry.MODELS["H6072"], "1.06.10", "1.00.05", (2, 1)),
        resolve(registry.MODELS["H6127"], "1.03.01", "1.00.03", (1, 2)),
        resolve(registry.MODELS["H6127"], "1.04.00", "1.00.02", (1, 1)),
        resolve(registry.MODELS["H6127"], "2.04.00", "2.01.00", (10, 3)),
    ],
)
def test_authored_layers_use_their_own_default_destination(model: Model) -> None:
    content = {"kind": "layered", "layers": [preset_layer_content(DEFAULT_BLANK_LAYER)]}

    default = compile_content(model, content)
    assert default.mode == ("scene", 402)
    assert frames(model, default.intent)[-1] == standard_commands.scene_selector(402)

    explicit = compile_content(model, content, diy_code=0x1234)
    assert explicit.mode == ("scene", 0x1234)
    assert frames(model, explicit.intent)[-1] == standard_commands.scene_selector(0x1234)


@pytest.mark.parametrize(
    ("preset", "mode", "selector", "movement"),
    [
        (16, ("scene", 2002), "330504d207", (0x10,) * 5),
        (17, ("scene", 508), "330504fc01", (0x17, 0x15, 0x17, 0x15, 0x17)),
    ],
)
def test_h1ab2_five_band_editor_starts(
    preset: int, mode: tuple[str, int], selector: str, movement: tuple[int, ...]
) -> None:
    model = resolve(registry.MODELS["H1AB2"], None, None, lights=1)
    effect = compile_content(model, layered_template(model, preset), draft=True)
    saved = compile_content(model, layered_template(model, preset))
    assert saved.mode == ("scene", 504 if preset == 16 else 508)
    packets = frames(model, effect.intent)
    assert effect.mode == mode
    assert packets[-1][:5] == bytes.fromhex(selector)
    assert packets[0][4:6] == bytes.fromhex("0205")
    body = b"".join(packet[2:-1] for packet in packets[:-1])[4:]
    for area, flags in zip(range(0x20, 0x2A, 2), movement, strict=True):
        record, body = body[1 : body[0] + 1], body[body[0] + 1 :]
        assert record[:4] == bytes((area, 0, 0, 1))
        assert (record[-4:-1] if preset == 16 else record[-7:-4]) == bytes((flags, 0, 252))


@pytest.mark.parametrize("slots", [3, 4])
def test_combined_segment_page_requires_four_wire_slots(slots: int) -> None:
    model = resolve(registry.MODELS["H6076"], "1.02.00", "1.00.00", (2, 1))
    payload = bytes([0xA5, 1 + slots * 4, 2, *([50, 1, 2, 3] * slots)])
    pending = BulkAssembly()
    result = [status.decode(model, packet, pending) for packet in bulk_frames(payload)][-1]
    if slots == 3:
        assert result is None
    else:
        assert isinstance(result, status.Reply)
        assert result.fields[("colour", 7)] == (1, 2, 3)


def test_segment_action_pickers_offer_every_models_segments() -> None:
    services = load_yaml_dict(str(Path(registry.__file__).parents[1] / "services.yaml"))
    pickers = [
        field["selector"]["select"]["options"]
        for action in services.values()
        for name, field in action.get("fields", {}).items()
        if name == "segments"
    ]
    most = max(
        max(
            (m.geometry.sections.max_sections if isinstance(m.geometry.sections, SectionLayout) else m.segments)
            for m in outcomes(model)
        )
        for model in MODELS
    )
    assert pickers and all(options == [str(n) for n in range(1, most + 1)] for options in pickers)


def _matchers(sku: str) -> list[str]:
    """The names a model advertises under, as the manifest matches them."""
    bare = sku.removeprefix("H")
    return [
        *(f"{brand}_{sku}_?*" for brand in ("ihoment", "Govee", "Minger", "GBK")),
        f"GV{sku}_?*",
        f"GV{sku}????*",
        f"GV{bare}????*",
    ]


def test_readme_support_matches_registered_models() -> None:
    readme = (Path(__file__).parents[2] / "README.md").read_text(encoding="utf-8")
    support = readme.split("## Device support", 1)[1].split("\n## ", 1)[0]
    listed = re.findall(r"\*\*(H[0-9A-Z]{4})\*\*", support)
    assert sorted(listed) == sorted(model.sku for model in MODELS)


@pytest.mark.parametrize(
    ("firmware", "hardware", "pair", "levels"),
    [
        ("1.05.99", "1.00.01", ProtocolId(2, 1), False),
        ("1.06.00", "1.00.00", ProtocolId(2, 1), False),
        ("1.06.00", "1.00.01", ProtocolId(2, 1), True),
        ("1.04.00", "2.01.00", ProtocolId(1, 1), True),
        ("0.00.00", "2.01.00", ProtocolId(2, 1), False),
        ("1.06.00", "0.00.00", ProtocolId(2, 1), False),
    ],
)
def test_h6144_section_layout_follows_versions_not_protocol(firmware, hardware, pair, levels) -> None:
    model = resolve(registry.MODELS["H6144"], firmware, hardware, pair)
    assert (Capability.SEGMENT_BRIGHTNESS in model.capabilities) is levels
    assert model.status.page_size == (3 if levels else 4)
    assert (model.status.queries.segments is COLOUR_SEGMENTS) is not levels
    assert (model.paint is not None) is levels


def test_h6144_colour_brightness_and_music_gates() -> None:
    model = registry.MODELS["H6144"]
    original = resolve(model, "1.03.99", "1.00.01", ProtocolId(1, 1))
    early = resolve(model, "1.05.99", "1.00.01", ProtocolId(1, 1))
    current = resolve(model, "1.08.06", "1.00.01", ProtocolId(1, 1))
    bk = resolve(model, "2.04.00", "2.01.00", ProtocolId(2, 1))
    assert model.lights == 50 and model.segments == 15
    assert early.status.queries.segments is COLOUR_SEGMENTS and early.status.page_size == 4
    assert Capability.SEGMENT_BRIGHTNESS not in early.capabilities
    assert current.status.queries.segments is not COLOUR_SEGMENTS and current.status.page_size == 3
    assert Capability.SEGMENT_BRIGHTNESS in current.capabilities
    assert frames(current, Brightness(50)) == [frame(0x33, 4, 136)]
    assert frames(bk, Brightness(50)) == [frame(0x33, 4, 50)]
    assert frames(current, MusicIntent("energetic", sensitivity=50, power_on=False)) == [frame(0x33, 5, 0x11, 16, 50)]
    assert frames(current, MusicIntent("rhythm", sensitivity=50, calm=True, power_on=False)) == [
        frame(0x33, 5, 0x11, 17, 50, 1, 0)
    ]
    assert frames(current, MusicIntent("spectrum", sensitivity=50, colour=(17, 34, 51), power_on=False)) == [
        frame(0x33, 5, 0x11, 18, 50, 1, 17, 34, 51)
    ]
    assert frames(bk, MusicIntent("energetic", sensitivity=50, power_on=False)) == [frame(0x33, 5, 0x13, 5, 50, 0, 0)]
    assert original.scenes is not None and not original.scenes.uploads
    assert early.scenes is not None and early.scenes.uploads
    assert current.scenes is not None and current.scenes.uploads and current.scenes.scene_formats == {0, 1}
    code_two = resolve(model, "1.03.99", "1.00.00", ProtocolId(1, 2))
    telink_music = resolve(model, "1.07.00", "1.00.00", ProtocolId(1, 1))
    bk_early = resolve(model, "1.03.99", "2.01.00", ProtocolId(2, 1))
    bk_no_firmware = resolve(model, None, "2.01.00", ProtocolId(2, 1))
    assert code_two.scenes is not None and code_two.scenes.uploads
    assert code_two.scenes.selector_codes == frozenset()
    assert code_two.layered_recipe is Recipe.NORMAL
    assert original.layered_recipe is None
    assert original.scenes is not None and original.scenes.selector_codes == RGBIC_LOCAL_SCENES
    assert bk_early.scenes is not None and not bk_early.scenes.uploads
    assert bk_early.scenes.selector_codes == RGBIC_LOCAL_SCENES
    assert bk_early.layered_recipe is Recipe.NORMAL
    assert bk_no_firmware.scenes is not None and not bk_no_firmware.scenes.uploads
    assert bk_no_firmware.scenes.selector_codes == RGBIC_LOCAL_SCENES
    assert bk_no_firmware.layered_recipe is None
    assert telink_music.music is not None and telink_music.music.recipe is Recipe.RGBIC
    assert current.music is not None and current.music.recipe is not None
    assert bk.music is not None and bk.music.recipe is not None


def test_discovery_matchers_name_exactly_the_registered_models() -> None:
    manifest = json.loads((Path(registry.__file__).parents[1] / "manifest.json").read_text(encoding="utf-8"))
    listed = [m["local_name"] for m in manifest["bluetooth"]]
    expected = [name for model in MODELS for name in _matchers(model.sku)]
    missing = "\n".join(
        f'        {{\n            "local_name": "{name}"\n        }},' for name in expected if name not in listed
    )
    assert not missing, f"add to manifest.json bluetooth:\n{missing}"
    assert sorted(listed) == sorted(expected), "manifest.json matches a model that is not registered"
    for model in MODELS:
        for matcher in _matchers(model.sku):
            name = matcher.replace("?", "1").replace("*", "")
            assert registry.discovery_model_from_ble_name(name) == model.sku, matcher


def test_ble_names_only_match_the_named_prefix_forms() -> None:
    for model in (*MODELS, HRGBIC):
        sku = model.sku
        assert registry.discovery_model_from_ble_name(f"Kitchen_{sku}_Lamp") is None
        assert registry.discovery_model_from_ble_name(f"ihoment_{sku}_1234") == sku


@pytest.mark.parametrize("name", ["H6102_EEFF", "GVH_H6102_EEFF", "GV6102"])
def test_legacy_names_still_identify_a_configured_model(name: str) -> None:
    assert registry.model_from_ble_name(name) == "H6102"
    assert registry.discovery_model_from_ble_name(name) is None


@pytest.mark.parametrize(
    ("name", "manufacturer_data", "model"),
    [
        ("", {}, None),
        ("H6102_EEFF", {}, None),
        ("GVH_H6102_EEFF", {}, None),
        ("GVH6102EEFF", {}, None),
        ("GVH60A1EEFF", {}, None),
        ("GVH60A1EEFF", {0x8800: b"\xec\x00\x00\x01"}, None),
        ("GVH60A1EEF", {0x8801: b"\xec\x00\x01\x01"}, None),
        ("GVH60A1_", {}, None),
        ("GVH60A1_EE_FF", {}, None),
        ("GVH60A1_EEFF", {}, None),
        ("GV6102", {}, None),
        ("GV6102_EE", {}, None),
        ("Govee_H6102", {}, None),
        ("Govee_H6102_EE_FF", {}, None),
        ("ihoment_H6102_EEFF", {}, "H6102"),
        ("Govee_H6102_EEFF", {}, "H6102"),
        ("Minger_H6102_EEFF", {}, "H6102"),
        ("GBK_H6102_EEFF", {0x8801: b"\xec\x00\x01\x01"}, "H6102"),
        ("GVH6102_EEFF", {}, "H6102"),
        ("GV6102_EEF", {}, "H6102"),
        ("GV6102EEFF", {}, "H6102"),
        ("GVH6102EEFF", {0x8801: b"\xec\x00\x01\x01"}, None),
        ("GVH6006_EEFF", {}, None),
        ("GVH6006_EEFF", {0x8801: b"\xec\x00\x01\x01"}, "H6006"),
        ("GVH60A1_EEFF", {0x8801: b"\xec\x00\x01\x01"}, "H60A1"),
        ("GVH60A1EEFF", {0x8801: b"\xec\x00\x01\x01"}, "H60A1"),
    ],
)
async def test_bluetooth_advertisement_admission(hass, enable_bluetooth, name, manufacturer_data, model) -> None:
    info = BluetoothServiceInfo(name, "AA:BB:CC:DD:EE:01", -60, manufacturer_data, {}, [], "local")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    if model is None:
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "not_supported"
    else:
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "bluetooth_confirm"
        assert result["description_placeholders"] == {"model": model}


@pytest.mark.parametrize("sku", ["H613B", "H613C", "H613D", "H613E"])
@pytest.mark.parametrize("name_format", ["GBK_{}_EEFF", "ihoment_{}_EEFF", "GV{}EEFF"])
async def test_whole_strip_discovery_requires_a_supported_controller(hass, enable_bluetooth, sku, name_format) -> None:
    address = "AA:BB:CC:DD:EE:01"
    name = name_format.format(sku)
    for manufacturer in ({}, {0x8801: b"\xec\x00\x02\x01"}, {0x8801: b"\xec\x00\x0a\x03"}):
        info = BluetoothServiceInfo(name, address, -60, manufacturer, {}, [], "local")
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "unsupported_protocol_id"
    for advertisement in (b"\xec\x00\x0a\x01", b"\xec\x00\x0a\x02", b"\xec\xff\xff\xff"):
        info = BluetoothServiceInfo(name, address, -60, {0x8801: advertisement}, {}, [], "local")
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
        assert result["type"] is FlowResultType.FORM
        assert result["description_placeholders"] == {"model": sku}
        hass.config_entries.flow.async_abort(result["flow_id"])


async def test_compact_discovery_waits_for_complete_advertisement(hass, enable_bluetooth) -> None:
    address = "AA:BB:CC:DD:EE:01"
    name = "GVH60A1EEFF"
    incomplete = BluetoothServiceInfo(name, address, -60, {0x004C: b"\x01"}, {}, [], "local")
    inject_bluetooth_service_info(hass, incomplete)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)

    complete = BluetoothServiceInfo(name, address, -60, {0x8801: b"\xec\x00\x01\x01"}, {}, [], "local")
    inject_bluetooth_service_info(hass, complete)
    await hass.async_block_till_done(wait_background_tasks=True)
    (flow,) = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert flow["step_id"] == "bluetooth_confirm"
    assert flow["context"]["title_placeholders"] == {"name": "H60A1"}


@pytest.mark.parametrize(
    "name",
    [
        "ihoment_H6008_EEFF",
        "Govee_H6008_EEFF",
        "Minger_H6008_EEFF",
        "GBK_H6008_EEFF",
        "GVH6008_EEFF",
        "GVH6008EEFF",
        "GV6008EEFF",
        "GVH6008EEF",
    ],
)
@pytest.mark.parametrize("pair", [(1, 1), (2, 1), (1, 2), (3, 1), (9, 9), None])
async def test_bulb_discovery_requires_a_registered_pair(hass, enable_bluetooth, name, pair) -> None:
    data = {} if pair is None else {0x8801: bytes((0xEC, 0, *pair))}
    info = BluetoothServiceInfo(name, "AA:BB:CC:DD:EE:01", -60, data, {}, [], "local")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    if name == "GVH6008EEF":
        assert result["type"] is FlowResultType.ABORT and result["reason"] == "not_supported"
    elif pair in {(1, 1), (2, 1)}:
        assert result["type"] is FlowResultType.FORM and result["step_id"] == "bluetooth_confirm"
    else:
        assert result["type"] is FlowResultType.ABORT and result["reason"] == "unsupported_protocol_id"


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_model_is_consistent(model: Model) -> None:
    assert check(model) == []
    for resolved in outcomes(model):
        if resolved.music:
            for mode in resolved.music.modes:
                assert isinstance(mode.code, IntEnum), f"{mode.slug}: select the schema's named music code"


@pytest.mark.parametrize("model", [m for m in MODELS if m.layered_recipe == Recipe.RGBIC], ids=lambda m: m.sku)
def test_ordinary_layered_menu_uses_installed_count_and_starts_each_preset(model: Model) -> None:
    current = resolve(model, None, None)
    lights = current.lights
    assert lights is not None
    assert [preset.preset_id for preset in current.layered_presets] == list(range(501, 508))
    wire = bytearray()
    for preset in current.layered_presets:
        content = layered_template(current, preset.preset_id)
        if preset.preset_id == 504:
            shower = effect_bodies.QuantitySelection(max(1, lights // 5), continuous=True)
            assert [layer.selection for layer in preset.layers] == [shower] * 3
        if preset.preset_id == 506:
            bloom = effect_bodies.QuantitySelection(max(1, lights // 2), continuous=True)
            assert [layer.selection for layer in preset.layers[-2:]] == [bloom] * 2
        packets = frames(current, compile_content(current, content).intent)
        wire.extend(b"".join(packets))
        assert packets[-1][:5] == b"\x33\x05\x04" + preset.preset_id.to_bytes(2, "little")
    # Ordered uploads and activation captured before extracting the other menus.
    assert (
        sha256(wire).hexdigest()
        == {
            15: "dec3413d1ffdceed7c3ce2472636fe89106d81d1c1745b0aba3940d13df7bec3",
            20: "a834532a34c33b46d703976f61ac72379eedb4ee45a249c84be4876c804ccd40",
            30: "ad9171117b6f982c7e9dfe7b19e63b4af335028b98e17372648fbe5600b476f9",
            36: "ad9171117b6f982c7e9dfe7b19e63b4af335028b98e17372648fbe5600b476f9",
            45: "238e253737dd7d9c91b3d4ec0f6e8e83acbb0c87c1bf1eddab350e9c36520534",
            200: "9529f8a2cccd916444d5e6cf07ccd53f749d48d25ef7f176daa152d43794af8b",
        }[lights]
    )


@pytest.mark.parametrize(
    ("lights", "depths"), [(None, None), (0, None), (-1, None), (1, (1, 1)), (9, (1, 4)), (10, (2, 5))]
)
def test_ordinary_recipe_handles_missing_and_boundary_counts(lights, depths) -> None:
    presets = build(replace(HRGBIC, geometry=replace(HRGBIC.geometry, lights=lights))).layered_presets
    if depths is None:
        assert not presets
    else:
        shower, bloom = presets[3], presets[5]
        assert (shower.layers[0].selection, bloom.layers[-1].selection) == tuple(
            effect_bodies.QuantitySelection(depth, continuous=True) for depth in depths
        )


@pytest.mark.parametrize("sku", ["H6102", "H6125", "H6127"])
@pytest.mark.parametrize(
    ("firmware", "hardware", "format_one"),
    [
        ("1.04.00", "1.00.02", False),
        ("1.05.99", "1.00.03", False),
        ("1.06.00", "1.00.01", False),
        ("1.06.00", "1.00.02", False),
        ("1.06.00", "1.00.03", True),
    ],
)
def test_original_strip_catalogue_format(sku: str, firmware: str, hardware: str, format_one: bool) -> None:
    model = resolve(registry.MODELS[sku], firmware, hardware, ProtocolId(1, 1))
    assert frames(model, Scene("universe-a"))[-1].startswith(bytes.fromhex("330504c800"))
    if format_one:
        assert frames(model, Scene("universe-b"))[-1].startswith(bytes.fromhex("330504c309"))
    else:
        with pytest.raises(ValueError, match="needs a scene format"):
            frames(model, Scene("universe-b"))


@pytest.mark.parametrize("sku", ["H6102", "H6127"])
def test_other_strip_protocols_keep_format_one_on_board_two(sku: str) -> None:
    base = registry.MODELS[sku]
    for protocol in base.identity.protocol_ids - {ProtocolId(1, 1)}:
        model = resolve(base, "1.06.00", "1.00.02", protocol)
        assert frames(model, Scene("universe-b"))[-1].startswith(bytes.fromhex("330504c309"))
        if sku == "H6127":
            assert layered_template(model, 501)["preset_id"] == 501


def test_h6127_studio_offers_normal_variants_from_editor_gate() -> None:
    base = registry.MODELS["H6127"]
    assert projection.catalogue(resolve(base, "1.03.99", "1.00.02", (1, 1)))["layered"] is None
    current = resolve(base, "1.04.00", "1.00.02", (1, 1))
    templates = projection.catalogue(current)["layered"]["templates"]
    assert [item["id"] for item in templates] == [f"template:native-diy:{i}" for i in range(20, 33)]
    assert layered_template(current, 20)["layers"] != layered_template(current, 21)["layers"]


@pytest.mark.parametrize("firmware", ["1.04.00", "1.05.99", "1.06.00"])
def test_h6117_layered_format_one_requires_more_than_upload_support(firmware: str) -> None:
    model = resolve(registry.MODELS["H6117"], firmware, "1.00.02", ProtocolId(1, 1))
    assert model.scenes is not None and model.scenes.uploads
    if firmware == "1.06.00":
        assert frames(model, Scene("green reign"))[-1].startswith(bytes.fromhex("330504"))
    else:
        with pytest.raises(ValueError, match="needs a scene format"):
            frames(model, Scene("green reign"))


@pytest.mark.parametrize("firmware", ["1.03.17", "1.03.18"])
@pytest.mark.parametrize("hardware", ["1.00.01", "1.00.02"])
def test_h6117_gradual_follows_colour_screen(firmware: str, hardware: str) -> None:
    strip = registry.MODELS["H6117"]
    for protocol in strip.identity.protocol_ids:
        model = resolve(strip, firmware, hardware, protocol)
        enabled = firmware == "1.03.18" or hardware == "1.00.02"
        assert (Control.GRADUAL in model.controls) is enabled
        assert (Read.GRADUAL in model.setting_reads) is enabled
        if enabled:
            assert frames(model, Query(Read.GRADUAL))[0][:2] == bytes.fromhex("aa a3")
            assert frames(model, SetRegister(Register.GRADUAL, 1))[0][:3] == bytes.fromhex("33 a3 01")


@pytest.mark.parametrize("firmware", ["1.02.03", "1.10.00"])
@pytest.mark.parametrize("hardware", ["1.00.01", "1.00.02"])
def test_local_scene_roster_follows_hardware_screen_not_firmware(firmware: str, hardware: str) -> None:
    model = resolve(registry.MODELS["H6117"], firmware, hardware, ProtocolId(1, 1))
    assert model.scenes is not None
    old_codes = {0, 1, 4, 5, 7, 8, 9, 15}
    new_codes = {10, 16, 21, 22}
    modern = hardware == "1.00.02"
    assert model.scenes.selector_codes == (old_codes | new_codes if modern else old_codes)
    for key, scene in model.scenes.by_name.items():
        if scene.code not in old_codes | new_codes:
            continue
        if scene.code in new_codes and not modern:
            with pytest.raises(ValueError, match="needs a scene format"):
                frames(model, Scene(key))
        else:
            written = frames(model, Scene(key))
            assert len(written) == 1
            assert written[0][:5] == bytes((0x33, 0x05, 0x04, scene.code, 0))


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_setup_options_cover_each_identity_but_studio_offers_only_resolved_modes(model: Model) -> None:
    available = any_identity(model)
    categories: set[str] = set()
    for resolved in outcomes(model):
        categories.update(supported_categories(resolved))
        assert resolved.capabilities <= available.capabilities
        assert resolved.effects.keys() <= available.effects
        catalogue = projection.catalogue(resolved)
        for key, capability in (("music", Capability.MUSIC), ("video", Capability.VIDEO)):
            assert (catalogue[key] is not None) == (capability in resolved.capabilities)
    assert set(every_category(model)) == categories


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_every_declared_scene_mode_and_read_builds(model: Model) -> None:
    identity = [step.read for step in model.identity.reads]
    if model.status.bulk_connect:
        identity.append(Read.BULK_STATUS)
    initial = [frames(model, Query(read)) for read in identity]
    for resolved in outcomes(model):
        assert [frames(resolved, Query(read)) for read in identity] == initial
        if (axis := resolved.scenes) is not None and Capability.SCENE in resolved.capabilities:
            for key, scene in scenes(axis.catalogue).items():
                if axis.accepts(scene):
                    direct = frames(resolved, Scene(key))
                    assert axis.by_selector(scene) == (len(direct) == 1)
                    compiled = compile_content(resolved, catalogue_content(resolved, scene))
                    assert frames(resolved, compiled.intent) == direct
        for mode in resolved.music.modes if resolved.music and Capability.MUSIC in resolved.capabilities else ():
            assert frames(resolved, MusicIntent(mode.slug))
        for video in resolved.video.modes if resolved.video and Capability.VIDEO in resolved.capabilities else ():
            if resolved.video is not None and resolved.video.inline_zones:
                observed = InlineVideoState(VideoSubmode.ONE, 0, 50, False, 50, (100, 100, 100, 100))
                assert inline_video(resolved, VideoIntent(video.slug), observed)[1]
            elif resolved.video is not None and resolved.video.layout is not VideoLayout.STANDARD:
                intent = VideoIntent(video.slug, saturation=50, sound_effects=False, softness=50)
                _, encoded, _ = picture_capture_video(
                    resolved,
                    replace(intent, picture_style=PictureStyle.SOLID)
                    if resolved.video.layout is VideoLayout.FOUR_STYLE
                    else replace(intent, whole_screen=False),
                    None,
                )
                assert encoded
            else:
                assert frames(resolved, VideoIntent(video.slug))
        for read in resolved.reads - {Read.SEGMENTS}:
            assert frames(resolved, Query(read))
        if Read.SEGMENTS in resolved.reads and (size := resolved.status.segment_group_size):
            sections = resolved.geometry.sections
            segments = sections.max_sections if isinstance(sections, SectionLayout) else resolved.segments
            for group in range(1, (segments + size - 1) // size + 1):
                assert frames(resolved, Query(Read.SEGMENTS, group=group))
        for register in resolved.registers:
            for value in sorted(resolved.register_values(register)):
                track = 1 if register is Register.LOCAL_SOUND_PLAYBACK else None
                assert frames(resolved, SetRegister(register, value, track))
        for part in resolved.parts:
            for on in (False, True):
                mask = (
                    part_mask_bits(resolved.parts) & ~(int(not on) << part.enable)
                    if resolved.commands.writers.part_mask
                    else None
                )
                assert frames(resolved, PartPower(part.key, on, mask))
        if Control.LIGHT_COUNT in resolved.controls:
            capacity = resolved.light_capacity
            assert capacity is not None
            for count in (1, capacity):
                assert frames(resolved, SetLightCount(count))
            assert cancel_light_count(resolved)


def test_counted_layer_upload_starts_with_its_format_scene_code() -> None:
    model = resolve(registry.MODELS["H70C2"], "1.00.14", "1.00.00", ProtocolId(1, 1))
    content = {"kind": "layered", "layers": [preset_layer_content(DEFAULT_BLANK_LAYER)]}
    compiled = compile_content(model, content)

    assert [frame.hex() for frame in frames(model, compiled.intent)] == [
        "a300010202011da00000010001ff000080141461",
        "a3ff01801402ff00000000ff00018000018000cb",
        "33050492010000000000000000000000000000a1",
    ]


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_whole_colour_mode_replies_are_readable(model: Model) -> None:
    for resolved in outcomes(model):
        if not resolved.status.mode_colour or Read.BULK_STATUS in resolved.reads:
            continue
        if resolved.status.remapped_mode:
            for raw, kelvin in (("01 0f a0", 4000), ("01 ff ff", None), ("01 00 00", None)):
                data = bytes.fromhex(f"aa 05 0d {raw}").ljust(19, b"\0")
                reply = status.decode(resolved, data + bytes((xor_checksum(data),)))
                assert isinstance(reply, status.Reply) and reply.fields.get(("colour", 1)) == kelvin
            continue
        kelvin_body = (
            "ffffff01ffd5a1000000000000000000"
            if resolved.status.mode_colour_layout is WholeColourLayout.FLAGGED
            else "ffffff0fa0ffd5a10000000000000000"
        )
        for body, expected in (
            ("11223300000000000000000000000000", (17, 34, 51)),
            (kelvin_body, 4000),
        ):
            data = bytes.fromhex(f"aa050d{body}")
            reply = status.decode(resolved, data + bytes((xor_checksum(data),)))
            assert isinstance(reply, status.Reply) and reply.fields[("colour", 1)] == expected


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_schema_refuses_unlisted_queries_commands_uploads_and_replies(model: Model) -> None:
    resolved_all = outcomes(model)
    readable = frozenset().union(*(resolved.reads for resolved in resolved_all))
    for read in set(Read) - readable:
        if read is Read.HDMI_BOX_LIGHT and any(
            Read.PARTS in m.reads and frames(m, Query(Read.PARTS)) == [parts.device_info()] for m in resolved_all
        ):
            continue  # AA 07 08 also supplies packed part switches
        with pytest.raises(RefusedFrameError):
            guard(model.schema, [_query(read)])

    if not any(VideoSetting.HDR_CONTRAST in resolved.video_settings for resolved in resolved_all):
        with pytest.raises(RefusedFrameError):
            guard(model.schema, [video_settings.hdr_contrast(1)])

    if not any(VideoSetting.BLACK_BORDER in resolved.video_settings for resolved in resolved_all):
        for enabled in (False, True):
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [video_settings.black_border(enabled)])

    if not any(
        resolved.video is not None and resolved.video.white_balance is WhiteBalanceScale.DIRECT_POSITION
        for resolved in resolved_all
    ):
        with pytest.raises(RefusedFrameError):
            guard(model.schema, [standard_queries.query(DISPLAY_SETTING, setting="white_balance_position")])
        for position in (1, 50, 100):
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [video_settings.white_balance_position(position)])

    # Segment queries past the model's page count must be refused.
    for query_fn in {m.status.queries.segments for m in resolved_all if Read.SEGMENTS in m.reads}:
        matching = [m for m in resolved_all if Read.SEGMENTS in m.reads and m.status.queries.segments is query_fn]
        max_pages = max(
            (
                (m.geometry.sections.max_sections if isinstance(m.geometry.sections, SectionLayout) else m.segments)
                + m.status.page_size
                - 1
            )
            // m.status.page_size
            for m in matching
        )
        with pytest.raises(RefusedFrameError):
            guard(model.schema, [query_fn(max_pages + 1)])

    # Alternate query domains (`gradual_early`, `colour_segments`) must also be refused when unused.
    used_query_domains = set(_used_query_domains(resolved_all))
    for domain in standard_queries.Query.Domain:
        if domain.name not in used_query_domains:
            raw = bytes([0xAA, int(domain), 1 if "segments" in domain.name else 0]) + bytes(16)
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [raw + bytes((xor_checksum(raw),))])

    # Unlisted 0x33 command opcodes must be refused.
    used_ops = _used_command_ops(resolved_all)
    for opcode in (*(int(op) for op in standard_commands.Cmd.CommandOp), 0x41, 0x46):
        if opcode not in used_ops:
            raw = bytes([0x33, opcode]) + bytes(17)
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [raw + bytes((xor_checksum(raw),))])

    # Unlisted A3 upload subtypes must be refused by UploadBody.
    used_subtypes = _used_upload_subtypes(resolved_all)
    root = schema_root(model.schema)
    for subtype in effect_bodies.EffectBodies.UploadSubtype:
        if int(subtype) not in used_subtypes:
            with pytest.raises((KaitaiStructError, EOFError, ValueError)):
                parse(root.UploadBody, bytes([0x01, 0x01, int(subtype)]) + bytes(15))

    # Non-DreamView models may accept an opaque diagnostic, never DreamView fields.
    if not any(m.dreamview is not None and m.dreamview.enabled for m in resolved_all):
        for report in (0x40, 0x60):
            raw = bytes([0xEE, report, 1, 1]) + bytes(15)
            packet = raw + bytes((xor_checksum(raw),))
            if (reply := status.decode(model, packet)) is not None:
                notify = parse(root.Notify, packet, model.segments, model.status.segment_group_size)
                assert getattr(notify.body.report, "name", None) == "diagnostic"
                assert reply == status.Reply((status.REPORT, report))
    used_reply_domains = _used_reply_domains(resolved_all)
    for code in (0x01, 0x04, 0x05, 0x06, 0x07, 0x14, 0x20, 0x21, 0x30, 0x31, 0x32, 0x40, 0x41, 0xA2, 0xA3, 0xA5):
        if code not in used_reply_domains:
            payload = bytes([0x03, 0x31, 0x00]) + bytes(14) if code == 0x07 else bytes([1]) + bytes(16)
            raw = bytes([0xAA, code]) + payload
            assert status.decode(model, raw + bytes((xor_checksum(raw),))) is None


def test_only_hdmi_box_models_take_enclosure_writes() -> None:
    for model in MODELS:
        if not any(Read.HDMI_BOX_LIGHT in resolved.reads for resolved in outcomes(model)):
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [video_settings.hdmi_box_light(True, 50, False, 1)])


def _used_query_domains(resolved_all: tuple[Model, ...]) -> set[str]:
    by_code = {int(d): d.name for d in standard_queries.Query.Domain}
    domains: set[str] = set()
    for m in resolved_all:
        for read in m.reads:
            frame = frames(m, Query(read, group=1 if read is Read.SEGMENTS else 0))[0]
            if frame[0] == QUERY_PREFIX:
                domains.add(by_code[frame[1]])
    return domains


def _used_reply_domains(resolved_all: tuple[Model, ...]) -> set[int]:
    codes = {int(d): d.name for d in standard_queries.Query.Domain}
    names = _used_query_domains(resolved_all)
    return {code for code, name in codes.items() if name in names}


def _used_command_ops(resolved_all: tuple[Model, ...]) -> set[int]:
    ops: set[int] = set()
    for m in resolved_all:
        if Capability.POWER in m.capabilities:
            ops.add(frames(m, Power(True))[0][1])
        if Capability.BRIGHTNESS in m.capabilities:
            ops.add(0x04)
        if (
            m.capabilities
            & {
                Capability.RGB,
                Capability.COLOUR_TEMP,
                Capability.SEGMENT_RGB,
                Capability.SEGMENT_BRIGHTNESS,
                Capability.SEGMENT_COLOUR_TEMP,
                Capability.SCENE,
                Capability.MUSIC,
                Capability.VIDEO,
            }
            or m.effects
        ):
            ops.add(0x05)
        for part in m.parts:
            mask = part_mask_bits(m.parts) if m.commands.writers.part_mask else None
            ops.add(frames(m, PartPower(part.key, True, mask))[0][1])
        if m.commands.writers.swap_parts:
            ops.add(frames(m, SwapParts())[0][1])
        for register in m.registers:
            track = 1 if register is Register.LOCAL_SOUND_PLAYBACK else None
            ops.add(frames(m, SetRegister(register, min(m.register_values(register)), track))[0][1])
        if Control.LIGHT_COUNT in m.controls:
            ops.add(frames(m, SetLightCount(1))[0][1])
        if Control.LOGO in m.controls:
            ops.add(frames(m, SetLogo())[0][1])
        if m.refresh_installation:
            ops.add(frames(m, RefreshInstallation())[0][1])
        if m.scene_groups_enabled:
            layout = ((10, False), (10, True))
            grouped = replace(m, scene_groups=layout)
            ops.update(frame[1] for frame in frames(grouped, SetSceneGroupLayout(layout, layout)))
        if VideoSetting.WHITE_BALANCE in m.video_settings or VideoSetting.BLANK_SCREEN in m.video_settings:
            ops.add(0xA9)
        if VideoSetting.RELATIVE_BRIGHTNESS in m.video_settings:
            ops.add(0xAE)
        if m.dreamview is not None and m.dreamview.enabled:
            ops.update({0x60} if m.dreamview.module_addressed else {0x43, 0x50, 0x51, 0x52, 0x53, 0x54})
        if m.dreamview is not None and m.dreamview.same_brightness:
            ops.add(0x60)
    return ops


def _used_upload_subtypes(resolved_all: tuple[Model, ...]) -> set[int]:
    subtypes: set[int] = set()
    for m in resolved_all:
        if m.projector_split is not None:
            subtypes.update({0x0C, 0x58})
        if m.scenes is not None and Capability.SCENE in m.capabilities and m.scenes.uploads:
            # A catalogue need not contain every scene type the model can upload.
            subtypes.update({0x01, 0x07})
            for scene in scenes(m.scenes.catalogue).values():
                if m.scenes.accepts(scene) and scene.scene_type is SceneType.LAYERED:
                    subtypes.add(0x02)
        if EffectKind.LAYERED in m.effects:
            subtypes.add(0x02)
        if EffectKind.PAINTED in m.effects and m.effects[EffectKind.PAINTED].transfer is Transfer.BYTE_INDEX:
            subtypes.add(0x03)
        if any(
            kind in m.effects and m.effects[kind].transfer is Transfer.BYTE_INDEX
            for kind in (EffectKind.PALETTE, EffectKind.PALETTE_COMBINED)
        ):
            subtypes.add(0x04)
        if m.music is not None and Capability.MUSIC in m.capabilities and any(mode.preset for mode in m.music.modes):
            subtypes.add(0x41)
        for family in m.native_families.values():
            if family.transfer is Transfer.BYTE_INDEX:
                subtypes.add(family.subtype)
    return subtypes


def _query(read: Read) -> bytes:
    if read is Read.PROJECTOR_APPEARANCE:
        return projector.appearance_query()
    if read is Read.HDMI_BOX_LIGHT:
        return parts.device_info()
    if read is Read.TOUCH_KEY:
        return bulk_status.touch_key_query()
    if read in {Read.BULK_STATUS, Read.PARTS}:
        return bulk_status.query(() if read is Read.BULK_STATUS else (read.value,))
    if read in DISPLAY_SETTING_READS:
        return standard_queries.query(DISPLAY_SETTING, setting=read.value)
    if read is Read.DREAMVIEW_SAME_BRIGHTNESS:
        return standard_queries.query(DREAMVIEW_MODULE, setting=DREAMVIEW_SAME_BRIGHTNESS)
    if read is Read.SEGMENTS:
        return standard_queries.query(read.value, group=1)
    return standard_queries.query(read.value)


@pytest.mark.parametrize(
    ("mode", "parameters", "settings"),
    [
        ("hopping", (("background", (3, 4, 5)),), "03040519"),
        ("bloom", (), "0a50"),
        ("shiny", (), "05640a"),
    ],
)
def test_music_palette_preserves_style_and_background(mode, parameters, settings) -> None:
    model = resolve(HRGBIC, "1.03.01", "1.00.03", ProtocolId(10, 1))
    intent = MusicIntent(mode, parameters=parameters, palette=((1, 2, 3), (4, 5, 6)))
    assert bytes.fromhex("010203040506" + settings) in b"".join(frames(model, intent))


def test_saved_diy_requires_a_matching_editor_and_writer() -> None:
    palette = PaletteDiy(((1, 0),), 50, MUSIC_PALETTE, False, 24)
    with pytest.raises(ValueError, match="palette authoring"):
        frames(replace(HRGBIC, palette=None), palette)
    route = replace(HRGBIC.effects[EffectKind.PAINTED], transfer=Transfer.EARLY)
    with pytest.raises(ValueError, match=r"no .* writer"):
        frames(replace(HRGBIC, effects={EffectKind.PAINTED: route}), PaintDiy(1, 50, 100, (0, 0, 0), (), 800))


def test_music_palette_edit_keeps_unedited_companion_settings() -> None:
    custom = MusicMode(
        "piano_keys",
        0x34,
        MusicPreset(MUSIC_PALETTE, {"gradient": 0, "key_count": 9, "speed": 35, "off_minimum": 1, "off_maximum": 10}),
    )
    model = replace(HRGBIC, geometry=replace(HRGBIC.geometry, lights=30), music=Music(modes=(custom,)))

    sent = frames(model, MusicIntent(custom.slug, palette=tuple(reversed(MUSIC_PALETTE))))

    assert b"\x00\x09\x23\x01\x0a" in b"".join(sent)


def test_a_read_needed_only_where_its_capability_is_given_is_checked_per_identity() -> None:
    status = HRGBIC.status
    unread = replace(
        status,
        connect=tuple(step for step in status.connect if step.read is not Read.BRIGHTNESS),
        polled=tuple(step for step in status.polled if step.read is not Read.BRIGHTNESS),
    )
    on_1_3 = (When(protocol_ids=frozenset({ProtocolId(1, 3)})),)
    model = replace(
        HRGBIC,
        capabilities=HRGBIC.capabilities - {Capability.BRIGHTNESS},
        identity=replace(HRGBIC.identity, protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 3)})),
        rules=(
            Rule(
                "test: brightness and its read from protocol 1/3",
                cases=(Case(on_1_3, Outcome(capabilities_brightness=True, status=status)),),
                otherwise=Outcome(capabilities_brightness=False, status=unread),
            ),
        ),
    )

    assert not [error for error in check(model) if "does not read" in error]

    # A capability given without the read that confirms it is still caught.
    broken = Case(on_1_3, Outcome(capabilities_brightness=True, status=unread))
    rule = replace(model.rules[0], cases=(broken,), otherwise=Outcome(capabilities_brightness=False, status=status))
    assert any("does not read" in error for error in check(replace(model, rules=(rule,))))


def test_a_segment_level_written_but_never_read_is_flagged() -> None:
    colour_only = replace(
        HRGBIC,
        status=replace(HRGBIC.status, queries=replace(HRGBIC.status.queries, segments=COLOUR_SEGMENTS)),
    )
    assert any("carry colour only" in error for error in check(colour_only))


def test_a_rule_copying_two_checks_is_flagged() -> None:
    formats = Outcome(scenes_scene_formats=frozenset({0, 1}))
    welded = Rule(
        "test: scene format 1 and the installed light count in one rule",
        cases=(
            Case((When("1.06.00", "1.00.03"),), replace(formats, geometry_lights=15)),
            Case((When("1.06.00", "1.00.02"),), replace(formats, geometry_lights=30)),
        ),
        otherwise=Outcome(scenes_scene_formats=frozenset({0}), geometry_lights=30),
    )

    assert any("copies two checks" in error for error in check(replace(HRGBIC, rules=(welded,))))


@pytest.mark.parametrize(
    ("change", "error"),
    [
        pytest.param(
            lambda connect, polled: ((connect[1], connect[0], *connect[2:]), polled),
            "firmware, then hardware",
            id="swapped-versions",
        ),
        pytest.param(
            lambda connect, polled: ((ConnectRead(Read.FIRMWARE, optional=True), *connect[1:]), polled),
            "firmware, then hardware",
            id="optional-firmware",
        ),
        pytest.param(
            lambda connect, polled: (connect, (*polled, PolledRead(Read.FIRMWARE, Clock.EVERY_POLL))),
            "only when a connection opens",
            id="polled-firmware",
        ),
        pytest.param(
            lambda connect, polled: ((*connect[:2], *WIFI_VERSION_READS, *connect[2:]), polled),
            "no rule or setup uses",
            id="unused-wifi-version",
        ),
    ],
)
def test_identity_is_read_required_and_first_on_every_connection(change, error: str) -> None:
    connect, polled = change(HRGBIC.identity.reads, HRGBIC.status.polled)
    model = replace(
        HRGBIC, identity=replace(HRGBIC.identity, reads=connect), status=replace(HRGBIC.status, polled=polled)
    )
    assert any(error in found for found in check(model))


def test_hardware_read_is_optional_only_when_no_rule_uses_it() -> None:
    connect = (HRGBIC.identity.reads[0], ConnectRead(Read.HARDWARE, optional=True), *HRGBIC.identity.reads[2:])
    model = replace(HRGBIC, identity=replace(HRGBIC.identity, reads=connect))
    assert any("only unused hardware is optional" in error for error in check(model))
    assert not check(replace(model, rules=()))


def test_identity_and_state_cannot_request_each_others_reads() -> None:
    misplaced = replace(HRGBIC.identity, reads=(*HRGBIC.identity.reads, ConnectRead(Read.POWER)))
    assert any("must not request state" in error for error in check(replace(HRGBIC, identity=misplaced)))
    rule = Rule(
        "test: firmware-dependent query",
        cases=(Case((When("1.06.00"),), Outcome(status_connect=HRGBIC.connect_reads)),),
        otherwise=Outcome(status_connect=HRGBIC.status.connect),
    )
    assert any("not status.connect" in error for error in check(replace(HRGBIC, rules=(rule,))))


@pytest.mark.parametrize(
    ("step", "error"),
    [
        (ConnectRead(Read.HARDWARE, reply_interval=6), None),
        (ConnectRead(Read.HARDWARE, reply_interval=0), "finite and positive"),
        (ConnectRead(Read.HARDWARE, reply_interval=-1), "finite and positive"),
        (ConnectRead(Read.HARDWARE, reply_interval=float("inf")), "finite and positive"),
        (ConnectRead(Read.HARDWARE, reply_interval=float("nan")), "finite and positive"),
        (ConnectRead(Read.HARDWARE, optional=True, reply_interval=6), "only on required identity"),
        (ConnectRead(Read.POWER, reply_interval=6), "only on required identity"),
    ],
)
def test_connection_reply_interval(step: ConnectRead, error: str | None) -> None:
    if step.read is Read.HARDWARE:
        model = replace(HRGBIC, identity=replace(HRGBIC.identity, reads=(HRGBIC.identity.reads[0], step)))
    else:
        model = replace(HRGBIC, status=replace(HRGBIC.status, connect=(step, *HRGBIC.status.connect[1:])))
    errors = check(model)
    if error is None:
        assert not errors
    else:
        assert any(error in found for found in errors)


def test_exposed_registers_do_not_belong_in_connect_reads() -> None:
    model = replace(
        HRGBIC,
        controls=frozenset({Control.GRADUAL}),
        status=replace(HRGBIC.status, connect=(*HRGBIC.status.connect, ConnectRead(Read.GRADUAL))),
    )
    assert any("setting_reads" in found for found in check(model))


def test_duplicate_register_binding_and_mismatched_gradual_opcodes_are_flagged() -> None:
    duplicate = replace(HRGBIC, controls=frozenset({Control.GRADUAL, Control.GRADIENT}))
    assert any("both bind register gradual" in found for found in check(duplicate))
    mismatched = replace(
        HRGBIC,
        controls=frozenset({Control.GRADUAL}),
        status=replace(HRGBIC.status, queries=replace(HRGBIC.status.queries, gradual=EARLY_GRADUAL_QUERY)),
    )
    assert any(
        "gradual write opcode 0xa3 does not match gradual query opcode 0x14" in found for found in check(mismatched)
    )
    missing_layout = replace(HRGBIC, controls=frozenset({Control.LIGHT_COUNT}))
    assert any("light count control needs a section layout" in found for found in check(missing_layout))


def test_standalone_power_on_queries_and_replies_decode_valid_and_unknown_values() -> None:
    standalone_0 = replace(PARTS, controls=PARTS.controls | {Control.POWER_ON_BEHAVIOUR})
    standalone_2 = replace(
        standalone_0,
        status=replace(standalone_0.status, queries=Queries(power_on_behaviour=POWER_ON_STATE_QUERY)),
    )
    assert frames(standalone_0, Query(Read.POWER_ON_BEHAVIOUR))[0].hex() == "aa410000000000000000000000000000000000eb"
    assert frames(standalone_2, Query(Read.POWER_ON_BEHAVIOUR))[0].hex() == "aa410200000000000000000000000000000000e9"
    assert status.reply_keys(standalone_2, frames(standalone_2, Query(Read.POWER_ON_BEHAVIOUR))) == [
        ("power_on_behaviour", 0)
    ]
    for state_byte in (0, 1, 2, 0xFF):
        body = bytes([0xAA, 0x41, 0x02, state_byte]) + bytes(15)
        reply = status.decode(standalone_0, body + bytes((xor_checksum(body),)))
        assert reply == status.Reply(("power_on_behaviour", 0), {"power_on_behaviour": state_byte})


def test_brightness_mode_round_trips_as_its_own_register() -> None:
    model = replace(PARTS, controls=PARTS.controls | {Control.BRIGHTNESS_MODE})
    assert Read.BRIGHTNESS_MODE in model.setting_reads
    query = frames(model, Query(Read.BRIGHTNESS_MODE))
    assert query == [frame(0xAA, 0x45)]
    assert status.reply_keys(model, query) == [("brightness_mode", 0)]

    for value in (1, 2):
        select = SetRegister(Register.BRIGHTNESS_MODE, value)
        assert frames(model, select) == [frame(0x33, 0x45, value)]
        assert evidence(model, select) == ACK
        assert status.decode(model, frame(0xAA, 0x45, value)) == status.Reply(
            ("brightness_mode", 0), {"brightness_mode": value}
        )

    assert status.decode(model, frame(0x33, 0x45, 0)) == status.Ack((ACK, 0x33, 0x45), True)
    assert status.decode(model, frame(0x33, 0x45, 1)) == status.Ack((ACK, 0x33, 0x45), False)
    assert status.decode(PARTS, frame(0xAA, 0x45, 1)) == status.Reply(("brightness_mode", 0))
    with pytest.raises(ValueError, match="has no brightness mode"):
        frames(PARTS, SetRegister(Register.BRIGHTNESS_MODE, 1))
    with pytest.raises(ValueError, match="does not accept 0"):
        frames(model, SetRegister(Register.BRIGHTNESS_MODE, 0))

    unknown = status.decode(model, frame(0xAA, 0x45, 0xFF))
    assert unknown == status.Reply(("brightness_mode", 0), {"brightness_mode": 0xFF})


def test_memory_dialect_writes_the_flag_directly_and_cannot_replay_three_state_off() -> None:
    memory = replace(
        PARTS,
        commands=replace(PARTS.commands, boolean_power_on=True),
        controls=PARTS.controls | {Control.POWER_ON_BEHAVIOUR},
    )
    register = Register.POWER_ON_BEHAVIOUR
    assert power_on.boolean_setting(1).hex() == "3341010000000000000000000000000000000073"
    assert power_on.boolean_setting(0).hex() == "3341000000000000000000000000000000000072"
    with pytest.raises(ValueError, match="does not accept 2"):
        frames(memory, SetRegister(register, 2))


@pytest.mark.parametrize("sections", [SectionLayout(1, 30), 14])
def test_configured_strings_resolves_the_layout_without_a_physical_count(sections) -> None:
    model = replace(
        PARTS,
        geometry=Geometry(sections, lights=30, configured_strings=ConfiguredStrings(15, 2)),
    )
    one = resolve(model, None, None, lights=7, configured_strings=1)
    two = resolve(model, None, None, lights=7, configured_strings=2)
    assert one.lights == 15 and two.lights == 30
    assert (one.segments, two.segments) == ((15, 30) if isinstance(sections, SectionLayout) else (14, 14))
    with pytest.raises(ValueError, match="cannot configure 3 strings"):
        resolve(model, None, None, configured_strings=3)
    assert standard_commands.configured_strings(2) == bytes.fromhex("330f02") + bytes(16) + b"\x3e"


@pytest.mark.parametrize(
    "consumer",
    [
        {},
        {"geometry": Geometry(14, lights=50, fit_layered=True)},
        {"music": Music(recipe=Recipe.RGBIC)},
        {"layered_recipe": Recipe.RGBIC},
        {"paint": PaintSpec(addressing="lights")},
    ],
)
def test_fixed_sections_read_installed_count_only_for_physical_consumers(consumer) -> None:
    model = replace(
        HRGBIC,
        layered_presets=(),
        identity=replace(HRGBIC.identity, reads=(*HRGBIC.identity.reads, ConnectRead(Read.PHYSICAL_IC_COUNT))),
        **({"geometry": Geometry(14, lights=50), "paint": None, "music": None, "layered_recipe": None} | consumer),
    )
    unused = "identity requests the installed light count, which no rule or setup uses"
    assert (unused in check(model)) == (not consumer)
    calibrated = replace(model, controls=frozenset({Control.LIGHT_COUNT}))
    assert any("light count control needs a section layout" in error for error in check(calibrated))


def test_dead_scene_formats_authoring_and_multi_segment_mode_colour_are_flagged() -> None:
    bulb = registry.MODELS["H600A"]
    assert bulb.scenes is not None
    bad_formats = replace(bulb, scenes=replace(bulb.scenes, scene_formats=frozenset({0, 1})))
    assert any("scene_formats" in found for found in check(bad_formats))
    unused_paint = replace(bulb, paint=HRGBIC.paint)
    assert any("paint specification has no painted effect route" in found for found in check(unused_paint))
    bad_mode_colour = replace(HRGBIC, status=replace(HRGBIC.status, mode_colour=True))
    assert any("one-segment lamp" in found for found in check(bad_mode_colour))
    unread_mode_colour = replace(
        bulb,
        confirm=dict.fromkeys(bulb.confirm, ACK),
        status=replace(bulb.status, connect=(), polled=()),
    )
    assert any("reads its mode" in found for found in check(unread_mode_colour))
    missing_table = replace(bulb, status=replace(bulb.status, mode_colour_layout=WholeColourLayout.FLAGGED))
    assert any("companion Kelvin table" in found for found in check(missing_table))


def test_paired_colour_rejects_bulk_mode_layout() -> None:
    legacy = replace(
        HRGBIC,
        geometry=replace(HRGBIC.geometry, sections=2),
        status=replace(HRGBIC.status, mode_pair_colour=True, bulk=frozenset({Read.SEGMENTS})),
    )
    modern = replace(
        HRGBIC,
        status=replace(
            HRGBIC.status,
            kelvin_bars=(tuple(range(1, 8)), tuple(range(8, 16))),
            bulk=frozenset({Read.SEGMENTS}),
        ),
    )
    assert any("paired colour" in error for error in _bar_colour_settings(legacy))
    assert any("bar Kelvin" in error for error in _bar_colour_settings(modern))


def test_paired_colour_requires_matching_writer_and_mask_for_mode_confirmation() -> None:
    paired = replace(
        HRGBIC,
        sku="HPAIR",
        geometry=replace(HRGBIC.geometry, sections=2),
        commands=replace(
            HRGBIC.commands,
            mask=segment_mask_pair,
            writers=replace(HRGBIC.commands.writers, static_colour=paired_colour.static_colour),
        ),
        status=replace(HRGBIC.status, mode_pair_colour=True),
        confirm={
            **HRGBIC.confirm,
            Capability.SEGMENT_RGB: Read.COLOUR_MODE,
            Capability.SEGMENT_COLOUR_TEMP: Read.COLOUR_MODE,
        },
    )
    confirmation_error = "segment colour temperature must be confirmed by segment pages"
    assert Read.SEGMENTS in paired.reads
    assert _bar_colour_settings(paired) == []
    assert confirmation_error not in _settings(paired)

    wrong_mask = replace(paired, commands=replace(paired.commands, mask=HRGBIC.commands.mask))
    wrong_writer = replace(
        paired,
        commands=replace(
            paired.commands,
            writers=replace(paired.commands.writers, static_colour=HRGBIC.commands.writers.static_colour),
        ),
    )
    for model, error in (
        (wrong_mask, "paired colour needs the paired segment mask"),
        (wrong_writer, "paired colour needs the paired static colour writer"),
    ):
        errors = _settings(model)
        assert error in errors
        assert confirmation_error in errors
        assert error in check(replace(model, sku=HRGBIC.sku))

    for model in (
        replace(paired, geometry=replace(paired.geometry, sections=3)),
        replace(paired, status=replace(paired.status, bulk=frozenset({Read.SEGMENTS}))),
        replace(paired, confirm={**paired.confirm, Capability.SEGMENT_COLOUR_TEMP: ACK}),
        replace(HRGBIC, confirm={**HRGBIC.confirm, Capability.SEGMENT_COLOUR_TEMP: Read.COLOUR_MODE}),
    ):
        assert confirmation_error in _settings(model)


def test_music_target_declarations_require_a_compatible_writer_and_mask() -> None:
    paired = replace(
        PAIRED_MUSIC,
        identity=HPAGES.identity,
        status=replace(HPAGES.status, segment_group_size=3),
        geometry=replace(PAIRED_MUSIC.geometry, fit_layered=False),
        effects={},
        scenes=None,
        paint=None,
        palette=None,
        layered_recipe=None,
    )
    assert paired.music is not None
    mode = paired.music.modes[0]
    error = "music rhythm colour target"
    assert check(paired) == []
    wrong_writer = replace(paired, commands=HPAGES.commands)
    wrong_mask = replace(paired, music=Music(modes=(replace(mode, colour_targets={"left": 2}),)))
    for model in (wrong_writer, wrong_mask):
        assert any(error in found and "cannot be written" in found for found in check(model))
    with pytest.raises(ValueError, match="distinct positive masks"):
        replace(mode, colour_targets={"left": 1, "right": 1})


@pytest.mark.parametrize("capability", [Capability.SEGMENT_RGB, Capability.SEGMENT_COLOUR_TEMP])
@pytest.mark.parametrize("evidence", [ACK, Read.SEGMENTS, None])
@pytest.mark.parametrize("segment_pages", [False, True])
def test_paired_colour_requires_mode_confirmation(
    capability: Capability, evidence: Evidence | None, segment_pages: bool
) -> None:
    confirm = {
        **HRGBIC.confirm,
        Capability.SEGMENT_RGB: Read.COLOUR_MODE,
        Capability.SEGMENT_COLOUR_TEMP: Read.COLOUR_MODE,
    }
    status = replace(HRGBIC.status, mode_pair_colour=True)
    if not segment_pages:
        status = replace(
            status,
            connect=tuple(step for step in status.connect if step.read != Read.SEGMENTS),
            polled=tuple(step for step in status.polled if step.read != Read.SEGMENTS),
        )
    paired = replace(
        HRGBIC,
        geometry=replace(HRGBIC.geometry, sections=2),
        commands=replace(
            HRGBIC.commands,
            mask=segment_mask_pair,
            writers=replace(HRGBIC.commands.writers, static_colour=paired_colour.static_colour),
        ),
        status=status,
        confirm=confirm,
    )
    error = f"paired {capability} must be confirmed by colour mode"
    assert (Read.SEGMENTS in paired.reads) == segment_pages
    assert check(paired) == []
    if evidence is None:
        del confirm[capability]
    else:
        confirm[capability] = evidence
    assert error in check(paired)
    without_capability = replace(paired, capabilities=paired.capabilities - {capability})
    assert error not in check(without_capability)


def test_unpaired_colour_without_segment_pages_can_confirm_by_ack() -> None:
    model = replace(
        HRGBIC,
        status=replace(
            HRGBIC.status,
            connect=tuple(step for step in HRGBIC.status.connect if step.read != Read.SEGMENTS),
            polled=tuple(step for step in HRGBIC.status.polled if step.read != Read.SEGMENTS),
        ),
        confirm={**HRGBIC.confirm, Capability.SEGMENT_RGB: ACK, Capability.SEGMENT_COLOUR_TEMP: ACK},
    )
    assert check(model) == []


def test_inherited_music_sensitivity_follows_a_resolved_limit() -> None:
    rule = Rule(
        "test: music sensitivity ceiling",
        cases=(Case((When("2.00.00"),), Outcome(music_sensitivity_max=80)),),
        otherwise=Outcome(music_sensitivity_max=99),
    )
    model = replace(HRGBIC, rules=(*HRGBIC.rules, rule))
    assert check(model) == []
    assert music_template(resolve(model, "2.00.00", "1.00.03", (10, 1)), "spectrum")["sensitivity"] == 80


def test_copied_standard_music_mode_is_flagged() -> None:
    copied = (MusicMode("energetic", 0x05, colour_modes=(), default_colour_mode=None),)
    model = replace(HRGBIC, music=Music(modes=copied))
    assert any("STANDARD_MUSIC_MODES" in error for error in check(model))


def test_recipe_selector_overrides_keep_standard_modes_and_reject_duplicate_declarations() -> None:
    piano = next(mode for mode in rgbic_music(15).modes if mode.slug == "piano_keys")
    recipe = replace(HRGBIC, music=Music(recipe=Recipe.RGBIC, modes=STANDARD_MUSIC_MODES))
    assert recipe.music is not None
    assert check(recipe) == []
    resolved = resolve(recipe, "1.06.00", "1.00.03", (10, 1))
    assert resolved.music is not None
    assert all(mode is standard for mode, standard in zip(resolved.music.modes, STANDARD_MUSIC_MODES, strict=False))

    copied = replace(recipe, music=replace(recipe.music, modes=(replace(STANDARD_MUSIC_MODES[0]),)))
    assert any("STANDARD_MUSIC_MODES" in error for error in check(copied))
    unchanged_piano = replace(recipe, music=replace(recipe.music, modes=(piano,)))
    assert any("selector code only" in error for error in check(unchanged_piano))
    changed_attributes = replace(
        STANDARD_MUSIC_MODES[0], code=0x03, colour_modes=("auto", "specified"), default_colour_mode="auto"
    )
    altered = replace(recipe, music=replace(recipe.music, modes=(changed_attributes,)))
    assert any("selector code only" in error for error in check(altered))
    assert piano.preset is not None
    changed_preset = replace(
        piano, code=0x07, preset=replace(piano.preset, settings={**piano.preset.settings, "speed": 1})
    )
    altered = replace(recipe, music=replace(recipe.music, modes=(changed_preset,)))
    assert any("selector code only" in error for error in check(altered))
    duplicate = replace(
        recipe,
        music=replace(
            recipe.music,
            modes=(replace(STANDARD_MUSIC_MODES[0], code=0x03), replace(STANDARD_MUSIC_MODES[0], code=0x04)),
        ),
    )
    assert any("slugs and codes must be unique" in error for error in check(duplicate))


def test_recipe_checker_accepts_identity_selected_standard_codes_with_scaled_companions() -> None:
    standard = tuple(replace(mode, code=0x10 + index) for index, mode in enumerate(STANDARD_MUSIC_MODES))
    model = replace(
        HRGBIC,
        music=Music(
            recipe=Recipe.RGBIC,
            modes=standard,
            rgbic=RgbicMusicOptions(scaled_piano=True),
            mode_overrides={"piano_keys": MusicModeOverride(code=0x07)},
        ),
    )
    assert _recipes(model) == []
    resolved = resolve(model, "1.06.00", "1.00.03", (10, 1))
    assert resolved.music is not None
    assert [mode.code for mode in resolved.music.modes[:4]] == [0x10, 0x11, 0x12, 0x13]
    assert next(mode for mode in resolved.music.modes if mode.slug == "piano_keys").code == 0x07


@pytest.mark.parametrize("reverse_rules", [False, True])
@pytest.mark.parametrize(
    ("protocol", "firmware", "expanded", "codes", "selector"),
    [
        ((1, 1), "1.07.99", False, (0, 2), 0x0C),
        ((1, 1), "1.08.00", True, (0, 2), 0x0C),
        ((2, 1), "1.07.99", False, (5, 6), 0x13),
        ((2, 1), "1.08.00", True, (5, 6), 0x13),
        (None, "1.07.99", True, (5, 6), 0x13),
        ((99, 1), "1.07.99", False, (5, 6), 0x13),
    ],
)
def test_fixed_music_roster_and_selector_rules_compose_without_a_recipe(
    reverse_rules: bool,
    protocol: tuple[int, int] | None,
    firmware: str,
    expanded: bool,
    codes: tuple[int, ...],
    selector: int,
) -> None:
    base = (STANDARD_MUSIC_MODES[0], STANDARD_MUSIC_MODES[3])
    companions = (MusicMode("companion", 3),)
    protocols = frozenset({ProtocolId(1, 1), ProtocolId(2, 1)})
    old_codes = {mode.slug: MusicModeOverride(code=code) for mode, code in zip(base, (0, 2), strict=True)}
    selector_rule = Rule(
        "selector and base codes by protocol",
        cases=(
            Case(
                (When(protocol_ids=frozenset({ProtocolId(1, 1)})),),
                Outcome(
                    commands_writers_music_selector=early_commands.music_selector,
                    music_mode_overrides=old_codes,
                ),
            ),
        ),
        otherwise=Outcome(
            commands_writers_music_selector=standard_commands.music_selector,
            music_mode_overrides={},
        ),
    )
    roster_rule = Rule(
        "companion roster by firmware or absent protocol",
        cases=(
            Case((When("1.08.00"),), Outcome(music_modes=(*base, *companions))),
            Case((When(protocol_ids=protocols),), Outcome(music_modes=base)),
        ),
        otherwise=Outcome(music_modes=(*base, *companions)),
    )
    rules = (selector_rule, roster_rule)
    model = replace(
        HVIDEO,
        identity=replace(HRGBIC.identity, protocol_ids=protocols),
        music=Music(),
        rules=tuple(reversed(rules)) if reverse_rules else rules,
    )
    assert model.geometry.lights is None
    assert check(model) == [], "\n".join(check(model))
    resolved = resolve(model, firmware, "1.00.03", protocol)
    assert resolved.music is not None
    assert tuple(mode.code for mode in resolved.music.modes[:2]) == codes
    assert tuple(mode.slug for mode in resolved.music.modes) == tuple(
        mode.slug for mode in (*base, *companions) if expanded or mode in base
    )
    for mode, code in zip(base, codes, strict=True):
        intent = MusicIntent(mode.slug, power_on=False)
        assert frames(resolved, intent)[-1][:4] == bytes((0x33, 0x05, selector, code))
        compiled = compile_content(resolved, {"kind": "music", "mode": mode.slug, "sensitivity": 50})
        assert compiled.mode == ("music", code)
        assert reported_signatures(resolved, compiled.mode) == {compiled.signature}
        assert compiled.signature not in reported_signatures(resolved, ("music", 255))
    if expanded:
        assert frames(resolved, MusicIntent("companion", power_on=False))[-1][3] == 3
    else:
        with pytest.raises(ValueError, match="companion"):
            frames(resolved, MusicIntent("companion", power_on=False))
    assert resolve(model, firmware, "1.00.03", protocol) == resolved
    reordered = resolve(replace(model, rules=tuple(reversed(model.rules))), firmware, "1.00.03", protocol)
    assert replace(resolved, rules=()) == replace(reordered, rules=())
    assert frames(resolved, MusicIntent("energetic")) == frames(reordered, MusicIntent("energetic"))


def _palette_wire(model: Model, content: dict[str, object], transfer: Transfer) -> int:
    wire = frames(model, compile_content(model, content).intent)
    assert all(len(packet) == 20 for packet in wire)
    assert all(packet[0] == (0xA1 if transfer is Transfer.EARLY else 0xA3) for packet in wire[:-1])
    assert wire[-1][:5] == bytes((0x33, 0x05, 0x0A, 24, 0))
    assert all(xor_checksum(packet[:-1]) == packet[-1] for packet in wire)
    return len(wire)


def test_palette_admission_rules_resolve_every_identity_and_order_without_inheriting_routes() -> None:
    families = STANDARD_PALETTE.families
    old = tuple(
        replace(family, supports_multi=None) if family.code < 4 else family for family in families if family.code <= 4
    )
    protocols = (ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(2, 1), ProtocolId(2, 2), ProtocolId(3, 1), None)
    early = EffectRoute(Transfer.EARLY, Start.DIY, default_code=24)
    later = EffectRoute(Transfer.BYTE_INDEX, Start.DIY, default_code=24)
    rules = (
        Rule(
            "hardware selects the palette roster",
            (Case((When(hardware_at_least="1.00.02"),), Outcome(palette_families=families)),),
            Outcome(palette_families=old),
        ),
        Rule(
            "firmware admits gated palette families",
            (Case((When("1.02.03"),), Outcome(palette_multi_families=frozenset({0, 1, 2, 3}))),),
            Outcome(palette_multi_families=frozenset()),
        ),
        Rule(
            "protocol selects both palette routes",
            (
                Case(
                    (When(protocol_ids=frozenset(protocols[2:5])),),
                    Outcome(effects_palette=later, effects_palette_combined=later),
                ),
            ),
            Outcome(effects_palette=early, effects_palette_combined=early),
        ),
    )
    base = replace(
        HVIDEO,
        identity=replace(
            HRGBIC.identity, protocol_ids=frozenset(protocol for protocol in protocols if protocol is not None)
        ),
        music=Music(modes=STANDARD_MUSIC_MODES),
        palette=STANDARD_PALETTE,
        effects={},
        rules=(),
    )
    models = tuple(replace(base, rules=order) for order in permutations(rules))
    for model in models:
        assert check(model) == [], "\n".join(check(model))
    counts: Counter[str] = Counter()
    rows = []
    for hardware, firmware, protocol in product(
        (None, "1.00.01", "1.00.02", "1.00.03"), (None, "1.02.02", "1.02.03", "1.02.04"), protocols
    ):
        modern = hardware in {"1.00.02", "1.00.03"}
        admitted = firmware in {"1.02.03", "1.02.04"}
        codes = (0, 1, 2, 3, 4, 8, 9, 10) if modern else (0, 1, 2, 3, 4)
        multi = (0, 1, 2, 3, 8, 9) if modern else (0, 1, 2, 3) if admitted else ()
        route = later if protocol is not None and protocol.protocol_type >= 2 else early
        snapshots = []
        for model in models:
            resolved = resolve(model, firmware, hardware, protocol)
            assert resolved == build(resolve_rules(model, firmware, hardware, protocol))
            assert build(resolved) is resolved
            assert resolved.palette is not None
            assert tuple(family.code for family in resolved.palette.families) == codes
            assert tuple(family.code for family in resolved.palette.families if family.supports_multi) == multi
            assert all(isinstance(family.supports_multi, bool) for family in resolved.palette.families)
            assert resolved.effects[EffectKind.PALETTE] is route
            assert (EffectKind.PALETTE_COMBINED in resolved.effects) == bool(multi)
            assert not multi or resolved.effects[EffectKind.PALETTE_COMBINED] is route
            snapshots.append((resolved.palette, resolved.effects))
            for family in families:
                for style in family.substyles:
                    for combined in (False, True):
                        expected = family.code in (multi if combined else codes)
                        content: dict[str, object] = {
                            "kind": "palette_combined" if combined else "palette",
                            "speed": 50,
                            "palette": [[1, 2, 3], [4, 5, 6]],
                        }
                        if combined:
                            content["effects"] = [{"family": family.code, "variant": style.code}] * 2
                        else:
                            content.update(family=family.code, variant=style.code)
                        try:
                            sent = _palette_wire(resolved, content, route.transfer)
                        except EffectError:
                            assert not expected, (hardware, firmware, protocol, content)
                            counts["refusals"] += 1
                            continue
                        assert expected, (hardware, firmware, protocol, content)
                        counts["combined" if combined else "single"] += 1
                        counts["frames"] += sent
            counts["resolutions"] += 1
        assert all(snapshot == snapshots[0] for snapshot in snapshots)
        rows.append(
            {
                "hardware": hardware,
                "firmware": firmware,
                "protocol": list(protocol) if protocol is not None else None,
                "families": list(codes),
                "multi": list(multi),
                "transfer": route.transfer.value,
            }
        )
    assert counts == {"resolutions": 576, "single": 9504, "combined": 5904, "refusals": 6480, "frames": 53928}
    assert sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == (
        "473f69eb46d1a098d10b6fd5965a887df300017f08ad2fb18902c05d1fa3b33e"
    )


def test_geometry_and_recipe_invariants_are_flagged() -> None:
    no_lights = replace(HRGBIC, geometry=Geometry(sections=15, lights=None, fit_layered=True))
    errors = check(no_lights)
    assert any("fit_layered needs a positive light count" in e for e in errors)
    assert any("music recipe needs a positive light count" in e for e in errors)
    assert any("layered recipe needs a positive light count" in e for e in errors)

    no_layout_lights = replace(HRGBIC, geometry=Geometry(sections=SectionLayout(per_section=2, max_sections=10)))
    assert any("section layout needs a positive nominal light count" in e for e in check(no_layout_lights))

    zero_layout = replace(HRGBIC, geometry=Geometry(SectionLayout(per_section=0, max_sections=10), lights=15))
    assert "section layout needs positive per_section and max_sections" in check(zero_layout)

    colliding = replace(
        HRGBIC,
        music=Music(
            modes=(MusicMode("separation", 0x99, colour_modes=(), default_colour_mode=None),),
            recipe=Recipe.RGBIC,
        ),
    )
    assert any("may override their selector code only" in e for e in check(colliding))

    both_layered = replace(HRGBIC, layered_recipe=Recipe.RGBIC, layered_presets=rgbic_layered_presets(15))
    assert any("layered_recipe and layered_presets cannot both be set" in e for e in check(both_layered))


def test_h6076_separation_points_and_h6020_opaque_music_reply() -> None:
    h6076 = resolve(registry.MODELS["H6076"], "1.02.00", "1.00.00", (1, 1))
    template = music_template(h6076, "separation")
    assert frames(h6076, compile_content(h6076, {**template, "parameters": {"point": 3, "gradient": False}}).intent)
    with pytest.raises(ValueError, match="point"):
        compile_content(h6076, {**template, "parameters": {"point": 4, "gradient": False}})
    h6020 = registry.MODELS["H6020"]
    body = bytes([0xAA, 0x05, 0x13, 0x41, 99]) + bytes(14)
    reply = status.decode(h6020, body + bytes((xor_checksum(body),)))
    assert reply == status.Reply(("colour_mode", 0), {"mode": ("music", 0x41)})
