"""Generic consistency over every model in models/."""

import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.util.yaml import load_yaml_dict
from kaitaistruct import KaitaiStructError

from custom_components.ha_govee_led_ble import _LEGACY_SUFFIXES, _PART_SUFFIXES
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.scenes import catalogue_content
from custom_components.ha_govee_led_ble.models import registry
from custom_components.ha_govee_led_ble.models.authoring import music_template
from custom_components.ha_govee_led_ble.models.catalogue import SceneType, scenes
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    COLOUR_SEGMENTS,
    DISPLAY_SETTING_READS,
    EARLY_GRADUAL_QUERY,
    MUSIC_PALETTE,
    POWER_ON_QUERY_2,
    REGISTER_VALUES,
    WIFI_VERSION_READS,
    Capability,
    Case,
    Clock,
    ConnectRead,
    Control,
    EffectKind,
    Model,
    Music,
    MusicMode,
    MusicPreset,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Transfer,
    VideoSetting,
    When,
    outcomes,
    resolve,
)
from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard, parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX, xor_checksum
from custom_components.ha_govee_led_ble.protocol.writers import (
    bulk_status,
    effect_bodies,
    standard_commands,
    standard_queries,
)
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.intents import (
    DISPLAY_SETTING,
    DREAMVIEW_MODULE,
    DREAMVIEW_SAME_BRIGHTNESS,
    MusicIntent,
    PartPower,
    Query,
    Register,
    Scene,
    SetLightCount,
    SetRegister,
    Snapshot,
    VideoIntent,
    cancel_light_count,
    frames,
    put_back,
    settings,
)
from tests.lamps import PARTS
from tests.models.check import check

MODELS = list(registry.MODELS.values())


def test_models_found() -> None:
    assert MODELS


def test_segment_action_pickers_offer_every_models_segments() -> None:
    services = load_yaml_dict(str(Path(registry.__file__).parents[1] / "services.yaml"))
    pickers = [
        field["selector"]["select"]["options"]
        for action in services.values()
        for name, field in action.get("fields", {}).items()
        if name == "segments"
    ]
    most = max(
        max((m.segment_layout.max_segments if m.segment_layout else m.commands.segments) for m in outcomes(model))
        for model in MODELS
    )
    assert pickers and all(options == [str(n) for n in range(1, most + 1)] for options in pickers)


def _matchers(sku: str) -> list[str]:
    """The names a model advertises under, as the manifest matches them."""
    bare = sku.removeprefix("H")
    return [
        *(f"{brand}_{sku}*" for brand in ("ihoment", "Govee", "Minger", "GBK", "GVH")),
        f"GVH{bare}*",
        f"GV{bare}*",
        f"{sku}_*",
    ]


def test_discovery_matchers_name_exactly_the_registered_models() -> None:
    manifest = json.loads((Path(registry.__file__).parents[1] / "manifest.json").read_text(encoding="utf-8"))
    listed = [m["local_name"] for m in manifest["bluetooth"]]
    expected = [name for model in MODELS for name in _matchers(model.sku)]
    missing = "\n".join(
        f'        {{\n            "local_name": "{name}"\n        }},' for name in expected if name not in listed
    )
    assert not missing, f"add to manifest.json bluetooth:\n{missing}"
    assert sorted(listed) == sorted(expected), "manifest.json matches a model that is not registered"
    # A name each matcher accepts: "H617A_*" takes a bare suffix, the other forms an underscore-led one.
    names = [name.replace("*", "1A2B" if name.endswith("_*") else "_1A2B") for name in listed]
    assert {registry.model_from_ble_name(name) for name in names} == {model.sku for model in MODELS}


def test_ble_names_only_match_the_named_prefix_forms() -> None:
    assert registry.model_from_ble_name("Kitchen_H617A_Lamp") is None
    with patch.dict(registry.MODELS, {"H617A": registry.MODELS["H617A"]}):
        assert registry.model_from_ble_name("ihoment_H617A_1234") == "H617A"
    with patch.dict(registry.MODELS, {"HRGBIC": registry.MODELS["H617A"]}):
        assert registry.model_from_ble_name("ihoment_HRGBIC_AABB") == "HRGBIC"


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_model_is_consistent(model: Model) -> None:
    assert check(model) == []


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_every_declared_scene_mode_and_read_builds(model: Model) -> None:
    for resolved in outcomes(model):
        if (axis := resolved.scenes) is not None and Capability.SCENE in resolved.capabilities:
            for key, scene in scenes(axis.catalogue).items():
                if axis.accepts(scene):
                    assert frames(resolved, Scene(key))
                    assert frames(resolved, compile_content(resolved, catalogue_content(resolved, scene)).intent)
        for mode in resolved.music.modes if resolved.music and Capability.MUSIC in resolved.capabilities else ():
            assert frames(resolved, MusicIntent(mode.slug))
        for video in resolved.video.modes if resolved.video and Capability.VIDEO in resolved.capabilities else ():
            assert frames(resolved, VideoIntent(video.slug))
        for read in resolved.reads - {Read.SEGMENTS}:
            assert frames(resolved, Query(read))
        if Read.SEGMENTS in resolved.reads and (size := resolved.status.segment_group_size):
            segments = resolved.segment_layout.max_segments if resolved.segment_layout else resolved.commands.segments
            for group in range(1, (segments + size - 1) // size + 1):
                assert frames(resolved, Query(Read.SEGMENTS, group=group))
        for register in resolved.registers:
            for value in sorted(REGISTER_VALUES[register]):
                assert frames(resolved, SetRegister(register, value))
        for part in resolved.parts:
            for on in (False, True):
                assert frames(resolved, PartPower(part.key, on))
        if Control.LIGHT_COUNT in resolved.controls:
            capacity = resolved.light_capacity
            assert capacity is not None
            for count in (1, capacity):
                assert frames(resolved, SetLightCount(count))
            assert cancel_light_count(resolved)


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_whole_colour_mode_replies_are_readable(model: Model) -> None:
    for resolved in outcomes(model):
        if not resolved.status.mode_colour or Read.BULK_STATUS in resolved.reads:
            continue
        for body, expected in (
            ("11223300000000000000000000000000", (17, 34, 51)),
            ("ffffff0fa0ffd5a10000000000000000", 4000),
        ):
            data = bytes.fromhex(f"aa050d{body}")
            reply = status.decode(resolved, data + bytes((xor_checksum(data),)))
            assert isinstance(reply, status.Reply) and reply.fields[("colour", 1)] == expected


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_schema_refuses_unlisted_queries_commands_uploads_and_replies(model: Model) -> None:
    resolved_all = outcomes(model)
    readable = frozenset().union(*(resolved.reads for resolved in resolved_all))
    for read in set(Read) - readable:
        with pytest.raises(RefusedFrameError):
            guard(model.schema, [_query(read)])

    # Segment queries past the model's page count must be refused.
    for query_fn in {m.status.queries.segments for m in resolved_all if Read.SEGMENTS in m.reads}:
        matching = [m for m in resolved_all if Read.SEGMENTS in m.reads and m.status.queries.segments is query_fn]
        max_pages = max(
            ((m.segment_layout.max_segments if m.segment_layout else m.commands.segments) + m.status.page_size - 1)
            // m.status.page_size
            for m in matching
        )
        with pytest.raises(RefusedFrameError):
            guard(model.schema, [query_fn(max_pages + 1)])

    # Non-Read query domains (`protocol_id`, `gradual_early`, `colour_segments`) must also be refused when unused.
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

    # Non-DreamView models must refuse DreamView 0xee reports, and unused standalone 0xaa reply domains return None.
    if not any(m.dreamview is not None and m.dreamview.enabled for m in resolved_all):
        for report in (0x40, 0x60):
            raw = bytes([0xEE, report, 1, 1]) + bytes(15)
            assert status.decode(model, raw + bytes((xor_checksum(raw),))) is None
    used_reply_domains = _used_reply_domains(resolved_all)
    for code in (0x01, 0x04, 0x05, 0x06, 0x07, 0x14, 0x20, 0x21, 0x30, 0x31, 0x32, 0x40, 0x41, 0xA2, 0xA3, 0xA5):
        if code not in used_reply_domains:
            payload = bytes([0x03, 0x31, 0x00]) + bytes(14) if code == 0x07 else bytes([1]) + bytes(16)
            raw = bytes([0xAA, code]) + payload
            assert status.decode(model, raw + bytes((xor_checksum(raw),))) is None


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
            ops.add(0x01)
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
            ops.add(frames(m, PartPower(part.key, True))[0][1])
        for register in m.registers:
            ops.add(frames(m, SetRegister(register, min(REGISTER_VALUES[register])))[0][1])
        if Control.LIGHT_COUNT in m.controls:
            ops.add(frames(m, SetLightCount(1))[0][1])
        if VideoSetting.WHITE_BALANCE in m.video_settings or VideoSetting.BLANK_SCREEN in m.video_settings:
            ops.add(0xA9)
        if VideoSetting.RELATIVE_BRIGHTNESS in m.video_settings:
            ops.add(0xAE)
        if m.dreamview is not None and m.dreamview.enabled:
            ops.update({0x43, 0x50, 0x51, 0x52, 0x53, 0x54})
        if m.dreamview is not None and m.dreamview.same_brightness:
            ops.add(0x60)
    return ops


def _used_upload_subtypes(resolved_all: tuple[Model, ...]) -> set[int]:
    subtypes: set[int] = set()
    for m in resolved_all:
        if m.scenes is not None and Capability.SCENE in m.capabilities and m.scenes.uploads:
            for scene in scenes(m.scenes.catalogue).values():
                if m.scenes.accepts(scene):
                    if scene.scene_type is SceneType.PALETTE:
                        subtypes.add(0x01)
                    elif scene.scene_type is SceneType.LAYERED:
                        subtypes.add(0x02)
        if EffectKind.LAYERED in m.effects:
            subtypes.add(0x02)
        if EffectKind.PAINTED in m.effects:
            subtypes.add(0x03)
        if any(
            kind in m.effects and m.effects[kind].transfer is Transfer.A3
            for kind in (EffectKind.PALETTE, EffectKind.PALETTE_COMBINED)
        ):
            subtypes.add(0x04)
        if m.music is not None and Capability.MUSIC in m.capabilities and any(mode.preset for mode in m.music.modes):
            subtypes.add(0x41)
        for family in m.native_families.values():
            if family.transfer is Transfer.A3:
                subtypes.add(family.subtype)
    return subtypes


def _query(read: Read) -> bytes:
    if read in {Read.BULK_STATUS, Read.PARTS}:
        return bulk_status.query(() if read is Read.BULK_STATUS else (read.value,))
    if read in DISPLAY_SETTING_READS:
        return standard_queries.query(DISPLAY_SETTING, setting=read.value)
    if read is Read.DREAMVIEW_SAME_BRIGHTNESS:
        return standard_queries.query(DREAMVIEW_MODULE, setting=DREAMVIEW_SAME_BRIGHTNESS)
    if read is Read.SEGMENTS:
        return standard_queries.query(read.value, group=1)
    return standard_queries.query(read.value)


H617A = registry.MODELS["H617A"]


def test_music_palette_edit_keeps_unedited_companion_settings() -> None:
    custom = MusicMode(
        "piano_keys",
        0x34,
        MusicPreset(MUSIC_PALETTE, {"gradient": 0, "key_count": 9, "speed": 35, "off_minimum": 1, "off_maximum": 10}),
    )
    model = replace(H617A, lights=30, music=Music(modes=(custom,)))

    sent = frames(model, MusicIntent(custom.slug, palette=tuple(reversed(MUSIC_PALETTE))))

    assert b"\x00\x09\x23\x01\x0a" in b"".join(sent)


def test_experimental_model_requires_a_confirmation_issue() -> None:
    assert "confirmation issue" in " ".join(check(replace(H617A, experimental=True, confirmation_issue=None)))
    assert "only an experimental model" in " ".join(check(replace(H617A, experimental=False, confirmation_issue=443)))


def test_a_read_needed_only_where_its_capability_is_given_is_checked_per_identity() -> None:
    status = H617A.status
    unread = replace(
        status,
        connect=tuple(step for step in status.connect if step.read is not Read.BRIGHTNESS),
        polled=tuple(step for step in status.polled if step.read is not Read.BRIGHTNESS),
    )
    on_1_3 = (When(protocol_ids=frozenset({ProtocolId(1, 3)})),)
    model = replace(
        H617A,
        capabilities=H617A.capabilities - {Capability.BRIGHTNESS},
        protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 3)}),
        rules=(
            Rule(
                "test: brightness and its read from protocol 1/3",
                cases=(Case(on_1_3, {"capabilities.brightness": True, "status": status}),),
                otherwise={"capabilities.brightness": False, "status": unread},
            ),
        ),
    )

    assert not [error for error in check(model) if "does not read" in error]

    # A capability given without the read that confirms it is still caught.
    broken = Case(on_1_3, {"capabilities.brightness": True, "status": unread})
    rule = replace(model.rules[0], cases=(broken,), otherwise={"capabilities.brightness": False, "status": status})
    assert any("does not read" in error for error in check(replace(model, rules=(rule,))))


def test_a_segment_level_written_but_never_read_is_flagged() -> None:
    colour_only = replace(
        H617A,
        status=replace(H617A.status, queries=replace(H617A.status.queries, segments=COLOUR_SEGMENTS)),
    )
    assert any("carry colour only" in error for error in check(colour_only))


def test_a_rule_copying_two_checks_is_flagged() -> None:
    formats = {"scenes.scene_formats": frozenset({0, 1})}
    welded = Rule(
        "test: scene format 1 and the installed light count in one rule",
        cases=(
            Case((When("1.06.00", "1.00.03"),), {**formats, "scenes.geometry.physical_ic_count": 15}),
            Case((When("1.06.00", "1.00.02"),), {**formats, "scenes.geometry.physical_ic_count": 30}),
        ),
        otherwise={"scenes.scene_formats": frozenset({0}), "scenes.geometry.physical_ic_count": 30},
    )

    assert any("copies two checks" in error for error in check(replace(H617A, rules=(welded,))))


@pytest.mark.parametrize(
    ("change", "error"),
    [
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
    connect, polled = change(H617A.status.connect, H617A.status.polled)
    model = replace(H617A, status=replace(H617A.status, connect=connect, polled=polled))
    assert any(error in found for found in check(model))


def test_exposed_registers_do_not_belong_in_connect_reads() -> None:
    model = replace(
        H617A,
        controls=frozenset({Control.GRADUAL}),
        status=replace(H617A.status, connect=(*H617A.status.connect, ConnectRead(Read.GRADUAL))),
    )
    assert any("setting_reads" in found for found in check(model))


def test_duplicate_register_binding_and_mismatched_gradual_opcodes_are_flagged() -> None:
    duplicate = replace(H617A, controls=frozenset({Control.GRADUAL, Control.GRADIENT}))
    assert any("both bind register gradual" in found for found in check(duplicate))
    mismatched = replace(
        H617A,
        controls=frozenset({Control.GRADUAL}),
        status=replace(H617A.status, queries=replace(H617A.status.queries, gradual=EARLY_GRADUAL_QUERY)),
    )
    assert any(
        "gradual write opcode 0xa3 does not match gradual query opcode 0x14" in found for found in check(mismatched)
    )
    missing_layout = replace(H617A, controls=frozenset({Control.LIGHT_COUNT}))
    assert any("light count control needs a segment layout" in found for found in check(missing_layout))


def test_standalone_power_on_queries_and_replies_decode_valid_and_unknown_values() -> None:
    standalone_0 = replace(PARTS, controls=PARTS.controls | {Control.POWER_ON_BEHAVIOUR})
    standalone_2 = replace(
        standalone_0,
        status=replace(standalone_0.status, queries=Queries(power_on_behaviour=POWER_ON_QUERY_2)),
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
    assert "power_on_behaviour" not in settings(standalone_0, lambda k: 0xFF if k == "power_on_behaviour" else None)
    saved = settings(standalone_0, lambda k: 2 if k == "power_on_behaviour" else None)
    assert put_back(standalone_0, Snapshot(None, effect=Scene("sunrise"), settings=saved), lambda _k: 0) == [
        SetRegister(Register.POWER_ON_BEHAVIOUR, 2),
        Scene("sunrise"),
    ]


def test_legacy_and_part_suffixes_stay_in_sync_with_controls_and_strings() -> None:
    assert not ({f"_{control.value}" for control in Control} & set(_LEGACY_SUFFIXES))
    strings = json.loads(
        (Path(__file__).parents[2] / "custom_components/ha_govee_led_ble/strings.json").read_text(encoding="utf-8")
    )
    expected_parts = {f"_{key}" for key in strings["entity"]["switch"] if key.endswith("_enabled")}
    assert set(_PART_SUFFIXES) == expected_parts


def test_dead_scene_formats_authoring_and_multi_segment_mode_colour_are_flagged() -> None:
    bulb = registry.MODELS["H600A"]
    assert bulb.scenes is not None
    bad_formats = replace(bulb, scenes=replace(bulb.scenes, scene_formats=frozenset({0, 1})))
    assert any("scene_formats" in found for found in check(bad_formats))
    unused_paint = replace(bulb, paint=H617A.paint)
    assert any("paint specification has no painted effect route" in found for found in check(unused_paint))
    bad_mode_colour = replace(H617A, status=replace(H617A.status, mode_colour=True))
    assert any("one-segment lamp" in found for found in check(bad_mode_colour))
    unread_mode_colour = replace(
        bulb,
        confirm=dict.fromkeys(bulb.confirm, ACK),
        status=replace(bulb.status, connect=bulb.status.connect[:2], polled=()),
    )
    assert any("reads its mode" in found for found in check(unread_mode_colour))


def test_inherited_music_sensitivity_follows_a_resolved_limit() -> None:
    rule = Rule(
        "test: music sensitivity ceiling",
        cases=(Case((When("2.00.00"),), {"music.sensitivity_max": 80}),),
        otherwise={"music.sensitivity_max": 99},
    )
    model = replace(H617A, rules=(*H617A.rules, rule))
    assert check(model) == []
    assert music_template(resolve(model, "2.00.00", "1.00.03", (10, 1)), "spectrum")["sensitivity"] == 80


def test_copied_standard_music_mode_is_flagged() -> None:
    assert H617A.music is not None
    copied = (MusicMode("energetic", 0x05, colour_modes=(), default_colour_mode=None), *H617A.music.modes[1:])
    model = replace(H617A, music=replace(H617A.music, modes=copied))
    assert any("STANDARD_MUSIC_MODES" in error for error in check(model))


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
