"""HDMI mode and independent register evidence."""

from dataclasses import replace

import pytest
from homeassistant.const import EntityCategory
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import video_template
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import BlankScreenPolicy
from custom_components.ha_govee_led_ble.runtime import intents, status
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents.controls import brightness_segments
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.fake_lamp import ADDRESS, Domain, frame, heard
from tests.identified import resolve_for
from tests.lamps.connection import PACING

LAMP_SKU = "H8604"


@pytest.mark.parametrize("sku", [LAMP_SKU, "H605C", "H6097", "H6099", "H66A0"])
@pytest.mark.parametrize(
    ("segments", "dimmed"), [((1,), (1, 2, 3)), ((7, 8), (4, 5, 6, 7, 8, 9, 10)), ((14,), (11, 12, 13, 14))]
)
def test_section_brightness_dims_the_whole_side(sku: str, segments: tuple[int, ...], dimmed: tuple[int, ...]) -> None:
    assert brightness_segments(resolve_for(MODELS[sku], protocol="1/1"), segments) == dimmed


@pytest.mark.parametrize("sku", [LAMP_SKU, "H605C", "H6097", "H6099"])
@pytest.mark.parametrize("style", [6, 7, 8])
def test_basic_music_hides_rate_but_replays_saved_speed(sku: str, style: int) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    effects = {effect["family"]: effect for effect in catalogue(model)["palette"]["effects"]}
    assert effects[4]["rate_min"] == effects[4]["rate_max"] == 50
    assert (effects[0]["rate_min"], effects[0]["rate_max"]) == (1, 100)
    content = {"kind": "palette", "family": 4, "style": style, "speed": 37, "palette": [[1, 2, 3]]}
    intent = compile_content(model, content, diy_code=37).intent
    assert isinstance(intent, intents.PaletteDiy)
    assert intent.speed == 37


@pytest.mark.parametrize(("sku", "chase_speed"), [(LAMP_SKU, 100), ("H605C", 50), ("H6097", 50), ("H6099", 50)])
def test_new_chase_starts_with_the_lamps_own_speed_and_colours(sku: str, chase_speed: int) -> None:
    effects = {
        effect["family"]: effect for effect in catalogue(resolve_for(MODELS[sku], protocol="1/1"))["palette"]["effects"]
    }
    assert effects[10]["rate_default"] == chase_speed
    assert effects[10]["palette_default"] == [[255, 0, 0], [0, 255, 0], [0, 0, 255]]


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "3/1"])
@pytest.mark.parametrize("kind", ["palette", "palette_combined"])
def test_hdmi_palette_minimum_speed(protocol: str, kind: str) -> None:
    model = resolve_for(MODELS[LAMP_SKU], protocol=protocol)
    family = {"family": 0, "style": 0}
    selection = family if kind == "palette" else {"effects": [family]}
    content = {"kind": kind, "palette": [[1, 2, 3]], **selection}
    with pytest.raises(EffectError, match="speed"):
        compile_content(model, {**content, "speed": 0}, diy_code=37)
    compile_content(model, {**content, "speed": 1}, diy_code=37)


@pytest.mark.parametrize("hdr", [False, True])
def test_hdmi_studio_fields_compile_and_guard_box_and_calibration(hdr) -> None:
    model = resolve_for(
        MODELS[LAMP_SKU], protocol="1/1", wifi_firmware="2.02.11", wifi_hardware="2.01.11" if hdr else "2.01.12"
    )
    projection = catalogue(model)["video"]
    assert projection is not None
    fields = {
        field["key"]: field["control"]["default"]
        for setting in projection["settings"]
        if setting["id"] in {"hdmi_box_light", "colour_calibration"}
        for field in setting["fields"]
    }
    assert ("calibration_red" in fields) is hdr
    profile = compile_content(model, {"kind": "video", "mode": "movie", **fields}).intent
    assert isinstance(profile, intents.VideoIntent)
    assert [intents.frames(model, setting)[0] for setting in profile.settings] == [
        frame(0x33, 0xB6, 0, 50, 0, 9),
        frame(0x33, 0xA9, 5, 4 if hdr else 3, bytes([50] * (4 if hdr else 3))),
    ]


@pytest.fixture
async def device(hass, lamp):
    model = replace(
        MODELS[LAMP_SKU],
        connection=replace(MODELS[LAMP_SKU].connection, pacing=replace(PACING, reply=0.05, read=0.05)),
    )
    device = heard(Device(hass, ADDRESS, model))
    lamp.ignore_writes = True
    yield device
    await device.link.release()


@pytest.mark.parametrize(
    ("effect", "voice", "confirmed"),
    [
        (8, 0, True),
        (7, 0, True),
        (8, 2, True),
        (8, 1, False),
        (9, 0, False),
    ],
)
async def test_hdmi_apply_requires_valid_matching_mode(device, lamp, effect, voice, confirmed) -> None:
    lamp.mode = bytes([0, 0, effect, 50, voice, 2, 50])
    assert await device.submit(intents.VideoIntent("movie", whole_screen=False, sound_effects=False)) is confirmed
    assert frame(0x33, 5, 0, 0, 8, 50, 0, 2, 50) in lamp.written


@pytest.mark.parametrize("matching", [False, True])
async def test_hdmi_apply_checks_separate_saturation_after_identity(device, lamp, matching) -> None:
    lamp.versions.update({Domain.wifi_firmware: b"2.02.11", Domain.wifi_hardware: b"2.01.11"})
    lamp.mode = bytes([0, 0, 8, 100, 0, 2, 50])
    lamp.hdmi[14] = bytes([47 if matching else 48])
    assert await device.submit(intents.VideoIntent("movie", saturation=47)) is matching
    assert frame(0x33, 0xA9, 14, 1, 47) in lamp.written
    assert frame(0xAA, 0xA9, 14) in lamp.written


@pytest.mark.parametrize("matching", [False, True])
@pytest.mark.parametrize("box", [False, True])
async def test_hdmi_register_apply_requires_matching_readback(device, lamp, matching, box) -> None:
    if box:
        request = intents.VideoRegister("hdmi_box_light", (True, 50, False, 9))
        query = frame(0xAA, 7, 8)
        write = frame(0x33, 0xB6, 1, 50, 1, 9)
        lamp.box_light = bytes([1, 50, int(matching), 9])
    else:
        request = intents.VideoRegister("colour_calibration", (10, 20, 30))
        query = frame(0xAA, 0xA9, 5)
        write = frame(0x33, 0xA9, 5, 3, 10, 20, 30)
        lamp.hdmi[5] = bytes([10, 20, 30 if matching else 31, 99])
    assert await device.submit(request) is matching
    assert write in lamp.written
    assert query in lamp.written


@pytest.mark.parametrize("protocol", [(1, 1), (2, 1), (3, 1)])
@pytest.mark.parametrize(
    ("firmware", "hardware", "hdr"),
    [
        ("2.02.10", "2.01.11", False),
        ("2.02.11", "2.01.10", False),
        ("2.02.11", "2.01.11", True),
        ("2.02.12", "2.01.11", True),
        ("2.02.11", "2.01.12", False),
        ("2.01.11", "2.02.11", False),
    ],
)
def test_hdmi_saturation_route(protocol, firmware, hardware, hdr) -> None:
    model = resolve_for(
        MODELS[LAMP_SKU], protocol=f"{protocol[0]}/{protocol[1]}", wifi_firmware=firmware, wifi_hardware=hardware
    )
    mode = intents.VideoIntent("movie", whole_screen=False, saturation=50, sound_effects=True, softness=100)
    steps = intents.steps(model, mode)
    expected = [frame(0x33, 5, 0, 0, 8, 50, 1, 2, 100)]
    query = intents.Query("video_saturation")
    if hdr:
        expected.append(frame(0x33, 0xA9, 14, 1, 50))
        assert intents.frames(model, query) == [frame(0xAA, 0xA9, 14)]
        assert intents.evidence(model, steps[-1]) == "video_saturation"
    else:
        with pytest.raises(ValueError, match="cannot read"):
            intents.frames(model, query)
        with pytest.raises(ValueError, match="does not support video"):
            intents.frames(model, intents.VideoRegister("video_saturation", 50))
    assert [message for step in steps for message in intents.frames(model, step)] == expected
    reply = status.decode(model, frame(0xAA, 5, 0, 0, 9, 72, 1, 2, 36))
    assert isinstance(reply, status.Reply)
    assert reply.fields["video_whole_screen"] is True
    assert reply.fields["video_softness"] == 36
    assert reply.fields.get("video_saturation") == (None if hdr else 72)
    kept = intents.complete(intents.VideoIntent("movie"), reply.fields.get, model=model)
    assert intents.frames(model, kept) == [frame(0x33, 5, 0, 0, 9, 72, 1, 2, 36)]
    separate = status.decode(model, frame(0xAA, 0xA9, 14, 1, 47))
    assert isinstance(separate, status.Reply)
    assert separate.fields.get("video_saturation") == (47 if hdr else None)
    levels = (10, 20, 30, 40) if hdr else (10, 20, 30)
    assert intents.frames(model, intents.VideoRegister("colour_calibration", levels)) == [
        frame(0x33, 0xA9, 5, len(levels), *levels)
    ]
    with pytest.raises(ValueError, match="invalid video"):
        intents.frames(model, intents.VideoRegister("colour_calibration", levels[:3] if hdr else (*levels, 40)))


@pytest.mark.parametrize(
    "intent",
    [
        intents.VideoIntent("movie", zones=(1, 2, 3, 4)),
        intents.VideoIntent("movie", saturation=101),
        intents.VideoIntent("movie", sound_effects=1),
        intents.VideoIntent("movie", softness=101),
        intents.VideoIntent("movie", softness=0),
        intents.VideoIntent("movie", saturation=0),
        intents.VideoRegister("hdmi_input", 5),
        intents.BlankScreen(True, BlankScreenPolicy(1, 60, 30)),
    ],
)
def test_hdmi_refuses_profile_fields_from_other_video_layouts(intent) -> None:
    with pytest.raises(ValueError, match=r"HDMI|video"):
        intents.frames(resolve_for(MODELS[LAMP_SKU], protocol="1/1"), intent)


def test_hdmi_profile_settings_and_readback() -> None:
    model = resolve_for(MODELS[LAMP_SKU], protocol="1/1")
    profile = compile_content(
        model,
        {
            "kind": "video",
            "mode": "movie",
            "hdmi_input": 4,
            "video_sensitivity": 25,
            "calibration_yellow": 10,
            "calibration_blue": 20,
            "calibration_purple": 30,
            "blank_screen": True,
            "blank_screen_duration_seconds": 300,
        },
    ).intent
    assert isinstance(profile, intents.VideoIntent)
    for setting, body, fields in zip(
        profile.settings,
        (
            [3, 1, 4],
            [1, 1, 25],
            [5, 3, 10, 20, 30],
            [12, 3, 1, 44, 1],
        ),
        (
            {"hdmi_input": 4, "hdmi_connected": 8},
            {"video_sensitivity": 25},
            {"colour_calibration": (10, 20, 30)},
            {"blank_screen": (True, BlankScreenPolicy(1, 300, 0))},
        ),
        strict=True,
    ):
        assert intents.frames(model, setting) == [frame(0x33, 0xA9, *body)]
        read = intents.evidence(model, setting)
        assert read is not None and read != "ack"
        assert intents.frames(model, intents.Query(read)) == [frame(0xAA, 0xA9, body[0])]
        response = [3, 2, 4, 0x80] if body[0] == 3 else body
        reply = status.decode(model, frame(0xAA, 0xA9, *response))
        assert isinstance(reply, status.Reply)
        assert reply.fields == fields


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"box_enabled": True}, "needs all its settings"),
        ({"calibration_red": 80}, "no video setting calibration_red"),
        ({"blank_screen": None, "blank_screen_duration_seconds": 10}, "delay needs blank_screen"),
        (
            {
                "blank_screen": True,
                "blank_screen_detection": 1,
                "blank_screen_low_brightness_duration_seconds": 5,
                "blank_screen_same_tone_duration_seconds": 60,
            },
            "single delay",
        ),
    ],
)
def test_hdmi_rejects_incomplete_or_camera_only_settings(changes, reason) -> None:
    model = resolve_for(MODELS[LAMP_SKU], protocol="1/1")
    with pytest.raises(EffectError, match=reason):
        compile_content(model, {**video_template(model, "movie"), **changes})


@pytest.mark.parametrize("lamp", [LAMP_SKU], indirect=True)
async def test_each_hdmi_input_says_whether_something_is_plugged_in(hass, setup_entry, lamp) -> None:
    lamp.hdmi[3] = bytes([1, 0xA0])  # port 1 chosen; inputs 1 and 3 plugged in
    registry = er.async_get(hass)
    entry = await setup_entry(LAMP_SKU)
    entities = {
        item.translation_key: item
        for item in er.async_entries_for_config_entry(registry, entry.entry_id)
        if item.translation_key and item.translation_key.startswith("hdmi_")
    }
    assert sorted(entities) == ["hdmi_1", "hdmi_2", "hdmi_3", "hdmi_4"]
    for item in entities.values():
        assert item.entity_category is EntityCategory.DIAGNOSTIC
        assert item.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        registry.async_update_entity(item.entity_id, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    shown = [hass.states.get(entities[f"hdmi_{port}"].entity_id).state for port in range(1, 5)]
    assert shown == ["connected", "not_connected", "connected", "not_connected"]
