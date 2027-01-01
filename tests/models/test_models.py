"""Generic consistency over every model in models/."""

import json
import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import replace
from enum import IntEnum
from functools import cache
from itertools import chain
from pathlib import Path
from typing import cast

import pytest
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util.yaml import load_yaml_dict
from kaitaistruct import KaitaiStructError
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.effect_names import every_category, supported_categories
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.layers import preset_layer_content
from custom_components.ha_govee_led_ble.effects.scenes import catalogue_content
from custom_components.ha_govee_led_ble.effects.templates import layered_template, music_template
from custom_components.ha_govee_led_ble.models import catalogue, registry
from custom_components.ha_govee_led_ble.models.catalogue import Scene as CatalogueScene
from custom_components.ha_govee_led_ble.models.catalogue import SceneType, scenes
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.geometry import capped_or_normal
from custom_components.ha_govee_led_ble.models.h66a0.video import CONTRAST
from custom_components.ha_govee_led_ble.models.h617a.palette import PALETTE as STRIP_PALETTE
from custom_components.ha_govee_led_ble.models.h8604.video import BOX
from custom_components.ha_govee_led_ble.models.identity import discovery_sku
from custom_components.ha_govee_led_ble.models.lamp_presets import LampPreset
from custom_components.ha_govee_led_ble.models.music import BY_LAMP, KEPT, NO_EFFECT, CarryOver, Span, bind_music
from custom_components.ha_govee_led_ble.models.music_replies import InlineMusicObservation, described_music
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Design,
    Operation,
    Operations,
    Product,
    Reports,
    Resolved,
    Specification,
    Unit,
    Video,
    as_picked,
)
from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.scenes import (
    ANY_FORMAT,
    EVERY_SCENE_OPERATION,
    SceneMenu,
    SceneRoutes,
    bind_scenes,
)
from custom_components.ha_govee_led_ble.models.static_colour import (
    Flagged,
    FlaggedOrLowest,
    colour_from_mode_reply_not_mode_0b,
)
from custom_components.ha_govee_led_ble.models.status import EVERY_SECTION, exactly_one
from custom_components.ha_govee_led_ble.models.video import WhiteBalanceScale
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    RED,
    Capability,
    Clock,
    Control,
    EffectKind,
    MusicMode,
    MusicPreset,
    PolledRead,
    ProtocolId,
    Read,
    Register,
    SectionLayout,
    Transfer,
    VideoSetting,
    part_mask_bits,
)
from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard, parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import (
    COMMAND_PREFIX,
    QUERY_PREFIX,
    BulkAssembly,
    fragment_byte_indexed,
    word_indexed_uploads,
    xor_checksum,
)
from custom_components.ha_govee_led_ble.protocol.writers import (
    bulk_status,
    effect_bodies,
    parts,
    standard_commands,
    standard_queries,
    video_settings,
)
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import composed_scene
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.intents import (
    DISPLAY_SETTING,
    Brightness,
    Colour,
    ColourTemp,
    LayeredEffect,
    MusicIntent,
    PaintDiy,
    PaletteDiy,
    PartPower,
    Power,
    Query,
    Scene,
    SegmentColour,
    SegmentColourTemp,
    SetLightCount,
    SetOwn,
    SetRegister,
    SetSceneGroupLayout,
    VideoIntent,
    cancel_light_count,
    check_video,
    edit_video,
    evidence,
    frames,
)
from custom_components.ha_govee_led_ble.studio import projection
from tests.fake_lamp import bulk_frames, frame, mode_colours
from tests.identified import before_write_interval, protocol_ids, resolve_for, with_scenes_of
from tests.lamps import DIRECT_VIDEO, HPAGES, HRGBIC, INDEXED_PARTS, PARTS
from tests.lamps.layered import BLANK_LAYER
from tests.lamps.music import ENERGETIC_WITH_PALETTE, strip_music
from tests.lamps.picture import CAPTURE_REGION_VIDEO
from tests.lamps.recipes import MUSIC_PALETTE
from tests.lamps.settings import POWER_ON
from tests.templates import templates
lazy from tests.models.check import check

RGBIC_LOCAL_SCENES = {0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22}


def _music_model(music: tuple[MusicMode, ...], lights: int = 15) -> Resolved:
    model = resolve_for(HRGBIC)
    return replace(
        model,
        declarations=(
            *tuple(d for d in model.declarations if d not in (model.music_spec, model.layout)),
            Specification.layout(lights=lights),
            Specification.music(
                music,
                Operations.music,
                sensitivity=Span(0, 99, 99),
                confirm=Reports.mode,
                upload_reply="status" if any(mode.preset for mode in music) else None,
                carry=CarryOver(
                    sensitivity=KEPT,
                    style=NO_EFFECT,
                    colour_mode=NO_EFFECT,
                    colour=NO_EFFECT,
                    colour_under_automatic=False,
                ),
                start_mode=music[0].slug,
                before_write_interval=0.0,
            ),
        ),
    )


MODELS = list(registry.MODELS.values())


def _needs_reading(model: Resolved, register: Register) -> bool:
    """Whether the command exists only once the lamp has reported something."""
    return (setting := model.setting(register)) is not None and setting.prepare is not None and setting.writer is None


@pytest.mark.parametrize(
    ("kind", "version", "operation", "default"),
    [
        (SceneType.PLAIN, 1, 0, True),
        (SceneType.PLAIN, 2, 0, True),
        (SceneType.PALETTE, 1, 1, True),
        (SceneType.LAYERED, 0, 2, True),
        (SceneType.LAYERED, 1, 3, False),
        (SceneType.LAYERED, 7, 3, False),
        (SceneType.GRAFFITI, 4, 4, True),
        (SceneType.NATIVE, 0, 5, True),
    ],
)
def test_scene_operation_admission(kind: SceneType, version: int, operation: int, default: bool) -> None:
    scene = CatalogueScene("Test", 23, kind, b"", scene_format=version)
    plain = SceneRoutes.scenes_by_upload(
        operations=EVERY_SCENE_OPERATION,
        scene_formats=frozenset({0}),
        compose=composed_scene,
        palette_colours=(1, 8),
        confirm_start=False,
        upload_reply="status",
        before_write_interval=0.0,
    )
    assert (
        bind_scenes(
            SceneMenu(),
            plain,
            confirm=Reports.mode,
            speed_names=(),
            start=Operations.scene_selector,
            edited_start=None,
        ).accepts(scene)
        is default
    )
    axis = bind_scenes(
        SceneMenu(),
        SceneRoutes.scenes_by_upload(
            operations=frozenset({operation}),
            scene_formats=ANY_FORMAT,
            compose=composed_scene,
            palette_colours=(1, 8),
            confirm_start=False,
            upload_reply="status",
            before_write_interval=0.0,
        ),
        confirm=Reports.mode,
        speed_names=(),
        start=Operations.scene_selector,
        edited_start=None,
    )
    assert axis.accepts(scene)
    assert not replace(axis, operations=frozenset()).accepts(scene)


@pytest.mark.parametrize("sku", ["H617A", "H6020", "H6102", "H6125", "H60A6", "H7020", "H7029"])
def test_diy_report_preserves_unsigned_selector_identity(sku: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol="10/1" if sku == "H617A" else "1/1")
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
    model = resolve_for(registry.MODELS["H6102"], protocol="1/1", firmware=firmware, hardware="1.00.03")
    reply = status.decode(model, frame(0xAA, 5, 4, 7, 1))
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("scene", code)


@pytest.mark.parametrize(
    ("firmware", "hardware", "limit"),
    [
        ("1.01.19", "1.00.02", False),
        ("1.01.20", "1.00.01", False),
        ("1.03.00", "1.00.02", True),
        ("1.03.01", "1.00.01", False),
        ("1.03.01", "1.00.02", True),
    ],
)
def test_h6102_current_limit_follows_hardware_1_00_02(firmware: str, hardware: str, limit: bool) -> None:
    model = resolve_for(registry.MODELS["H6102"], protocol="1/1", firmware=firmware, hardware=hardware)
    assert (Control.CURRENT_LIMIT in model.controls) is limit


@pytest.mark.parametrize(
    ("slug", "count", "parameters", "body"),
    [
        ("flowing_light", 2, (("direction", "up"),), "89020102030405060200"),
        ("flow", 1, (("groups", 3), ("direction", "reverse")), "5901010203010305"),
        ("light_waves", 1, (("sync", True),), "630101020301"),
        ("hopping", 4, (("background", (13, 14, 15)),), "48040102030405060708090a0b0c0d0e0f030000"),
    ],
)
def test_h7046_music_companions_and_sensitivity(
    slug: str, count: int, parameters: tuple[tuple[str, object], ...], body: str
) -> None:
    model = resolve_for(registry.MODELS["H7046"], protocol="1/1")
    data = bytes.fromhex(body)
    palette = ((1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12))
    intent = MusicIntent(slug, 90, palette=palette[:count], parameters=parameters)
    selector = frame(0x33, 0x05, 0x13, data[0], 90)
    assert frames(model, intent) == [*fragment_byte_indexed(0x41, data), selector]
    assert frames(model, MusicIntent(slug, 90, sensitivity_only=True)) == [selector]


@pytest.mark.parametrize(("calm", "body"), [(None, "030001010203"), (True, "030101010203")])
def test_h7046_rhythm_sends_its_style_with_the_colours(calm: bool | None, body: str) -> None:
    model = resolve_for(registry.MODELS["H7046"], protocol="1/1")
    intent = MusicIntent("rhythm", 90, calm=calm, palette=((1, 2, 3),))
    upload = fragment_byte_indexed(0x41, bytes.fromhex(body))
    assert frames(model, intent) == [*upload, frame(0x33, 0x05, 0x13, 0x03, 90)]


@pytest.mark.parametrize("protocol", [ProtocolId(1, 1), ProtocolId(2, 1)])
def test_h6042_music_repeats_style_and_bass_in_the_selector(protocol: ProtocolId) -> None:
    model = resolve_for(registry.MODELS["H6042"], protocol=str(protocol), firmware="1.00.06", hardware="3.05.01")
    options = (("style", "soft"), ("heavy_bass", True))
    intent = MusicIntent("rhythm", 90, palette=((1, 2, 3),), parameters=options)
    selector = frame(0x33, 5, 0x13, 90, 75, 1, 1)
    assert frames(model, intent) == [*fragment_byte_indexed(0x41, bytes.fromhex("4b 01 01 02 03 01 01")), selector]
    assert frames(model, MusicIntent("rhythm", 90, parameters=options, sensitivity_only=True)) == [selector]
    reply = status.decode(model, frame(0xAA, 5, 0x13, 90, 75, 1, 1))
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("music", 75)


def test_h7046_music_reports_do_not_interpret_palette_bytes_as_inline_style() -> None:
    model = resolve_for(registry.MODELS["H7046"], protocol="1/1")
    reply = status.decode(model, frame(0xAA, 0x05, 0x13, 0x51, 0x63, 8, 1, 255, 0, 0))
    assert isinstance(reply, status.Reply)
    assert reply.fields == {"mode": ("music", 0x51)}
    (packet,) = bulk_frames(bytes.fromhex("05021348010101"))
    reply = status.decode(model, packet, BulkAssembly())
    assert isinstance(reply, status.Reply)
    assert reply.fields == {"mode": ("music", 0x48), "power": True}


def test_h7046_grouped_ack_has_no_native_scene_prefix() -> None:
    model = resolve_for(registry.MODELS["H7046"], protocol="1/1")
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
    model = resolve_for(registry.MODELS[sku], protocol="1/2", firmware="1.01.26", hardware="3.07.01")
    assert model.scenes is not None
    sent = frames(model, Scene(scene))
    assert sent[0].startswith(bytes.fromhex(start))
    assert sent[-1] == standard_commands.scene_selector(model.scenes.by_name[scene].code)


def test_versioned_plain_scene_sends_only_its_selector() -> None:
    model = resolve_for(registry.MODELS["H60B2"], protocol="1/1")
    assert frames(model, Scene("sunrise b")) == [standard_commands.scene_selector(2)]


def test_a_native_scene_without_its_marker_is_refused() -> None:
    family = resolve_for(registry.MODELS["H60A6"], protocol="1/1").native_families[797]
    assert family.from_catalogue(family.to_catalogue(b"\x01")) == b"\x01"
    with pytest.raises(ValueError, match="no marker"):
        family.from_catalogue(b"\x01")


def test_combined_installed_count_uses_factory_limit_after_reconnect() -> None:
    base = registry.MODELS["H7046"]
    model = resolve_for(base, protocol="1/3", firmware="1.01.26", hardware="3.07.01", lights=554)
    assert model.segments == 10
    (packet,) = bulk_frames(bytes.fromhex("4003044c14010101"))
    reply = status.decode(
        model, packet, BulkAssembly(), factory_geometry=lambda: resolve_for(base, protocol="1/3").geometry
    )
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
        ({"speed": {"minimum": 1, "maximum": 10, "default": 11}}, "invalid scene speed range"),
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
        "H6097 H6099 H60A1 H60A4 H60A6 H60B0 H60B2 H6102 H6117 H6125 H6127 H612A H6138 H6139 H613B H613C H613D H613E "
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


@pytest.mark.parametrize("sku", ["H605C", "H6097", "H6099", "H6199", "H66A0", "H8604"])
def test_backlight_scenes_offer_plain_palette_and_layered_operations_only(sku: str) -> None:
    scenes = resolve_for(registry.MODELS[sku], protocol="1/1", firmware="1.10.00", hardware="1.00.02").scenes
    assert scenes is not None
    for kind, scene_format in (
        (SceneType.PLAIN, 0),
        (SceneType.PALETTE, 0),
        (SceneType.LAYERED, 0),
        (SceneType.LAYERED, 2),
    ):
        assert scenes.accepts(CatalogueScene("Supported", 401, kind, b"", scene_format=scene_format))
    for kind in (SceneType.GRAFFITI, SceneType.NATIVE, SceneType.COMPOSE):
        assert not scenes.accepts(CatalogueScene("Unsupported", 401, kind, b""))


@pytest.mark.parametrize("sku", ["H617A", "H617C", "H617E", "H617F", "H618A", "H619A"])
@pytest.mark.parametrize("firmware", ["1.05.99", "1.06.00"])
def test_segmented_scene_operations(sku: str, firmware: str) -> None:
    model = registry.MODELS[sku]
    scenes = resolve_for(model, protocol=str(min(protocol_ids(model))), firmware=firmware, hardware="1.00.03").scenes
    assert scenes is not None
    assert scenes.accepts(CatalogueScene("Original", 401, SceneType.LAYERED, b""))
    assert scenes.accepts(CatalogueScene("Extended", 402, SceneType.LAYERED, b"", scene_format=1)) == (
        firmware == "1.06.00"
    )
    assert not scenes.accepts(CatalogueScene("Graffiti", 403, SceneType.GRAFFITI, b""))
    assert not scenes.accepts(CatalogueScene("Native", 404, SceneType.NATIVE, b""))


@pytest.mark.parametrize("protocol", [ProtocolId(1, 1), ProtocolId(2, 1)])
def test_h600b_scene_operations(protocol: ProtocolId) -> None:
    model = resolve_for(registry.MODELS["H600B"], protocol=str(protocol), firmware="1.00.11", hardware="4.01.01")
    assert model.scenes is not None
    for kind in (SceneType.PLAIN, SceneType.PALETTE):
        assert model.scenes.accepts(CatalogueScene("Supported", 401, kind, b""))
    for kind in (SceneType.LAYERED, SceneType.GRAFFITI, SceneType.NATIVE):
        assert not model.scenes.accepts(CatalogueScene("Unsupported", 401, kind, b""))


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "2/2"])
def test_h6046_poll_keeps_state_bars_and_segments_fresh(protocol: str) -> None:
    model = resolve_for(registry.MODELS["H6046"], protocol=protocol)
    assert frames(model, Query(Read.COLOUR_MODE))[0] == frame(QUERY_PREFIX, 0x05, 1)
    assert {
        PolledRead(Read.PARTS, Clock.EVERY_POLL),
        PolledRead(Read.BRIGHTNESS, Clock.STATE),
        PolledRead(Read.COLOUR_MODE, Clock.STATE),
        PolledRead(Read.SEGMENTS, Clock.SEGMENTS),
    } <= set(model.status.polled)


@pytest.mark.parametrize(("sku", "firmware"), [("H6046", "1.00.00"), ("H6053", "1.00.11"), ("H6053", "1.00.12")])
def test_bar_part_flags_follow_the_reference(sku: str, firmware: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol="1/1", firmware=firmware, hardware="1.00.00")
    for wire_mask in range(256):
        packet = frame(QUERY_PREFIX, 0x33, wire_mask)
        reply = status.decode(model, packet)
        mask = wire_mask if wire_mask in (0x00, 0x01, 0x10, 0x11) else 0
        fields = {("part", 0): bool(mask & 0x01), ("part", 4): bool(mask & 0x10), "power": bool(mask)}
        assert reply == status.Reply(("parts", 0), fields)
        parsed = parse(schema_root(model.schema).Notify, packet, model.segments, model.status.segment_group_size)
        assert parsed.body.body.wire_mask == wire_mask


@pytest.mark.parametrize("sku", ["H6042", "H6046", "H6053"])
def test_bar_palette_speeds_start_at_one(sku: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol="1/1", firmware="1.08.00")
    family = {"family": 0, "style": 0}
    for selection in (family | {"kind": "palette"}, {"kind": "palette_combined", "effects": [family]}):
        content = selection | {"palette": [[1, 2, 3]]}
        with pytest.raises(EffectError, match="speed"):
            compile_content(model, content | {"speed": 0}, diy_code=37)
        compile_content(model, content | {"speed": 1}, diy_code=37)


@pytest.mark.parametrize("sku", ["H6046", "H6053"])
def test_bars_take_power_only_from_their_own_reply(sku: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol="1/1", firmware="1.00.12", hardware="1.00.00")
    assert status.decode(model, frame(0xEE, 0x30, 1, 1)) is None


@pytest.mark.parametrize(
    ("firmware", "reply", "selector"), [("1.00.11", Read.COLOUR_MODE, 0x0D), ("1.00.12", Read.SEGMENTS, 0x15)]
)
def test_h6053_bar_colour_confirmation_follows_the_writer(firmware: str, reply: Read, selector: int) -> None:
    model = resolve_for(registry.MODELS["H6053"], protocol="1/1", firmware=firmware, hardware="1.00.00")
    for intent in (SegmentColour((((1,), (1, 2, 3)),)), SegmentColourTemp((1,), 4000)):
        assert frames(model, intent)[0][:3] == bytes((0x33, 5, selector))
        assert evidence(model, intent) is reply
        assert reply in model.reads


@pytest.mark.parametrize(("protocol", "selector", "code"), [("1/1", 0x0C, 5), ("2/1", 0x13, 3)])
def test_h6053_music_targets_match_the_bar_switches(protocol: str, selector: int, code: int) -> None:
    model = resolve_for(registry.MODELS["H6053"], protocol=protocol, firmware="1.00.11", hardware="1.00.00")
    assert model.music
    rhythm = next(mode for mode in model.music.modes if mode.slug == "rhythm")
    with pytest.raises(ValueError, match="distinct positive masks"):
        replace(
            rhythm,
            colour_targets={"left_bar": 1, "right_bar": 1},
            colour_target_labels={"left_bar": "Left Bar", "right_bar": "Right Bar"},
        )
    for target, mask in (("left_bar", 1), ("right_bar", 16), ("both", 17)):
        intent = MusicIntent("rhythm", 50, colour_target=target, colour=(1, 2, 3))
        assert frames(model, intent) == [frame(0x33, 5, selector, code, 50, 0, 1, mask, 1, 2, 3)]


def test_h6046_whole_bar_mode_reads_segmented_kelvin() -> None:
    reply = status.decode(
        resolve_for(registry.MODELS["H6046"], protocol="1/1"),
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
    reply = status.decode(
        resolve_for(registry.MODELS["H6046"], protocol="1/1"), frame(QUERY_PREFIX, 0x05, 0x13, bytes.fromhex(payload))
    )
    assert isinstance(reply, status.Reply) and reply.fields["mode"] == ("music", 5)


def test_h6046_accepts_a_palette_scene_upload_and_its_acknowledgement() -> None:
    model = resolve_for(registry.MODELS["H6046"], protocol="1/1")
    assert model.scenes is not None
    model = replace(model, product=with_scenes_of(model.product, "h600a"))
    assert model.scenes is not None
    key, scene = next((key, scene) for key, scene in model.scenes.by_name.items() if scene.template == (1172, 1234))

    sent = frames(model, Scene(key))
    assert guard(model.schema, sent, frozenset({Transfer.BYTE_INDEX})) == sent
    assert sent[0][4] == 0x01
    assert sent[-1] == standard_commands.scene_selector(scene.code)
    assert status.reply_keys(model, sent) == [None] * (len(sent) - 2) + [("ack", 0xA3, 0x01), ("ack", 0x33, 5)]
    assert status.decode(model, frame(0xA3, 0x01, 0, 1)) == status.Ack(("ack", 0xA3, 0x01), True)
    assert status.decode(model, frame(0xA3, 0x01, 1, 0)) == status.Ack(("ack", 0xA3, 0x01), False)


def test_h6046_admits_structural_graffiti_uploads() -> None:
    model = resolve_for(registry.MODELS["H6046"], protocol="1/1")
    sent = effect_bodies.graffiti_scene(bytes.fromhex("01000000000000000100000000")).frames
    assert guard(model.schema, sent, frozenset({Transfer.BYTE_INDEX})) == sent
    assert status.reply_keys(model, sent) == [None] * (len(sent) - 1) + [("ack", 0xA3, 0x07)]
    with pytest.raises(RefusedFrameError):
        guard(HPAGES.schema, sent, frozenset({Transfer.BYTE_INDEX}))


def test_indexed_parts_are_written_independently() -> None:
    model = resolve_for(INDEXED_PARTS)
    assert len(model.parts) == 3
    for part in model.parts:
        for on in (True, False):
            assert frames(model, PartPower(part.key, on)) == [parts.indexed_enable(part.enable, on)]


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_brightness_reports_use_the_resolved_register(model: Product) -> None:
    for resolved in (variant for variant in model.variants if variant.status.reads_unasked):
        offset = b"\x02" if model.sku == "H607C" else b""  # its report puts another byte first
        raw = (bytes([0xEE, 0x20]) + offset + bytes([resolved.commands.brightness(50)])).ljust(19, b"\0")
        packet = raw + bytes([xor_checksum(raw)])
        assert status.decode(resolved, packet) == status.Reply(
            (status.REPORT, 0x20), {"brightness": 50, BRIGHTNESS_NUMBER: resolved.commands.brightness(50)}
        )


@pytest.mark.parametrize(
    "model",
    [
        resolve_for(registry.MODELS["H6097"], protocol="1/1"),
        resolve_for(registry.MODELS["H6099"], protocol="1/1"),
        resolve_for(registry.MODELS["H605C"], protocol="1/1"),
    ],
    ids=lambda m: m.sku,
)
@pytest.mark.parametrize("mode", ["movie", "game"])
@pytest.mark.parametrize("fields", [{}, {"saturation": 43}])
def test_fresh_video_templates_admit_partial_requests_without_physical_frames(model: Resolved, mode, fields) -> None:
    content = {"kind": "video", "mode": mode, **fields}
    intent = compile_content(model, content).intent
    assert isinstance(intent, VideoIntent)
    assert check_video(model, intent) == ()
    with pytest.raises(ValueError, match="requires a fresh mode reply"):
        frames(model, intent)


def _validate_video_template(model: Resolved, content: dict[str, object]) -> None:
    intent = compile_content(model, content).intent
    assert isinstance(intent, VideoIntent)
    for step in check_video(model, intent):
        frames(model, step)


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
    base = resolve_for(DIRECT_VIDEO)
    model = replace(
        base,
        declarations=tuple(
            replace(d, contract=CAPTURE_REGION_VIDEO) if isinstance(d, Video) else d for d in base.declarations
        ),
    )
    content = {"kind": "video", "mode": "movie", **fields}
    with pytest.raises(ValueError, match=error):
        _validate_video_template(model, content)


@pytest.mark.parametrize(("mode", "accepted"), [(0, True), (1, True), (0x30, False), (0x31, False)])
def test_h6179_accepts_only_inline_whole_music_writes(mode: int, accepted: bool) -> None:
    raw = bytes([0x33, 0x05, 0x0E, mode, 42]) + bytes(14)
    packet = raw + bytes([xor_checksum(raw)])
    if accepted:
        assert guard("h6179", [packet], frozenset({Transfer.BYTE_INDEX})) == [packet]
    else:
        with pytest.raises(RefusedFrameError):
            guard("h6179", [packet], frozenset({Transfer.BYTE_INDEX}))


@pytest.mark.parametrize(("sensitivity", "colour_flag"), [(99, 2), (255, 0), (255, 255)])
def test_h6179_music_replies_accept_noncanonical_report_values(sensitivity: int, colour_flag: int) -> None:
    model = resolve_for(registry.MODELS["H6179"], protocol="1/1")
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
    model = _music_model((ENERGETIC_WITH_PALETTE,))
    intent = MusicIntent("energetic")
    selector = frames(resolve_for(HRGBIC), intent)
    assert len(selector) == 1 and selector[0][:5] == bytes.fromhex("33 05 13 05 63")
    body = bytes.fromhex("05 07 ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff 8b00ff 01 00")
    assert frames(model, intent) == fragment_byte_indexed(0x41, body) + selector
    edited = replace(intent, palette=((1, 2, 3),))
    assert frames(model, edited) == fragment_byte_indexed(0x41, bytes.fromhex("05 01 010203 01 00")) + selector


@pytest.mark.parametrize(
    ("sku", "protocol", "count"),
    [
        ("H1A43", "1/1", 20),
        ("H617A", "10/1", 15),
        ("H617C", "10/1", 30),
        ("H617E", "10/1", 30),
        ("H617F", "10/1", 45),
        ("H618A", "2/1", 15),
        ("H619A", "2/1", 20),
    ],
)
def test_physical_paint_requires_a_destination(sku, protocol, count) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=protocol, firmware="1.06.00", hardware="1.00.03")
    content = {
        "kind": "painted",
        "background": [0, 0, 0],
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
    model = resolve_for(registry.MODELS[sku], protocol=str(protocol))
    content = {
        "kind": "painted",
        "background": [0, 0, 0],
        "effect": style,
        "speed": 50,
        "brightness": 80,
        "segments": [None] * (count - 1) + [[255, 0, 0]],
    }
    sent = frames(model, compile_content(model, content, diy_code=slot).intent)
    assert sent[0][:8] == bytes((0xA3, 0, 1, 2, 3, direction, 50, 80))
    assert sent[0][8:17] == bytes.fromhex("0000000101ff0000") + bytes([count - 1])
    assert sent[-1][:5] == bytes((0x33, 5, 0x0A, start, 0))


def test_paint_follows_each_lamps_sliders() -> None:
    model = resolve_for(registry.MODELS["H1A42"], protocol="1/2")
    content = {
        "kind": "painted",
        "background": [0, 0, 0],
        "effect": "clockwise",
        "speed": 0,
        "segments": [None] * 11 + [[255, 0, 0]],
    }
    with pytest.raises(EffectError, match="brightness"):
        compile_content(model, {**content, "brightness": 0}, diy_code=24)
    assert frames(model, compile_content(model, {**content, "brightness": 1}, diy_code=24).intent)[0][7] == 1

    h66a0 = resolve_for(registry.MODELS["H66A0"], protocol="1/1")
    paint = projection.catalogue(h66a0)["painted"]
    painted = {
        "kind": "painted",
        **paint["defaults"],
        "background": paint["background"],
        "segments": [[1, 2, 3]] + [None] * (paint["count"] - 1),
    }
    with pytest.raises(EffectError, match="speed"):
        compile_content(h66a0, {**painted, "speed": 0}, diy_code=24)
    compile_content(h66a0, {**painted, "speed": 1}, diy_code=24)

    h60a6 = resolve_for(registry.MODELS["H60A6"], protocol="1/1")
    paint = projection.catalogue(h60a6)["painted"]
    segments = [[1, 2, 3]] + [None] * (paint["count"] - 1)
    compile_content(
        h60a6,
        {
            "kind": "painted",
            **paint["defaults"],
            "background": paint["background"],
            "brightness": 0,
            "segments": segments,
        },
    )


def test_paint_is_refused_without_a_background() -> None:
    model = resolve_for(registry.MODELS["H1A42"], protocol="1/2")
    content = {"kind": "painted", "effect": "clockwise", "speed": 50, "brightness": 50, "segments": [None] * 12}
    with pytest.raises(EffectError, match="painted background"):
        compile_content(model, content, diy_code=24)
    compile_content(model, {**content, "background": [0, 0, 0]}, diy_code=24)


def test_h60a6_native_paint_uses_its_own_family() -> None:
    model = resolve_for(registry.MODELS["H60A6"], protocol="1/1")
    preset = templates(model)["template:native:15"]
    assert preset["family"] == 798
    sent = frames(model, compile_content(model, preset).intent)
    [(_, envelope)] = word_indexed_uploads(sent)
    assert envelope[3:].startswith(bytes.fromhex("58 20 000000 64 01 01"))
    assert sent[-1] == standard_commands.diy_selector(254)
    with pytest.raises(EffectError, match="native effect family"):
        compile_content(model, {**preset, "family": 774})


def test_every_lamp_but_the_colourless_projector_offers_white() -> None:
    """Before adding a lamp here, check every page the reference gives it: white can have a page of its own."""
    without = {
        sku
        for sku, product in registry.MODELS.items()
        for protocol in product.protocols
        for firmware in ("1.00.00", "9.99.99")
        for hardware in ("1.00.00", "3.02.01")
        if Capability.COLOUR_TEMP
        not in resolve_for(product, protocol=protocol, firmware=firmware, hardware=hardware).capabilities
    }
    assert without == {"H6093"}


def test_whole_lamp_takes_no_colour_only_with_one_colour_piece() -> None:
    model = resolve_for(registry.MODELS["H60A6"], protocol="1/2")
    with pytest.raises(ValueError, match="chosen sections"):
        frames(model, Colour((1, 1, 1)))
    assert frames(model, Colour((0, 0, 0)))[0][3:10].hex() == "01000000000000"
    assert frames(model, SegmentColour((((13,), (1, 1, 1)),)))[0][3:12].hex() == "010101010000000000"
    every = frames(model, SegmentColour(((tuple(range(1, 14)), (1, 1, 1)),)))[0]
    assert every[3:7].hex() == "01010101" and every[12:14].hex() == "ff1f"
    assert frames(resolve_for(registry.MODELS["H60A6"], protocol="1/1"), Colour((1, 1, 1)))[0][2:6].hex() == "0d010101"
    with pytest.raises(ValueError, match="chosen sections"):
        frames(resolve_for(registry.MODELS["H705A"], lights=8), Colour((1, 1, 1)))
    assert frames(resolve_for(registry.MODELS["H705A"], lights=4), Colour((1, 1, 1)))
    bars = registry.MODELS["H6053"]
    for protocol, firmware, hardware, refused in (
        ("1/1", "1.00.12", "1.00.00", True),
        ("1/1", "1.00.12", "2.01.00", False),  # one colour piece: a colour goes to the whole lamp
        ("1/1", "1.00.11", "1.00.00", False),
        ("2/1", "1.00.11", "1.00.00", True),
    ):
        model = resolve_for(bars, protocol=protocol, firmware=firmware, hardware=hardware)
        if refused:
            with pytest.raises(ValueError, match="chosen sections"):
                frames(model, Colour((1, 1, 1)))
        else:
            assert frames(model, Colour((1, 1, 1)))
    for lamp, kwargs, refused in (
        ("H1A42", {"lights": 1}, False),
        ("H1A42", {"lights": 12}, True),
        ("H1A42", {}, False),
        ("H1A43", {}, False),
        ("H1AB2", {}, False),
        ("H612A", {}, False),
        ("H61E5", {}, False),
        ("H61F5", {}, False),
        ("H7020", {}, False),
        ("H7029", {}, False),
        ("H705A", {}, False),
        ("H705F", {}, False),
        ("H1AB2", {"lights": 50}, True),
        ("H612A", {"lights": 2}, False),
        ("H612A", {"lights": 4}, True),
        ("H6127", {"protocol": "1/1", "firmware": "1.03.00"}, False),
        ("H6127", {"protocol": "1/1", "firmware": "1.03.01"}, True),
        ("H6125", {"protocol": "1/1", "firmware": "1.03.00"}, True),
        ("H6181", {}, False),
    ):
        model = resolve_for(registry.MODELS[lamp], **kwargs)
        if refused:
            with pytest.raises(ValueError, match="chosen sections"):
                frames(model, Colour((1, 1, 1)))
        else:
            assert frames(model, Colour((1, 1, 1)))
    with pytest.raises(ValueError, match="chosen sections"):
        frames(resolve_for(HRGBIC, protocol="10/1"), Colour((1, 1, 1)))


def test_h60a6_ring_calibration_follows_part_colour() -> None:
    assert not resolve_for(registry.MODELS["H60A6"], protocol="1/1").actions
    model = resolve_for(registry.MODELS["H60A6"], protocol="1/2")
    steps = {action.name: [frame[1:4].hex() for frame in action.frames()] for action in model.actions}
    assert steps == {
        "begin_ring_calibration": ["420100"],
        "turn_ring_left": ["420202"],
        "turn_ring_right": ["420201"],
        "finish_ring_calibration": ["42ff00", "420000"],
        "cancel_ring_calibration": ["420000"],
    }


def test_paint_maps_the_centre_and_each_ring() -> None:
    model = resolve_for(registry.MODELS["H60A6"], protocol="1/1")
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
    dimmed = frames(model, compile_content(model, {**content, "background_brightness": 1}).intent)
    assert next(word_indexed_uploads(dimmed))[1][3:9] == bytes.fromhex("58 20 ffffff 01")
    with pytest.raises(EffectError, match="background_brightness"):
        compile_content(model, {**content, "background_brightness": 0})
    with pytest.raises(EffectError, match="133 lights"):
        compile_content(model, {**content, "segments": segments[:-1]})
    with pytest.raises(EffectError, match="only from code 800"):
        compile_content(model, content, diy_code=254)


@pytest.mark.parametrize("sku", ["H6102", "H6127"])
@pytest.mark.parametrize(
    ("protocol", "firmware", "multi", "prefix"),
    [
        ("1/1", "1.01.19", False, 0xA1),
        ("1/1", "1.01.20", True, 0xA1),
        ("1/1", "1.03.01", True, 0xA1),
        ("10/1", "1.03.00", True, 0xA1),
        ("10/1", "1.03.01", True, 0xA3),
    ],
)
def test_strip_palette_admission_and_transfer_are_independent(
    sku: str, protocol: str, prefix: int, firmware: str, multi: bool
) -> None:
    if (sku, protocol) == ("H6127", "10/1"):
        prefix = 0xA3
    model = resolve_for(registry.MODELS[sku], protocol=protocol, firmware=firmware, hardware="1.00.01")
    for family in STRIP_PALETTE.families:
        for style in family.substyles:
            selection = {"family": family.code, "style": style.code}
            for combined in (False, True):
                content = _saved_palette(combined)
                if combined:
                    content["effects"] = [selection, selection]
                else:
                    content.update(selection)
                if (firmware < "1.03.01" and family.code in {8, 9, 10}) or (
                    combined and not (multi and family.code in {0, 1, 2, 3, 8, 9})
                ):
                    with pytest.raises(EffectError):
                        compile_content(model, content, diy_code=24)
                    continue
                wire = frames(model, compile_content(model, content, diy_code=24).intent)
                assert len(wire) > 1 and all(packet[0] == prefix for packet in wire[:-1])
                assert wire[-1][:5] == bytes.fromhex("33050a1800")
                assert all(len(packet) == 20 and xor_checksum(packet[:-1]) == packet[-1] for packet in wire)


@pytest.mark.parametrize(
    ("sku", "firmware", "limit"),
    [("H6102", "1.01.19", 4), ("H6102", "1.01.20", 8), ("H6127", "1.01.19", 8), ("H6127", "1.01.20", 8)],
)
def test_strip_palette_colour_limit(sku: str, firmware: str, limit: int) -> None:
    model = resolve_for(registry.MODELS[sku], protocol="1/1", firmware=firmware, hardware="1.00.01")
    content = _saved_palette(False)
    content["palette"] = [[1, 2, 3]] * limit
    compile_content(model, content, diy_code=24)
    content["palette"] = [[1, 2, 3]] * (limit + 1)
    with pytest.raises(EffectError):
        compile_content(model, content, diy_code=24)


@pytest.mark.parametrize(
    ("sku", "firmware", "styles"),
    [("H6102", "1.01.19", (8, 6, 7)), ("H6127", "1.01.19", (8, 6, 7)), ("H6127", "1.01.20", (8, 6, 7))],
)
def test_strip_music_palette_styles(sku: str, firmware: str, styles: tuple[int, ...]) -> None:
    model = resolve_for(registry.MODELS[sku], protocol="1/1", firmware=firmware, hardware="1.00.01")
    assert model.palette is not None
    music = next(family for family in model.palette.families if family.key == "music")
    assert tuple(style.code for style in music.substyles) == styles


@pytest.mark.parametrize(
    "sku",
    "H6102 H6117 H6125 H612A H6127 H6144 H6199 H617A H617C H617E H617F H618A H619A H61E5 H61F5 H1A42 H1A43".split(),
)
def test_strip_palettes_list_music_last_and_start_chase_fast_in_red_green_and_blue(sku: str) -> None:
    product = registry.MODELS[sku]
    model = resolve_for(product, product.protocols[0], firmware="1.06.00", hardware="1.00.03")
    assert model.palette is not None
    assert [family.code for family in model.palette.families] == [0, 1, 2, 3, 8, 9, 10, 4]
    chase = model.palette.families[-2]
    assert (chase.speed_default, chase.colours_default) == (100, ((255, 0, 0), (0, 255, 0), (0, 0, 255)))


@pytest.mark.parametrize("protocol", ["1/1", "1/2", "2/1", "2/2", "3/1"])
def test_h6117_palette_mix_from_1_02_03_does_not_gate_eight_colours(protocol: str) -> None:
    base = registry.MODELS["H6117"]
    old = resolve_for(base, protocol=protocol, firmware="1.02.02", hardware="1.00.01")
    mix = resolve_for(base, protocol=protocol, firmware="1.02.03", hardware="1.00.01")
    shared = resolve_for(base, protocol=protocol, firmware="1.02.02", hardware="1.00.02")
    compile_content(old, {**_saved_palette(False), "palette": [[1, 2, 3]] * 8}, diy_code=24)
    with pytest.raises(EffectError):
        compile_content(old, _saved_palette(True), diy_code=24)
    compile_content(mix, _saved_palette(True), diy_code=24)
    stream = {**_saved_palette(False), "family": 8, "style": 9}
    with pytest.raises(EffectError):
        compile_content(mix, stream, diy_code=24)
    compile_content(shared, stream, diy_code=24)
    compile_content(shared, _saved_palette(True), diy_code=24)


def _saved_palette(combined: bool) -> dict[str, object]:
    content: dict[str, object] = {"kind": "palette", "speed": 50, "palette": [[1, 2, 3], [4, 5, 6]]}
    if combined:
        content.update(kind="palette_combined", effects=[{"family": 0, "style": 0}, {"family": 1, "style": 0}])
    else:
        content.update(family=0, style=0)
    return content


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware", "hardware", "uploads"),
    [
        ("H6102", "1/1", "1.07.00", "1.00.02", 7),
        ("H6117", "1/1", "1.07.00", "1.00.02", 7),
        ("H6125", "1/1", "1.07.00", "1.00.03", 7),
        ("H612A", "2/1", "1.00.00", "3.01.00", 7),
        ("H6144", "1/1", "1.07.00", "1.00.01", 7),
        ("H6127", "1/1", "1.07.00", "1.00.02", 7),
        ("H617A", "10/1", "1.00.00", "1.00.01", 7),
        ("H617C", "10/1", "1.00.00", "1.00.01", 7),
        ("H617E", "10/1", "1.00.00", "1.00.01", 7),
        ("H617F", "10/1", "1.00.00", "1.00.01", 7),
        ("H618A", "2/1", "1.00.00", "1.00.01", 7),
        ("H619A", "2/1", "1.00.00", "1.00.01", 7),
        ("H1A42", "1/1", "1.00.00", "1.00.00", 12),
        ("H1A43", "1/1", "1.00.00", "1.00.00", 12),
        ("H1AB2", "1/1", "1.00.00", "1.00.00", 12),
        ("H6138", "10/1", "2.04.00", "2.01.00", 2),
        ("H6139", "10/1", "2.04.00", "2.01.00", 2),
        ("H613B", "10/1", "2.04.00", "2.01.00", 2),
        ("H613C", "10/1", "2.04.00", "2.01.00", 2),
        ("H613D", "10/1", "2.04.00", "2.01.00", 2),
        ("H613E", "10/1", "2.04.00", "2.01.00", 2),
        ("H6159", "2/1", "2.04.00", "2.01.00", 2),
        ("H6179", "10/1", "2.04.00", "2.01.00", 2),
        ("H6181", "10/1", "2.04.00", "2.01.00", 2),
        ("H6182", "2/1", "2.04.00", "2.01.00", 2),
        ("H6195", "2/1", "2.04.00", "2.01.00", 2),
    ],
)
def test_preset_sensitivity_skips_upload(sku: str, protocol: str, firmware: str, hardware: str, uploads: int) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=protocol, firmware=firmware, hardware=hardware)
    assert model.music and model.music_spec and model.music_spec.start
    selector = model.music_spec.start
    presets = [mode for mode in model.music.modes if mode.preset is not None]
    assert len(presets) == uploads
    for mode in presets:
        only = MusicIntent(mode.slug, 37, sensitivity_only=True)
        start = frames(model, MusicIntent(mode.slug, 37))[-1]
        assert start[:4] == bytes((0x33, 0x05, selector(mode.code, 37, calm=False, colour=None)[2], mode.code))
        assert frames(model, only) == [start]


def test_h1ab2_day_and_night_speed() -> None:
    model = resolve_for(registry.MODELS["H1AB2"])
    assert model.music
    mode = model.music.mode("day_and_night")
    assert mode and mode.preset
    assert mode.preset.settings["speed"] == 50
    assert (mode.parameters["speed"].minimum, mode.parameters["speed"].maximum) == (1, 100)
    body = b"".join(packet[2:-1] for packet in frames(model, MusicIntent(mode.slug))[:-1])
    assert bytes((cast(int, mode.preset.settings["piece_count"]), 50, 0)) in body


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware"),
    [
        ("H6072", "1/1", "1.03.00"),
        ("H6072", "2/1", "2.02.00"),
        ("H6076", "1/1", "1.02.00"),
        ("H6076", "2/1", "1.02.00"),
    ],
)
def test_floor_lamp_preset_sensitivity_skips_upload(sku: str, protocol: str, firmware: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=protocol, firmware=firmware)
    assert model.music
    for slug in ("skittles", "torch", "candy_crush", "fusion", "shiny", "separation"):
        full = MusicIntent(slug, 37)
        packets = frames(model, full)
        assert len(packets) > 1
        assert packets[-1][:3] == bytes.fromhex("33 05 0f")
        assert frames(model, replace(full, sensitivity_only=True)) == [packets[-1]]


@pytest.mark.parametrize(("sku", "protocol"), [("H6046", "1/1"), ("H6053", "1/1"), ("H6053", "2/1")])
def test_bar_preset_sensitivity_skips_upload(sku: str, protocol: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=protocol, firmware="1.08.00")
    for slug in ("beat", "torch", "rainbow_ring", "glitter"):
        full = MusicIntent(slug, 37)
        packets = frames(model, full)
        assert frames(model, replace(full, sensitivity_only=True)) == [packets[-1]]


@pytest.mark.parametrize("sku", ["H6097", "H6099"])
def test_tv_backlight_sensitivity_skips_upload(sku: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol="1/1", firmware="1.00.11")
    for slug in ("energetic", "separation", "fountain", "shiny"):
        full = MusicIntent(slug, 37)
        packets = frames(model, full)
        assert frames(model, replace(full, sensitivity_only=True)) == [packets[-1]]


@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
def test_h6072_below_1_00_11_whole_white_and_rgb_masks(protocol: str) -> None:
    model = resolve_for(registry.MODELS["H6072"], protocol=protocol, firmware="1.00.10", hardware="1.00.01")
    assert frames(model, Colour((1, 2, 3)))[0][11:13] == b"\x00\xff"
    assert frames(model, SegmentColour((((1,), (1, 2, 3)),)))[0][11:13] == b"\x00\x01"
    assert frames(model, ColourTemp(4000))[0][11:13] == b"\xff\x00"


@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
@pytest.mark.parametrize("firmware", ["1.00.10", "1.00.11"])
def test_h6072_mode_query_is_independent_of_section_levels(protocol: str, firmware: str) -> None:
    model = resolve_for(registry.MODELS["H6072"], protocol=protocol, firmware=firmware, hardware="1.00.01")
    assert frames(model, Query(Read.COLOUR_MODE))[0][:3] == bytes.fromhex("aa 05 01")


@pytest.mark.parametrize(
    ("firmware", "hardware", "layers"),
    [("1.01.00", "1.00.01", True), ("1.00.17", "1.00.01", False), ("1.01.01", "1.00.00", False)],
)
def test_h6072_offers_layers_with_section_levels_from_firmware_1_01_00(
    firmware: str, hardware: str, layers: bool
) -> None:
    model = resolve_for(registry.MODELS["H6072"], protocol="1/1", firmware=firmware, hardware=hardware)
    assert (EffectKind.LAYERED in model.effects) == layers


@pytest.mark.parametrize("sku", ["H1AB2", "H612A", "H61E5", "H61F5", "H6072", "H6076"])
def test_strip_editor_requires_a_confirmed_slot(sku: str) -> None:
    base = registry.MODELS[sku]
    for pair in protocol_ids(base):
        model = resolve_for(base, protocol=str(pair), firmware="1.06.00", hardware="1.00.03")
        assert model.lights
        paint = {
            "kind": "painted",
            "background": [0, 0, 0],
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
        ("H6179", "1/1", 0xA1),
        ("H6182", None, 0xA1),
        ("H6182", "2/1", 0xA3),
        ("H6046", "1/1", 0xA3),
        ("H6046", "2/1", 0xA3),
    ],
)
def test_rgb_palette_controller_and_saved_slot(sku, protocol, transport) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=protocol, firmware="1.03.00", hardware="1.00.03")
    for combined in (False, True):
        content = _saved_palette(combined)
        with pytest.raises(EffectError, match="DIY destination"):
            compile_content(model, content)
        sent = frames(model, compile_content(model, content, diy_code=17).intent)
        assert sent[0][0] == transport
        assert sent[-1][:5] == bytes.fromhex("33050a1100")


@pytest.mark.parametrize(
    ("sku", "firmware", "hardware"),
    [
        ("H6102", "1.04.00", "1.00.04"),
        ("H6125", "1.03.01", "1.00.04"),
        ("H6127", "1.04.00", "1.00.04"),
        ("H6117", "1.06.00", "1.00.02"),
    ],
)
def test_name_chosen_controller_keeps_the_device_page_palettes(sku: str, firmware: str, hardware: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=None, firmware=firmware, hardware=hardware)
    assert not model.music
    for combined in (False, True):
        sent = frames(model, compile_content(model, _saved_palette(combined), diy_code=17).intent)
        assert sent[0][0] == 0xA1
        assert sent[-1][:5] == bytes.fromhex("33050a1100")


def test_h607c_sketch_is_not_a_saved_palette() -> None:
    model = resolve_for(registry.MODELS["H607C"], protocol="1/1")
    content = {
        "kind": "painted",
        "background": [0, 0, 0],
        "effect": "clockwise",
        "speed": 50,
        "brightness": 80,
        "segments": [[255, 0, 0]] * 144,
    }
    assert frames(model, compile_content(model, content).intent)[-1][:5] == bytes.fromhex("33050a2003")
    with pytest.raises(EffectError, match="only from code 800"):
        compile_content(model, content, diy_code=37)


@pytest.mark.parametrize("pact", [1, 2])
@pytest.mark.parametrize(("firmware", "prefix"), [("1.03.00", 37), ("1.03.01", 0xFE)])
@pytest.mark.parametrize("combined", [False, True])
def test_h6102_saved_palette_prefix_changes_at_remap(pact: int, firmware: str, prefix: int, combined: bool) -> None:
    model = resolve_for(registry.MODELS["H6102"], protocol=f"1/{pact}", firmware=firmware, hardware="1.00.03")
    sent = frames(model, compile_content(model, _saved_palette(combined), diy_code=37).intent)
    assert sent[1].startswith(bytes((0xA1, 2, 1, prefix)))
    assert sent[-1].startswith(bytes.fromhex("33 05 0a 25 00"))


@pytest.mark.parametrize("protocol", ["1/1", "1/2"])
@pytest.mark.parametrize("combined", [False, True])
def test_h6195_counted_upload_palette_keeps_destination_for_activation(protocol: str, combined: bool) -> None:
    model = resolve_for(registry.MODELS["H6195"], protocol=protocol, firmware="1.07.01", hardware="1.00.01")
    sent = frames(model, compile_content(model, _saved_palette(combined), diy_code=37).intent)
    assert sent[1].startswith(bytes.fromhex("a1 02 01 fe"))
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
    model = resolve_for(registry.MODELS[sku], protocol=f"{protocol}/1", firmware=firmware, hardware="1.00.03")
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
    below_1_03_01 = resolve_for(model, protocol="1/1", firmware="1.03.00", hardware="1.00.03")
    remapped = resolve_for(model, protocol="1/1", firmware="1.03.01", hardware="1.00.03")
    for lamp, bounds in ((below_1_03_01, (2700, 6500)), (remapped, (2000, 9000))):
        kelvin = lamp.commands.kelvin
        assert kelvin is not None and kelvin.display_bounds == bounds
        assert (kelvin(1000)[0], kelvin(10000)[0]) == bounds


def test_h6127_protocol_10_3_blends_on_the_gradual_register() -> None:
    model = resolve_for(registry.MODELS["H6127"], protocol="10/3", firmware="2.04.00", hardware="2.01.00")
    assert Read.GRADUAL in model.setting_reads
    assert frames(model, Query(Read.GRADUAL))[0][:2] == bytes.fromhex("aa a3")
    for value in (0, 1):
        assert frames(model, SetRegister(Register.GRADUAL, value))[0][:3] == bytes((0x33, 0xA3, value))


@pytest.mark.parametrize(
    "model",
    [
        resolve_for(registry.MODELS["H619A"], protocol="2/1"),
        resolve_for(registry.MODELS["H617A"], protocol="10/1", firmware="3.02.24", hardware="3.01.01"),
        resolve_for(registry.MODELS["H6199"], protocol="2/1", firmware="1.10.04", hardware="3.02.01"),
        resolve_for(registry.MODELS["H6072"], protocol="2/1", firmware="1.06.10", hardware="1.00.05"),
        resolve_for(registry.MODELS["H6127"], protocol="1/2", firmware="1.03.01", hardware="1.00.03"),
        resolve_for(registry.MODELS["H6127"], protocol="1/1", firmware="1.04.00", hardware="1.00.02"),
        resolve_for(registry.MODELS["H6127"], protocol="10/3", firmware="2.04.00", hardware="2.01.00"),
    ],
)
def test_authored_layers_use_their_own_default_destination(model: Resolved) -> None:
    content = {"kind": "layered", "layers": [preset_layer_content(BLANK_LAYER)]}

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
    model = resolve_for(registry.MODELS["H1AB2"], lights=40)
    effect = compile_content(model, layered_template(model, preset), draft=True)
    saved = compile_content(model, layered_template(model, preset))
    assert saved.mode == ("scene", 504 if preset == 16 else 508)
    packets = frames(model, effect.intent)
    assert effect.mode == mode
    assert packets[-1][:5] == bytes.fromhex(selector)
    assert packets[0][4:6] == bytes.fromhex("0205")
    body = b"".join(packet[2:-1] for packet in packets[:-1])[4:]
    quantities = (8, 8, 8, 1, 1) if preset == 16 else (1,) * 5
    for area, flags, quantity in zip(range(0x20, 0x2A, 2), movement, quantities, strict=True):
        record, body = body[1 : body[0] + 1], body[body[0] + 1 :]
        assert record[:4] == bytes((area, 0, 0, quantity))
        assert (record[-4:-1] if preset == 16 else record[-7:-4]) == bytes((flags, 0, 252))


@pytest.mark.parametrize("slots", [3, 4])
def test_combined_segment_page_requires_four_wire_slots(slots: int) -> None:
    model = resolve_for(registry.MODELS["H6076"], protocol="2/1", firmware="1.02.00", hardware="1.00.00")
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
            for m in model.variants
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
    ("firmware", "hardware", "pair", "levels", "paint"),
    [
        ("1.05.99", "1.00.01", ProtocolId(2, 1), False, True),
        ("1.06.00", "1.00.00", ProtocolId(2, 1), False, True),
        ("1.06.00", "1.00.01", ProtocolId(2, 1), True, True),
        ("1.04.00", "2.01.00", ProtocolId(1, 1), True, True),
        ("0.00.00", "2.01.00", ProtocolId(2, 1), False, True),
        ("1.06.00", "0.00.00", ProtocolId(2, 1), False, True),
    ],
)
def test_h6144_section_layout_follows_versions_not_protocol(firmware, hardware, pair, levels, paint) -> None:
    model = resolve_for(registry.MODELS["H6144"], protocol=str(pair), firmware=firmware, hardware=hardware)
    assert (Capability.SEGMENT_BRIGHTNESS in model.capabilities) is levels
    assert model.status.page_size == (3 if levels else 4)
    assert (model.status.queries.segments is standard_queries.colour_segments) is not levels
    assert (model.paint is not None) is paint


def test_h6144_colour_brightness_and_music_gates() -> None:
    model = registry.MODELS["H6144"]
    below_1_04_00 = resolve_for(model, protocol="1/1", firmware="1.03.99", hardware="1.00.01")
    below_1_06_00 = resolve_for(model, protocol="1/1", firmware="1.05.99", hardware="1.00.01")
    current = resolve_for(model, protocol="1/1", firmware="1.08.06", hardware="1.00.01")
    bk = resolve_for(model, protocol="2/1", firmware="2.04.00", hardware="2.01.00")
    assert all(m.lights == 50 and m.segments == 15 for m in model.variants)
    assert (
        below_1_06_00.status.queries.segments is standard_queries.colour_segments
        and below_1_06_00.status.page_size == 4
    )
    assert Capability.SEGMENT_BRIGHTNESS not in below_1_06_00.capabilities
    assert current.status.queries.segments is not standard_queries.colour_segments and current.status.page_size == 3
    assert Capability.SEGMENT_BRIGHTNESS in current.capabilities
    assert frames(current, Brightness(50)) == [frame(0x33, 4, 136)]
    assert frames(bk, Brightness(50)) == [frame(0x33, 4, 50)]
    assert frames(current, MusicIntent("energetic", sensitivity=50)) == [frame(0x33, 5, 0x11, 16, 50)]
    assert frames(current, MusicIntent("rhythm", sensitivity=50, calm=True)) == [frame(0x33, 5, 0x11, 17, 50, 1, 0)]
    assert frames(current, MusicIntent("spectrum", sensitivity=50, colour=(17, 34, 51))) == [
        frame(0x33, 5, 0x11, 18, 50, 1, 17, 34, 51)
    ]
    assert frames(bk, MusicIntent("energetic", sensitivity=50)) == [frame(0x33, 5, 0x13, 5, 50, 0, 0)]
    assert below_1_04_00.scenes is not None and not below_1_04_00.scenes.uploads
    assert below_1_06_00.scenes is not None and below_1_06_00.scenes.uploads
    assert current.scenes is not None and current.scenes.uploads and current.scenes.scene_formats == frozenset({0, 1})
    code_two = resolve_for(model, protocol="1/2", firmware="1.03.99", hardware="1.00.00")
    telink_music = resolve_for(model, protocol="1/1", firmware="1.07.00", hardware="1.00.00")
    bk_below_1_04_00 = resolve_for(model, protocol="2/1", firmware="1.03.99", hardware="2.01.00")
    bk_no_firmware = resolve_for(model, protocol="2/1", hardware="2.01.00")
    assert code_two.scenes is not None and code_two.scenes.uploads
    assert code_two.scenes.selector_codes == frozenset()
    assert [preset.preset_id for preset in code_two.layered_presets] == list(range(20, 33))
    assert not below_1_04_00.layered_presets
    assert below_1_04_00.scenes is not None and below_1_04_00.scenes.selector_codes == RGBIC_LOCAL_SCENES
    assert bk_below_1_04_00.scenes is not None and bk_below_1_04_00.scenes.selects_every_scene
    assert bk_below_1_04_00.scenes.selector_codes == frozenset()
    assert bk_below_1_04_00.layered_presets == code_two.layered_presets
    assert bk_no_firmware.scenes is not None and bk_no_firmware.scenes.uploads
    assert not bk_no_firmware.layered_presets
    assert all(model.music and model.music.has_preset("separation") for model in (telink_music, current, bk))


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
    for model in MODELS:
        sku = model.sku
        assert registry.discovery_model_from_ble_name(f"Kitchen_{sku}_Lamp") is None
        assert registry.discovery_model_from_ble_name(f"ihoment_{sku}_1234") == sku


@pytest.mark.parametrize("name", ["H6102_EEFF", "GVH_H6102_EEFF", "GV6102"])
def test_names_without_a_brand_prefix_still_identify_a_configured_model(name: str) -> None:
    assert registry.model_from_ble_name(name) == "H6102"
    assert registry.discovery_model_from_ble_name(name) is None


@pytest.mark.parametrize(("name", "sku"), [("GVR6102_EEFF", "R6102"), ("GVR6102EEFF", "R6102"), ("GVR6102", None)])
def test_gvr_names_carry_the_sku_after_the_prefix(name: str, sku: str | None) -> None:
    assert discovery_sku(name) == sku
    assert registry.discovery_model_from_ble_name(name) is None


@pytest.mark.parametrize(
    ("name", "manufacturer_data", "outcome"),
    [
        ("", {}, "not_supported"),
        ("H6102_EEFF", {}, "not_supported"),
        ("GVH_H6102_EEFF", {}, "not_supported"),
        ("GVH6102EEFF", {}, "not_supported"),
        ("GVH60A1EEFF", {}, "missing_protocol_id"),
        ("GVH60A1EEFF", {0x8800: b"\xec\x00\x00\x01"}, "missing_protocol_id"),
        ("GVH60A1EEF", {0x8801: b"\xec\x00\x01\x01"}, "not_supported"),
        ("GVH60A1_", {}, "not_supported"),
        ("GVH60A1_EE_FF", {}, "not_supported"),
        ("GVH60A1_EEFF", {}, "missing_protocol_id"),
        ("GV6102", {}, "not_supported"),
        ("GV6102_EE", {}, "not_supported"),
        ("Govee_H6102", {}, "not_supported"),
        ("Govee_H6102_EE_FF", {}, "not_supported"),
        ("ihoment_H6102_EEFF", {}, "H6102"),
        ("Govee_H6102_EEFF", {}, "H6102"),
        ("Minger_H6102_EEFF", {}, "H6102"),
        ("GBK_H6102_EEFF", {0x8801: b"\xec\x00\x01\x01"}, "H6102"),
        ("GVH6102_EEFF", {}, "H6102"),
        ("GV6102_EEF", {}, "H6102"),
        ("GV6102EEFF", {}, "H6102"),
        ("GVH6102EEFF", {0x8801: b"\xec\x00\x01\x01"}, "not_supported"),
        ("GVH6006_EEFF", {}, "missing_protocol_id"),
        ("GVH6006_EEFF", {0x8801: b"\xec\x00\x01\x01"}, "H6006"),
        ("GVH60A1_EEFF", {0x8801: b"\xec\x00\x01\x01"}, "H60A1"),
        ("GVH60A1EEFF", {0x8801: b"\xec\x00\x01\x01"}, "H60A1"),
    ],
)
async def test_bluetooth_advertisement_admission(hass, enable_bluetooth, name, manufacturer_data, outcome) -> None:
    info = BluetoothServiceInfo(name, "AA:BB:CC:DD:EE:01", -60, manufacturer_data, {}, [], "local")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    if not outcome.startswith("H"):
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == outcome
    else:
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "bluetooth_confirm"
        assert result["description_placeholders"] == {"model": outcome}


@pytest.mark.parametrize("sku", ["H613B", "H613C", "H613D", "H613E"])
@pytest.mark.parametrize("name_format", ["GBK_{}_EEFF", "ihoment_{}_EEFF", "GV{}EEFF"])
async def test_whole_strip_discovery_requires_a_supported_controller(hass, enable_bluetooth, sku, name_format) -> None:
    address = "AA:BB:CC:DD:EE:01"
    name = name_format.format(sku)
    for manufacturer in ({}, {0x8801: b"\xec\x00\x02\x01"}, {0x8801: b"\xec\x00\x0a\x03"}):
        info = BluetoothServiceInfo(name, address, -60, manufacturer, {}, [], "local")
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == ("unsupported_protocol_id" if manufacturer else "missing_protocol_id")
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
        reason = "missing_protocol_id" if pair is None else "unsupported_protocol_id"
        assert result["type"] is FlowResultType.ABORT and result["reason"] == reason


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_model_is_consistent(model: Product) -> None:
    assert check(model) == []
    for resolved in model.variants:
        if resolved.music:
            for mode in resolved.music.modes:
                assert isinstance(mode.code, IntEnum), f"{mode.slug}: select the schema's named music code"


@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
def test_string_light_templates_start_with_their_own_numbers(protocol: str) -> None:
    current = resolve_for(registry.MODELS["H70C2"], protocol=protocol)
    starts = {}
    for preset in current.layered_presets:
        content = layered_template(current, preset.preset_id)
        starts[preset.preset_id] = frames(current, compile_content(current, content, diy_code=7).intent)[-1]
    assert starts == {
        preset_id: frame(0x33, 5, 4, *number.to_bytes(2, "little"))
        for preset_id, number in zip(range(21, 28), range(501, 508), strict=True)
    }


LAYER_TEMPLATES_20_TO_32 = [
    *(("H612A", protocol) for protocol in ("1/1", "1/2", "2/1")),
    *((sku, "10/1") for sku in ("H617A", "H617C", "H617E", "H617F")),
    *(("H618A", protocol) for protocol in ("2/1", "3/1")),
    ("H619A", "2/1"),
]


@pytest.mark.parametrize(("sku", "protocol"), LAYER_TEMPLATES_20_TO_32)
def test_layer_templates_start_their_scene_and_another_while_edited(sku: str, protocol: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=protocol)
    assert [preset.preset_id for preset in model.layered_presets] == list(range(20, 33))
    uploads, applied, editing = set(), [], set()
    for preset in model.layered_presets:
        content = layered_template(model, preset.preset_id)
        draft = frames(model, compile_content(model, content, draft=True).intent)
        final = frames(model, compile_content(model, content).intent)
        assert draft[:-1] == final[:-1]
        applied.append(int.from_bytes(final[-1][3:5], "little"))
        editing.add(int.from_bytes(draft[-1][3:5], "little"))
        uploads.add(b"".join(final[:-1]))
    assert applied == [501, 501, 502, 503, 503, 504, 504, 505, 506, 506, 506, 507, 507]
    assert editing == {2002}
    assert len(uploads) == len(model.layered_presets)


@pytest.mark.parametrize(("sku", "protocol"), LAYER_TEMPLATES_20_TO_32)
@pytest.mark.parametrize(
    ("hardware", "layer_wait", "scene_wait", "music_wait"),
    [("1.00.03", 0.12, 0.12, 0.3), ("2.01.05", 0.0, 0.12, 0.0), ("3.00.01", 0.0, 0.0, 0.0)],
)
def test_authored_layers_keep_their_brightness_algorithm_and_wait_as_templates_do(
    sku: str, protocol: str, hardware: str, layer_wait: float, scene_wait: float, music_wait: float
) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=protocol, firmware="1.06.00", hardware=hardware)
    preset = model.layered_presets[0]
    layers = [{**preset_layer_content(layer), "brightness_algorithm": 3} for layer in preset.layers]
    authored = compile_content(model, {"kind": "layered", "layers": layers}).intent
    applied = compile_content(model, {"kind": "layered", "preset_id": preset.preset_id, "layers": layers}).intent
    assert isinstance(authored, LayeredEffect) and isinstance(applied, LayeredEffect)
    assert {layer.layer_flags >> 4 for layer in authored.layers} == {3}
    assert {layer.layer_flags >> 4 for layer in applied.layers} == {3}
    assert before_write_interval(model, applied) == before_write_interval(model, authored) == layer_wait
    assert model.scenes is not None and model.music_spec is not None
    assert before_write_interval(model, Scene(next(iter(model.scenes.by_name)))) == scene_wait
    assert model.music_spec.before_write_interval == music_wait


# The identities of these strips that take section brightness: by protocol ID, and by version on protocol 1.
@pytest.mark.parametrize("sku", ["H6102", "H6117", "H6125", "H6127", "H6144"])
@pytest.mark.parametrize(("protocol", "firmware"), [("last listed", "1.07.00"), ("1/1", "1.06.00")])
@pytest.mark.parametrize("algorithm", [0, 1, 2])
def test_a_strip_s_authored_layers_keep_their_brightness_algorithm(
    sku: str, protocol: str, firmware: str, algorithm: int
) -> None:
    product = registry.MODELS[sku]
    pair = product.protocols[-1] if protocol == "last listed" else protocol
    model = resolve_for(product, protocol=pair, firmware=firmware, hardware="1.00.03")
    layers = [{**preset_layer_content(model.layered_presets[0].layers[0]), "brightness_algorithm": algorithm}]
    authored = compile_content(model, {"kind": "layered", "layers": layers}, diy_code=24).intent
    assert isinstance(authored, LayeredEffect)
    assert [layer.layer_flags >> 4 for layer in authored.layers] == [algorithm]


@pytest.mark.parametrize("sku", ["H61E5", "H61F5", "H1A42", "H1A43", "H1AB2"])
@pytest.mark.parametrize(("hardware", "wait"), [("1.00.03", 0.12), ("3.00.01", 0.0)])
def test_paint_and_layers_wait_before_each_packet_on_hardware_1x(sku: str, hardware: str, wait: float) -> None:
    model = resolve_for(registry.MODELS[sku], hardware=hardware, lights=36)
    paint = projection.catalogue(model)["painted"]
    painted = {
        "kind": "painted",
        **paint["defaults"],
        "background": paint["background"],
        "segments": [[1, 2, 3]] + [None] * (paint["count"] - 1),
    }
    layered = layered_template(model, model.layered_presets[0].preset_id)
    for content in (painted, layered):
        assert before_write_interval(model, compile_content(model, content, diy_code=24).intent) == wait


@pytest.mark.parametrize(("lights", "offered"), [(None, False), (0, True), (1, True)])
def test_layer_menu_needs_a_known_light_count(lights, offered) -> None:
    model = resolve_for(HRGBIC)
    presets = replace(
        model,
        declarations=(*tuple(d for d in model.declarations if d != model.layout), Specification.layout(lights=lights)),
    ).layered_presets
    assert bool(presets) is offered


@pytest.mark.parametrize("sku", ["H6102", "H6125", "H6127"])
@pytest.mark.parametrize(
    ("firmware", "hardware"),
    [
        ("1.04.00", "1.00.02"),
        ("1.05.99", "1.00.03"),
        ("1.06.00", "1.00.01"),
        ("1.06.00", "1.00.02"),
        ("1.06.00", "1.00.03"),
    ],
)
def test_strip_scene_format_from_1_06_00_and_hardware_1_00_03(sku: str, firmware: str, hardware: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol="1/1", firmware=firmware, hardware=hardware)
    assert frames(model, Scene("universe-a"))[-1].startswith(bytes.fromhex("330504c800"))
    if firmware < "1.06.00" or hardware < "1.00.03":
        with pytest.raises(ValueError, match="needs a scene format"):
            frames(model, Scene("universe-b"))
        return
    assert frames(model, Scene("universe-b"))[-1].startswith(bytes.fromhex("330504c309"))


@pytest.mark.parametrize("sku", ["H6102", "H6125", "H6127"])
def test_strip_catalogue_on_board_two(sku: str) -> None:
    base = registry.MODELS[sku]
    for protocol in protocol_ids(base) - {ProtocolId(1, 1)}:
        model = resolve_for(base, protocol=str(protocol), firmware="1.06.00", hardware="1.00.02")
        assert frames(model, Scene("universe-a"))[-1].startswith(bytes.fromhex("330504c800"))
        with pytest.raises(ValueError, match="needs a scene format"):
            frames(model, Scene("universe-b"))
        if sku == "H6127":
            assert layered_template(model, 20)["preset_id"] == 20


@pytest.mark.parametrize(
    ("protocol", "firmware", "hardware", "gradual", "sections"),
    [
        (None, "1.03.01", "1.00.03", 0x14, None),
        (None, "1.06.00", "1.00.02", 0x14, None),
        (None, "1.06.00", "1.00.03", 0x14, None),
        ("1/1", "1.06.00", "1.00.03", 0x14, 0xA5),
    ],
)
@pytest.mark.parametrize("sku", ["H6102", "H6125", "H6127"])
def test_missing_protocol_on_goods_types_17_and_18_skips_gradual_recovery(
    sku: str, protocol: str | None, firmware: str, hardware: str, gradual: int, sections: int | None
) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=protocol, firmware=firmware, hardware=hardware)
    assert frames(model, SetRegister(Register.GRADUAL, 1))[0][:3] == bytes([0x33, gradual, 1])
    assert any(step.read == Read.GRADUAL for step in model.recovery_settings) is (protocol is not None)
    if sections is not None:
        assert frames(model, Query(Read.SEGMENTS, 1))[0][1] == sections


@pytest.mark.parametrize(
    ("sku", "firmware", "hardware"),
    [
        ("H6102", "1.06.00", "1.00.03"),
        ("H6125", "1.06.00", "1.00.03"),
        ("H6127", "1.06.00", "1.00.03"),
        ("H6117", "1.06.00", "1.00.02"),
    ],
)
def test_missing_protocol_on_goods_types_17_to_19_reads_power_alone(sku: str, firmware: str, hardware: str) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=None, firmware=firmware, hardware=hardware)
    assert [step.read for step in model.status.connect] == [Read.POWER]
    assert [(step.read, step.clock) for step in model.status.polled] == [(Read.POWER, Clock.EVERY_POLL)]
    assert model.recovery_settings == ()
    refresh = model.status.power_refresh
    assert callable(refresh)
    assert refresh(True) == refresh(False) == (Read.COLOUR_MODE,)
    assert model.evidence(Capability.BRIGHTNESS) == ACK


@pytest.mark.parametrize(
    ("sku", "firmware", "hardware", "setting"),
    [("H6102", "1.02.00", "1.00.02", Register.CURRENT_LIMIT), ("H6125", "1.03.00", "1.00.03", Register.GRADUAL)],
)
def test_missing_protocol_before_1_03_01_reads_the_lamp_page_state(
    sku: str, firmware: str, hardware: str, setting: Register
) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=None, firmware=firmware, hardware=hardware)
    assert [step.read for step in model.status.connect] == [Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE]
    assert [step.read for step in model.recovery_settings] == [setting]
    assert model.evidence(Capability.BRIGHTNESS) != ACK
    assert model.evidence(Capability.SCENE) != ACK


@pytest.mark.parametrize(
    ("sku", "firmware", "hardware"),
    [
        ("H6102", "1.06.00", "1.00.03"),
        ("H6125", "1.06.00", "1.00.03"),
        ("H6127", "1.06.00", "1.00.03"),
        ("H6117", "1.06.00", "1.00.02"),
    ],
)
def test_missing_protocol_on_goods_types_17_to_19_trusts_effect_acknowledgements(
    sku: str, firmware: str, hardware: str
) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=None, firmware=firmware, hardware=hardware)
    assert model.evidence(Capability.SCENE) == ACK
    assert model.effects and all(model.evidence(kind) == ACK for kind in model.effects)
    assert model.music_spec is None or model.evidence(Capability.MUSIC) == ACK


@pytest.mark.parametrize(
    ("protocol", "firmware", "editors", "painted", "layered"),
    [
        ("10/3", "1.03.00", True, True, True),
        ("10/3", "1.03.01", True, True, True),
        (None, "1.03.00", True, False, False),
        (None, "1.03.01", False, False, False),
    ],
)
def test_h6125_editors_follow_the_controller(
    protocol: str | None, firmware: str, editors: bool, painted: bool, layered: bool
) -> None:
    model = resolve_for(registry.MODELS["H6125"], protocol=protocol, firmware=firmware, hardware="1.00.04")
    catalogue = projection.catalogue(model)
    assert bool(model.music) is editors
    assert catalogue["palette"]
    assert bool(catalogue["painted"]) is painted
    assert bool(catalogue["layered"]) is layered
    assert model.scenes is not None
    codes = {scene.code for scene in model.scenes.by_name.values() if model.scenes.accepts(scene)}
    assert codes.issubset({4, 5, 7, 8, 9, 10, 15, 16, 21, 22}) is (firmware == "1.03.00")


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware", "hardware", "editors", "painted", "layered"),
    [
        *(
            case
            for sku, sketch in (("H6102", False), ("H6127", True))
            for case in (
                (sku, "10/2", "1.03.00", "1.00.04", True, sketch, False),
                (sku, "10/2", "1.03.01", "1.00.04", True, True, True),
                (sku, None, "1.03.00", "1.00.04", True, sketch, False),
                (sku, None, "1.04.00", "1.00.04", False, sketch, False),
            )
        ),
        ("H6117", "2/1", "1.06.00", "1.00.01", True, False, False),
        ("H6117", "2/1", "1.06.00", "1.00.02", False, True, True),
        ("H6117", None, "1.06.00", "1.00.01", True, False, False),
        ("H6117", None, "1.06.00", "1.00.02", False, False, False),
    ],
)
def test_editors_follow_the_controller(
    sku: str, protocol: str | None, firmware: str, hardware: str, editors: bool, painted: bool, layered: bool
) -> None:
    model = resolve_for(registry.MODELS[sku], protocol=protocol, firmware=firmware, hardware=hardware)
    catalogue = projection.catalogue(model)
    assert bool(model.music) is editors
    assert catalogue["palette"]
    assert bool(catalogue["painted"]) is painted
    assert bool(catalogue["layered"]) is layered


def test_h6127_studio_offers_normal_variants_from_editor_gate() -> None:
    base = registry.MODELS["H6127"]
    assert (
        projection.catalogue(resolve_for(base, protocol="1/1", firmware="1.03.99", hardware="1.00.02"))["layered"]
        is None
    )
    current = resolve_for(base, protocol="1/1", firmware="1.04.00", hardware="1.00.02")
    templates = projection.catalogue(current)["layered"]["templates"]
    assert [item["id"] for item in templates] == [f"template:native-diy:{i}" for i in range(20, 33)]
    assert current.layered_presets[0].layers != current.layered_presets[1].layers


@pytest.mark.parametrize("protocol", ["1/1", "1/2", "2/1", "2/2", "3/1"])
@pytest.mark.parametrize(
    ("firmware", "hardware", "unversioned", "versioned"),
    [
        ("1.03.99", "1.00.02", True, True),
        ("1.04.00", "1.00.02", True, False),
        ("1.05.99", "1.00.02", True, False),
        ("1.06.00", "1.00.02", True, True),
        ("1.06.00", "1.00.01", False, False),
    ],
)
def test_h6117_layered_scene_format_gates(
    protocol: str, firmware: str, hardware: str, unversioned: bool, versioned: bool
) -> None:
    model = resolve_for(registry.MODELS["H6117"], protocol=protocol, firmware=firmware, hardware=hardware)
    assert model.scenes is not None
    for key, accepted in (("dracarys", unversioned), ("green reign", versioned)):
        if accepted:
            *upload, activate = frames(model, Scene(key))
            assert bool(upload) is (firmware != "1.03.99")
            assert activate == standard_commands.scene_selector(model.scenes.by_name[key].code)
        else:
            with pytest.raises(ValueError, match="needs a scene format"):
                frames(model, Scene(key))


@pytest.mark.parametrize("firmware", ["1.03.17", "1.03.18"])
@pytest.mark.parametrize("hardware", ["1.00.01", "1.00.02"])
def test_h6117_gradual_follows_colour_screen(firmware: str, hardware: str) -> None:
    strip = registry.MODELS["H6117"]
    for protocol in protocol_ids(strip):
        model = resolve_for(strip, protocol=str(protocol), firmware=firmware, hardware=hardware)
        enabled = firmware == "1.03.18" or hardware == "1.00.02"
        assert (Control.GRADUAL in model.controls) is enabled
        assert (Read.GRADUAL in model.setting_reads) is enabled
        assert any(step.read == Read.GRADUAL for step in model.recovery_settings) is (hardware == "1.00.02")
        if enabled:
            assert frames(model, Query(Read.GRADUAL))[0][:2] == bytes.fromhex("aa a3")
            assert frames(model, SetRegister(Register.GRADUAL, 1))[0][:3] == bytes.fromhex("33 a3 01")


@pytest.mark.parametrize("firmware", ["1.02.03", "1.10.00"])
@pytest.mark.parametrize("hardware", ["1.00.01", "1.00.02"])
def test_local_scene_roster_follows_hardware_screen_not_firmware(firmware: str, hardware: str) -> None:
    model = resolve_for(registry.MODELS["H6117"], protocol="1/1", firmware=firmware, hardware=hardware)
    assert model.scenes is not None
    if hardware == "1.00.02":
        assert model.scenes.uploads is (firmware == "1.10.00") and not model.scenes.selector_codes
        assert frames(model, Scene("green reign"))
        return
    old_codes = {0, 1, 4, 5, 7, 8, 9, 15}
    assert model.scenes.selector_codes == old_codes
    for key, scene in model.scenes.by_name.items():
        if scene.code in old_codes:
            written = frames(model, Scene(key))
            assert len(written) == 1
            assert written[0][:5] == bytes((0x33, 0x05, 0x04, scene.code, 0))
        elif scene.code in {10, 16, 21, 22}:
            with pytest.raises(ValueError, match="needs a scene format"):
                frames(model, Scene(key))


@pytest.mark.parametrize(
    ("sku", "firmware", "last"),
    [("H6102", "1.01.19", ()), ("H6102", "1.01.20", (15,)), ("H6127", "1.01.19", (15,)), ("H6127", "1.01.20", (15,))],
)
def test_first_controller_eighth_scene(sku: str, firmware: str, last: tuple[int, ...]) -> None:
    model = resolve_for(registry.MODELS[sku], protocol="1/1", firmware=firmware, hardware="1.00.02")
    assert model.scenes is not None
    assert model.scenes.selector_codes == {0, 1, 4, 5, 7, 8, 9, *last}


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_setup_options_cover_each_identity_but_studio_offers_only_resolved_modes(model: Product) -> None:
    categories: set[str] = set()
    for resolved in model.variants:
        categories.update(supported_categories(resolved))
        catalogue = projection.catalogue(resolved)
        for key, capability in (("music", Capability.MUSIC), ("video", Capability.VIDEO)):
            assert (catalogue[key] is not None) == (capability in resolved.capabilities)
    assert set(every_category(model)) == categories


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_every_declared_scene_mode_and_read_builds(model: Product) -> None:
    identity = [step.read for step in model.identity_reads]
    if model.connection.bulk_connect:
        identity.append(Read.BULK_STATUS)
    initial = [frames(model.variants[0], Query(read)) for read in identity]
    for resolved in model.variants:
        assert [frames(resolved, Query(read)) for read in identity] == initial
        if (axis := resolved.scenes) is not None and Capability.SCENE in resolved.capabilities:
            for key, scene in axis.by_name.items():
                if axis.accepts(scene):
                    direct = frames(resolved, Scene(key))
                    assert axis.by_selector(scene) == (len(direct) == 1)
                    compiled = compile_content(resolved, catalogue_content(resolved, scene))
                    assert frames(resolved, compiled.intent) == direct
        for mode in resolved.music.modes if resolved.music and Capability.MUSIC in resolved.capabilities else ():
            assert frames(resolved, MusicIntent(mode.slug))
        for video in resolved.video.modes if resolved.video and Capability.VIDEO in resolved.capabilities else ():
            if resolved.video is not None and (fresh := resolved.video.fresh):
                assert edit_video(resolved, VideoIntent(video.slug), fresh.first(video.source))[0]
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
                assert _needs_reading(resolved, register) or frames(resolved, SetRegister(register, value))
        for part in resolved.parts:
            for on in (False, True):
                mask = (
                    part_mask_bits(resolved.parts) & ~(int(not on) << part.enable)
                    if resolved.commands.writers.part_mask
                    else None
                )
                assert frames(resolved, PartPower(part.key, on, mask))
        if Control.LIGHT_COUNT in resolved.controls:
            installation = resolved.installation
            assert installation is not None
            for count in (installation.counts[0], installation.counts[-1]):
                assert frames(resolved, SetLightCount(count))
            assert (cancel_light_count(resolved) is None) is (installation.cancel is None)


@pytest.mark.parametrize(
    ("sku", "count", "expected"),
    [
        ("H61F5", 50, ["33 46 05 00 00 32"]),
        ("H61F5", 37, ["33 46 06 00 00 28", "33 46 00 00 00 00", "33 46 01 00 00 25", "33 46 04 00 00 00"]),
        ("H1A42", 12, ["33 5a 05 01 00 0c"]),
        ("H1A43", 3, ["33 5a 06 01 00 04", "33 5a 00 00 00 00", "33 5a 01 00 00 03", "33 5a 04 00 00 00"]),
        ("H1AB2", 30, ["33 5a 05 01 00 1e"]),
    ],
)
def test_cut_length_is_whole_metres_or_the_last_light_within_them(sku: str, count: int, expected: list[str]) -> None:
    resolved = resolve_for(registry.MODELS[sku])
    assert [written.hex(" ")[:17] for written in frames(resolved, SetLightCount(count))] == expected
    assert (cancel := cancel_light_count(resolved)) is not None and cancel[:3] == bytes.fromhex(expected[0][:5] + " 03")
    installation = resolved.installation
    assert installation is not None
    with pytest.raises(ValueError, match="light count must be one of 1 to"):
        frames(resolved, SetLightCount(installation.counts[-1] + 1))


def test_counted_layer_upload_starts_with_its_format_scene_code() -> None:
    model = resolve_for(registry.MODELS["H70C2"], protocol="1/1", firmware="1.00.14", hardware="1.00.00")
    content = {"kind": "layered", "layers": [preset_layer_content(BLANK_LAYER)]}
    compiled = compile_content(model, content)

    assert [frame.hex() for frame in frames(model, compiled.intent)] == [
        "a300010202011da00000010001ff000080141461",
        "a3ff01801402ff00000000ff00018000018000cb",
        "33050492010000000000000000000000000000a1",
    ]


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_whole_colour_mode_replies_are_readable(model: Product) -> None:
    for resolved in model.variants:
        if mode_colours(resolved) != {1} or Read.BULK_STATUS in resolved.reads:
            continue
        assert resolved.static_colour is not None
        if resolved.sku == "H6127" and resolved.static_colour.read is colour_from_mode_reply_not_mode_0b:
            for raw, kelvin in (("01 0f a0", 4000), ("01 ff ff", None), ("01 00 00", None)):
                data = bytes.fromhex(f"aa 05 0d {raw}").ljust(19, b"\0")
                reply = status.decode(resolved, data + bytes((xor_checksum(data),)))
                assert isinstance(reply, status.Reply) and reply.fields.get(("colour", 1)) == kelvin
            continue
        kelvin_body = (
            "ffffff01ffd5a1000000000000000000"
            if isinstance(resolved.static_colour.read, Flagged | FlaggedOrLowest)
            else "ffffff0fa0ffd5a10000000000000000"
        )
        cases = [("11223300000000000000000000000000", (17, 34, 51)), (kelvin_body, 4000)]
        if isinstance(resolved.static_colour.read, FlaggedOrLowest):
            cases.append(("ffffff01010203000000000000000000", resolved.static_colour.read.whites.low))
        for body, expected in cases:
            data = bytes.fromhex(f"aa050d{body}")
            reply = status.decode(resolved, data + bytes((xor_checksum(data),)))
            assert isinstance(reply, status.Reply) and reply.fields[("colour", 1)] == expected


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_schema_refuses_unlisted_queries_commands_uploads_and_replies(model: Product) -> None:
    resolved_all = model.variants
    representative = resolved_all[0]
    readable = frozenset().union(*(resolved.reads for resolved in resolved_all))
    own = {
        frame for m in resolved_all for read in m.reads for frame in frames(m, Query(read, group=read == Read.SEGMENTS))
    }
    for read in set(Read) - readable:
        for request in _requests().get(read, frozenset()) - own:  # one request can serve two reads
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [request], frozenset({Transfer.BYTE_INDEX}))

    if not any("hdr_contrast" in resolved.video_settings for resolved in resolved_all):
        with pytest.raises(RefusedFrameError):
            guard(model.schema, [CONTRAST.encode(1)], frozenset({Transfer.BYTE_INDEX}))

    if not any(VideoSetting.BLACK_BORDER in resolved.video_settings for resolved in resolved_all):
        for enabled in (False, True):
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [video_settings.black_border(enabled)], frozenset({Transfer.BYTE_INDEX}))

    if not any(
        resolved.video is not None and isinstance(resolved.video.white_balance, WhiteBalanceScale)
        for resolved in resolved_all
    ):
        with pytest.raises(RefusedFrameError):
            guard(
                model.schema,
                [standard_queries.query(DISPLAY_SETTING, setting="white_balance_position")],
                frozenset({Transfer.BYTE_INDEX}),
            )
        for position in (1, 50, 100):
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [video_settings.white_balance_position(position)], frozenset({Transfer.BYTE_INDEX}))

    _check_segment_query_bounds(model)

    # Alternate query domains (`gradual_14`, `colour_segments`) must also be refused when unused.
    used_query_domains = set(_used_query_domains(resolved_all))
    for domain in standard_queries.Query.Domain:
        if domain.name not in used_query_domains:
            raw = bytes([0xAA, int(domain), 1 if "segments" in domain.name else 0]) + bytes(16)
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [raw + bytes((xor_checksum(raw),))], frozenset({Transfer.BYTE_INDEX}))

    # Unlisted 0x33 command opcodes must be refused.
    used_ops = _used_command_ops(resolved_all)
    for opcode in (*(int(op) for op in standard_commands.Cmd.CommandOp), 0x41, 0x46):
        if opcode not in used_ops:
            raw = bytes([0x33, opcode]) + bytes(17)
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [raw + bytes((xor_checksum(raw),))], frozenset({Transfer.BYTE_INDEX}))

    # Unlisted A3 upload subtypes must be refused by UploadBody.
    used_subtypes = _used_upload_subtypes(resolved_all)
    root = schema_root(model.schema)
    for subtype in effect_bodies.EffectBodies.UploadSubtype:
        if int(subtype) not in used_subtypes:
            with pytest.raises((KaitaiStructError, EOFError, ValueError)):
                parse(root.UploadBody, bytes([0x01, 0x01, int(subtype)]) + bytes(15))

    # Non-DreamView models may accept an opaque diagnostic, never DreamView fields.
    if not any(m.dreamview is not None for m in resolved_all):
        for report in (0x40, 0x60):
            raw = bytes([0xEE, report, 1, 1]) + bytes(15)
            packet = raw + bytes((xor_checksum(raw),))
            if (reply := status.decode(representative, packet)) is not None:
                notify = parse(root.Notify, packet, representative.segments, representative.status.segment_group_size)
                assert getattr(notify.body.report, "name", None) == "diagnostic"
                assert reply == status.Reply((status.REPORT, report))
    used_reply_domains = _used_reply_domains(resolved_all)
    unsolicited = {
        ("H60A6", 0x05): status.Reply(("colour_mode", 0), {"mode": ("unknown", None)}),
        ("H7029", 0xA3): status.Reply(("gradual", 0)),
    }
    for code in (0x01, 0x04, 0x05, 0x06, 0x07, 0x14, 0x20, 0x21, 0x30, 0x31, 0x32, 0x40, 0x41, 0xA2, 0xA3, 0xA5):
        if code not in used_reply_domains:
            payload = bytes([0x03, 0x31, 0x00]) + bytes(14) if code == 0x07 else bytes([1]) + bytes(16)
            raw = bytes([0xAA, code]) + payload
            assert status.decode(representative, raw + bytes((xor_checksum(raw),))) == unsolicited.get(
                (model.sku, code)
            )


def test_only_hdmi_box_models_take_enclosure_writes() -> None:
    for model in MODELS:
        if not any("hdmi_box_light" in resolved.reads for resolved in model.variants):
            with pytest.raises(RefusedFrameError):
                guard(model.schema, [BOX.encode((True, 50, False, 1))], frozenset({Transfer.BYTE_INDEX}))


def _check_segment_query_bounds(model: Product) -> None:
    variants = [m for m in model.variants if Read.SEGMENTS in m.reads]
    for query_fn in {m.status.queries.segments for m in variants}:
        assert query_fn is not None
        matching = [m for m in variants if m.status.queries.segments is query_fn]
        max_pages = max(
            (
                (m.geometry.sections.max_sections if isinstance(m.geometry.sections, SectionLayout) else m.segments)
                + m.status.page_size
                - 1
            )
            // m.status.page_size
            for m in matching
        )
        if model.connection.sections_to_read != EVERY_SECTION:
            # Two signed output counts can exceed the editor's layout.
            guard(model.schema, [query_fn(max_pages + 1)], frozenset({Transfer.BYTE_INDEX}))
            size = matching[0].status.page_size
            max_pages = (2 * 127 + size - 1) // size
            guard(model.schema, [query_fn(max_pages)], frozenset({Transfer.BYTE_INDEX}))
        with pytest.raises(RefusedFrameError):
            guard(model.schema, [query_fn(max_pages + 1)], frozenset({Transfer.BYTE_INDEX}))


def _used_query_domains(resolved_all: tuple[Resolved, ...]) -> set[str]:
    by_code = {int(d): d.name for d in standard_queries.Query.Domain}
    domains: set[str] = set()
    for m in resolved_all:
        refresh = m.status.power_refresh
        reread = {*refresh(True), *refresh(False)} if callable(refresh) else set()
        queries = [(read, False) for read in m.reads] + [(read, True) for read in reread]
        for read, standalone in queries:
            query = Query(read, group=1 if read == Read.SEGMENTS else 0, standalone=standalone)
            frame = frames(m, query)[0]
            if frame[0] == QUERY_PREFIX and not (read == Read.LAMP_PRESETS and frame[1] not in by_code):
                domains.add(by_code[frame[1]])  # a lamp may number its preset list its own way
    return domains


def _used_reply_domains(resolved_all: tuple[Resolved, ...]) -> set[int]:
    codes = {int(d): d.name for d in standard_queries.Query.Domain}
    names = _used_query_domains(resolved_all)
    return {code for code, name in codes.items() if name in names}


def _used_command_ops(resolved_all: tuple[Resolved, ...]) -> set[int]:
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
        for register in m.registers:
            if not _needs_reading(m, register):
                ops.add(frames(m, SetRegister(register, min(m.register_values(register))))[0][1])
        if Control.LIGHT_COUNT in m.controls and (installation := m.installation) is not None:
            ops.add(frames(m, SetLightCount(installation.counts[0]))[0][1])
        if m.remote:
            ops.update(frame[1] for frame in (m.remote.write(True), m.remote.leave()))
        if "logo" in m.controls:
            ops.add(frames(m, SetOwn("logo", {"colour": None, "brightness": None}))[0][1])
        ops.update(frame[1] for action in m.actions for frame in action.frames() if frame[0] == COMMAND_PREFIX)
        if m.scene_groups_enabled:
            layout = ((10, False), (10, True))
            grouped = replace(m, scene_groups=layout)
            ops.update(frame[1] for frame in frames(grouped, SetSceneGroupLayout(layout, layout)))
        if VideoSetting.WHITE_BALANCE in m.video_settings or VideoSetting.BLANK_SCREEN in m.video_settings:
            ops.add(0xA9)
        if VideoSetting.RELATIVE_BRIGHTNESS in m.video_settings:
            ops.add(0xAE)
        if m.dreamview is not None:
            ops.update({0x60} if m.dreamview.commands.ack_names_setting else {0x43, 0x50, 0x51, 0x52, 0x53, 0x54})
        if m.dreamview is not None and m.dreamview.same_brightness_is_on:
            ops.add(0x60)
        if m.device_presets is not None:
            record = LampPreset({}, 1, bytes(4))
            edits = [m.device_presets.delete((record,), 0), m.device_presets.reorder((record,), (record, record))]
            ops.update(frame[1] for frame in chain(*edits) if frame[0] == COMMAND_PREFIX)
    return ops


def _used_upload_subtypes(resolved_all: tuple[Resolved, ...]) -> set[int]:
    subtypes: set[int] = set()
    for m in resolved_all:
        if m.device_presets is not None:
            subtypes.add(0x0B)
        if m.appearance is not None:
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


@cache
def _requests() -> Mapping[str, frozenset[bytes]]:
    """Every way a lamp asks for each read."""
    found: defaultdict[str, set[bytes]] = defaultdict(set)
    for model in MODELS:
        for resolved in model.variants:
            if resolved.bulk_domains:
                found[Read.BULK_STATUS].add(bulk_status.query(resolved.bulk_domains))
            for read in resolved.reads:
                found[read] |= {*frames(resolved, Query(read, group=int(read == Read.SEGMENTS)))}
    return {read: frozenset(sent) for read, sent in found.items()}


@pytest.mark.parametrize(
    ("mode", "parameters", "settings"),
    [
        ("hopping", (("background", (3, 4, 5)),), "03040519"),
        ("bloom", (), "0a50"),
        ("shiny", (), "05640a"),
    ],
)
def test_music_palette_preserves_style_and_background(mode, parameters, settings) -> None:
    model = resolve_for(HRGBIC, protocol="10/1", firmware="1.03.01", hardware="1.00.03")
    intent = MusicIntent(mode, parameters=parameters, palette=((1, 2, 3), (4, 5, 6)))
    assert bytes.fromhex("010203040506" + settings) in b"".join(frames(model, intent))


def test_saved_diy_requires_a_matching_editor_and_writer() -> None:
    palette = PaletteDiy(((1, 0),), 50, MUSIC_PALETTE, False, 24)
    model = resolve_for(HRGBIC)
    without_editors = replace(model, declarations=tuple(d for d in model.declarations if not isinstance(d, Design)))
    with pytest.raises(ValueError, match="palette"):
        frames(without_editors, palette)
    with pytest.raises(ValueError, match="paint"):
        frames(without_editors, PaintDiy(1, 50, 100, (0, 0, 0), None, (), 800))


def test_music_palette_edit_keeps_unedited_companion_settings() -> None:
    custom = MusicMode(
        "piano_keys",
        0x34,
        MusicPreset(MUSIC_PALETTE, {"gradient": 0, "key_count": 9, "speed": 35, "off_minimum": 1, "off_maximum": 10}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Piano Keys",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
        starts=BY_LAMP,
        upload=effect_bodies.music_body,
    )
    model = _music_model((custom,), 30)

    sent = frames(model, MusicIntent(custom.slug, palette=tuple(reversed(MUSIC_PALETTE))))

    assert b"\x00\x09\x23\x01\x0a" in b"".join(sent)


def _with_setting(setting: Operation) -> Resolved:
    model = resolve_for(PARTS)
    return replace(model, declarations=(*model.declarations, Specification.settings(setting)))


def test_standalone_power_on_queries_and_replies_decode_valid_and_unknown_values() -> None:
    standalone_0 = _with_setting(
        Operations.power_return(POWER_ON, recover=True, required=False, readable=True, trusts_ack=False, ack_each=False)
    )
    standalone_2 = _with_setting(
        Operations.power_return_state(
            POWER_ON, recover=True, required=False, readable=True, trusts_ack=False, ack_each=False
        )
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


def test_h705f_brightness_mode_round_trips_as_its_own_register() -> None:
    model = resolve_for(registry.MODELS["H705F"], protocol="1/1")
    assert "brightness_mode" in model.setting_reads
    query = frames(model, Query("brightness_mode"))
    assert query == [frame(0xAA, 0x45)]
    assert status.reply_keys(model, query) == [("brightness_mode", 0)]

    for value in (1, 2):
        select = SetRegister("brightness_mode", value)
        assert frames(model, select) == [frame(0x33, 0x45, value)]
        assert evidence(model, select) == ACK
        assert status.decode(model, frame(0xAA, 0x45, value)) == status.Reply(
            ("brightness_mode", 0), {"brightness_mode": value}
        )

    assert status.decode(model, frame(0x33, 0x45, 0)) == status.Ack((ACK, 0x33, 0x45), True)
    assert status.decode(model, frame(0x33, 0x45, 1)) == status.Ack((ACK, 0x33, 0x45), False)
    assert status.decode(resolve_for(PARTS), frame(0xAA, 0x45, 1)) == status.Reply(("brightness_mode", 0))
    with pytest.raises(ValueError, match="has no brightness mode"):
        frames(resolve_for(PARTS), SetRegister("brightness_mode", 1))
    with pytest.raises(ValueError, match="does not accept 0"):
        frames(model, SetRegister("brightness_mode", 0))

    unknown = status.decode(model, frame(0xAA, 0x45, 0xFF))
    assert unknown == status.Reply(("brightness_mode", 0), {"brightness_mode": 0xFF})


def test_h6117_power_memory_is_write_only_on_the_shared_3_1_page() -> None:
    strip = registry.MODELS["H6117"]
    for hardware in ("1.00.01", "1.00.02"):
        for protocol in ("1/1", "1/2", "2/1", "2/2", "3/1"):
            model = resolve_for(strip, protocol=protocol, firmware="1.06.00", hardware=hardware)
            assert Read.POWER_ON_BEHAVIOUR not in model.reads
            if hardware == "1.00.02" and protocol == "3/1":
                for value in range(3):
                    command = SetRegister(Register.POWER_ON_BEHAVIOUR, value)
                    assert frames(model, command) == [frame(0x33, 0x41, 2, value)]
            else:
                assert Control.POWER_ON_BEHAVIOUR not in model.controls


def test_memory_dialect_writes_the_flag_directly_and_cannot_replay_three_state_off() -> None:
    memory = resolve_for(registry.MODELS["H7020"], protocol="1/1")
    register = Register.POWER_ON_BEHAVIOUR
    assert [frames(memory, SetRegister(register, value)) for value in (1, 0)] == [
        [frame(0x33, 0x41, 1)],
        [frame(0x33, 0x41, 0)],
    ]
    with pytest.raises(ValueError, match="does not accept 2"):
        frames(memory, SetRegister(register, 2))


@pytest.mark.parametrize("variable", [True, False])
def test_configured_strings_resolves_the_layout_without_a_physical_count(variable: bool) -> None:
    def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
        yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
        installation = via.strings(
            (1, 2),
            bulbs=15,
            nominal=30,
            reported=range(1, 3),
            physical_limit=30,
            odd_count=capped_or_normal,
            title="number_of_light_strings",
            visible_default=True,
            enabled_default=True,
            reported_in=Read.CONFIGURED_STRINGS,
            writer=via.configured_strings,
            confirm=Read.CONFIGURED_STRINGS,
        )
        yield spec.layout(lights=installation.lights)
        yield spec.light(
            power=via.power,
            brightness=via.percent(confirm=read.ack),
            confirm_power=read.power,
            power_is_on=exactly_one,
            confirm_rgb=None,
            confirm_white=None,
        )
        yield spec.brush(RED)
        yield spec.sections(
            installation.lights.groups(1, limit=30, round_up=True, fewest=0) if variable else 14,
            confirm=Read.SEGMENTS,
            confirm_brightness=None,
            white_reach=as_picked,
            brightness_reach=as_picked,
            lowest_brightness=None,
            unlit=(0, 0, 0),
            every_section=via.one_by_one,
        )
        yield spec.settings(installation)

    model = replace(PARTS, describe=describe)
    one = resolve_for(model, configured_strings=1)
    two = resolve_for(model, configured_strings=2)
    assert one.lights == 15 and two.lights == 30
    assert (one.segments, two.segments) == ((15, 30) if variable else (14, 14))
    assert standard_commands.configured_strings(2) == bytes.fromhex("330f02") + bytes(16) + b"\x3e"


def test_inherited_music_sensitivity_follows_a_resolved_limit() -> None:
    def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
        yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
        yield spec.layout(lights=15)
        yield spec.light(
            power=via.power,
            brightness=via.percent(confirm=read.ack),
            confirm_power=read.power,
            power_is_on=exactly_one,
            confirm_rgb=None,
            confirm_white=None,
        )
        yield spec.reports(read.music(described_music))
        yield spec.music(
            strip_music,
            via.music,
            sensitivity=Span(0, 80, 80) if unit.firmware.at_least("2.00.00") else Span(0, 99, 99),
            confirm=read.mode,
            carry=CarryOver(
                sensitivity=KEPT,
                style=NO_EFFECT,
                colour_mode=NO_EFFECT,
                colour=NO_EFFECT,
                colour_under_automatic=False,
            ),
            start_mode="energetic",
            upload_reply="status",
            before_write_interval=0.0,
        )

    model = replace(HRGBIC, describe=describe)
    for version, maximum in (("1.99.99", 99), ("2.00.00", 80)):
        assert music_template(resolve_for(model, firmware=version), "spectrum")["sensitivity"] == maximum


def test_h6076_separation_points_and_h6020_music_reply() -> None:
    h6076 = resolve_for(registry.MODELS["H6076"], protocol="1/1", firmware="1.02.00", hardware="1.00.00")
    template = music_template(h6076, "separation")
    assert frames(h6076, compile_content(h6076, {**template, "parameters": {"point": 3, "gradient": False}}).intent)
    with pytest.raises(ValueError, match="point"):
        compile_content(h6076, {**template, "parameters": {"point": 4, "gradient": False}})
    h6020 = resolve_for(registry.MODELS["H6020"], protocol="1/1")
    body = bytes([0xAA, 0x05, 0x13, 0x41, 99]) + bytes(14)
    reply = status.decode(h6020, body + bytes((xor_checksum(body),)))
    heard = InlineMusicObservation(99, None, complete=False, style=None, zero_is_calm=False, forgets_colour=False)
    assert reply == status.Reply(("colour_mode", 0), {"mode": ("music", 0x41)}, inline_music=heard)


@pytest.mark.parametrize(
    ("protocol", "firmware", "hardware", "layers"),
    [
        ("4/1", "1.00.00", "3.02.01", True),
        ("3/1", "1.07.01", "3.02.01", False),
        ("2/1", "1.06.01", "1.00.05", True),
        ("2/1", "1.06.00", "1.00.05", False),
        ("2/1", "1.07.02", "3.04.00", True),
        ("2/1", "1.07.02", "2.01.05", True),
        ("2/1", "1.07.01", "2.01.05", False),
        ("2/1", "1.07.02", None, False),
        ("4/1", "1.00.00", None, True),
    ],
)
def test_h6199_offers_layers_by_protocol_4_1_or_firmware_for_its_hardware(protocol, firmware, hardware, layers) -> None:
    model = resolve_for(registry.MODELS["H6199"], protocol=protocol, firmware=firmware, hardware=hardware)
    assert (EffectKind.LAYERED in model.effects) == layers


def test_h607c_part_music_lists_the_extra_effect_after_fantasy() -> None:
    model = resolve_for(registry.MODELS["H607C"])
    music = bind_music(model, lights=model.lights or 15)
    assert music is not None
    paired = music.modes[0]

    for part, effect in (("pole", "torch"), ("base", "whirlwind")):
        choices = [choice.slug for choice in paired.parts[part]]
        assert choices[choices.index("fantasy") + 1] == effect


@pytest.mark.parametrize("sku", registry.MODELS)
def test_a_lamp_without_uploads_can_select_every_scene_it_takes(sku: str) -> None:
    for variant in registry.MODELS[sku].variants:
        if (scenes := variant.scenes) and not scenes.uploads:
            assert all(scenes.by_selector(each) for each in scenes.by_name.values() if scenes.accepts(each))
