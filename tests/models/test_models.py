"""Generic consistency over every model in models/."""

import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.util.yaml import load_yaml_dict

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.scenes import catalogue_content
from custom_components.ha_govee_led_ble.models import registry
from custom_components.ha_govee_led_ble.models.authoring import music_template
from custom_components.ha_govee_led_ble.models.catalogue import scenes
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    DISPLAY_SETTING_READS,
    WIFI_VERSION_READS,
    Capability,
    Case,
    Clock,
    ConnectRead,
    Model,
    MusicMode,
    PolledRead,
    Read,
    Rule,
    Switch,
    When,
    outcomes,
    resolve,
)
from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.protocol.writers import bulk_status, standard_queries
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.intents import (
    DISPLAY_SETTING,
    DREAMVIEW_MODULE,
    DREAMVIEW_SAME_BRIGHTNESS,
    MusicIntent,
    Query,
    Scene,
    VideoIntent,
    frames,
)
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
    most = max(model.commands.segments for model in MODELS)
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
            segments = resolved.installed.most_segments if resolved.installed else resolved.commands.segments
            for group in range(1, (segments + size - 1) // size + 1):
                assert frames(resolved, Query(Read.SEGMENTS, group=group))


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
def test_schema_refuses_unlisted_queries(model: Model) -> None:
    readable = frozenset().union(*(resolved.reads for resolved in outcomes(model)))
    for read in set(Read) - readable:
        with pytest.raises(RefusedFrameError):
            guard(model.schema, [_query(read)])


def _query(read: Read) -> bytes:
    if read in {Read.BULK_STATUS, Read.PARTS, Read.POWER_ON_BEHAVIOUR}:
        return bulk_status.query(() if read is Read.BULK_STATUS else (read.value,))
    if read in DISPLAY_SETTING_READS:
        return standard_queries.query(DISPLAY_SETTING, setting=read.value)
    if read is Read.DREAMVIEW_SAME_BRIGHTNESS:
        return standard_queries.query(DREAMVIEW_MODULE, setting=DREAMVIEW_SAME_BRIGHTNESS)
    if read is Read.SEGMENTS:
        return standard_queries.query(read.value, group=1)
    return standard_queries.query(read.value)


H617A = registry.MODELS["H617A"]
H617E = registry.MODELS["H617E"]


def test_music_palette_edit_keeps_unedited_companion_settings() -> None:
    assert H617E.music is not None
    mode = next(mode for mode in H617E.music.modes if mode.slug == "piano_keys")
    assert mode.preset is not None

    sent = frames(H617E, MusicIntent(mode.slug, palette=tuple(reversed(mode.preset.palette))))

    assert b"\x00\x09\x23\x01\x0a" in b"".join(sent)


def test_a_read_needed_only_where_its_capability_is_given_is_checked_per_identity() -> None:
    status = H617A.status
    unread = replace(
        status,
        connect=tuple(step for step in status.connect if step.read is not Read.BRIGHTNESS),
        polled=tuple(step for step in status.polled if step.read is not Read.BRIGHTNESS),
    )
    on_1_3 = (When(protocol_ids=frozenset({(1, 3)})),)
    model = replace(
        H617A,
        capabilities=H617A.capabilities - {Capability.BRIGHTNESS},
        protocol_ids=frozenset({(1, 1), (1, 3)}),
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
    colour_only = replace(H617A, status=replace(H617A.status, segment_query="colour_segments"))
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
        switches=frozenset({Switch.GRADUAL}),
        status=replace(H617A.status, connect=(*H617A.status.connect, ConnectRead(Read.GRADUAL))),
    )
    assert any("setting_reads" in found for found in check(model))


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
