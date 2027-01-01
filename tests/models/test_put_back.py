"""Effect Off restores static sections; explicit settings respect their input limits."""

from collections.abc import Mapping

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.capabilities import Capability
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.models.video import VIDEO_ZONES
from custom_components.ha_govee_led_ble.models.vocab import VideoSetting
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.status import FieldKey, Reply, decode
from tests.fake_lamp import lamp_for, parse, schema_root
from tests.frames import frame
from tests.identified import resolve_for
from tests.models.simulated import SIMULATED

RED = (255, 0, 0)
SHIPPED = tuple(MODELS)  # before a test registers its own lamps
ASKED = 50
VALUES = (0, 1, 2, 5, 50, 100, 101, 127, 128, 255)
SECTION_LEVELS = (
    "H1771 H1A42 H1A43 H1AB2 H6020 H6042 H6046 H6053 H605C H6072 H6076 H607C H6097 H6099 H60A1 H60A4 H60A6 H60B0 H60B2 "
    "H6102 H6117 H6125 H6127 H612A H6144 H617A H617C H617E H617F H618A H6199 H619A H61E5 H61F5 H66A0 H7020 H7025 H7029 "
    "H7046 H705A H705F H70C2 H8604"
).split()
EDGES = ["H605C", "H6097", "H6099", "H6199", "H66A0", "H8604"]


def _with(sku: str, *, capability: Capability | None = None, setting: VideoSetting | None = None) -> list[Resolved]:
    found = [
        model
        for model in MODELS[sku].variants
        if (capability is None or capability in model.capabilities)
        and (setting is None or (Capability.VIDEO in model.capabilities and setting in model.video_settings))
    ]
    assert found
    return found


def _h8604() -> Resolved:
    return resolve_for(MODELS["H8604"], protocol="1/1", wifi_firmware="2.02.11", wifi_hardware="2.01.11")


def _fields(model: Resolved, *reply: int | bytes) -> Mapping[FieldKey, object]:
    event = decode(model, frame(0xAA, *reply))
    assert isinstance(event, Reply)
    return event.fields


def _look(model: Resolved, level: int) -> list[bytes]:
    sections = range(1, model.segments + 1)
    held: dict[FieldKey, object] = {}
    for n in sections:
        held["colour", n], held["level", n] = RED, level
    return intents.frames(model, intents.PutBack(intents.Snapshot(held)))


def test_section_levels_cover_every_model_that_has_them() -> None:
    assert [
        sku
        for sku in SHIPPED
        if any(Capability.SEGMENT_BRIGHTNESS in model.capabilities for model in MODELS[sku].variants)
    ] == SECTION_LEVELS


@pytest.mark.parametrize("sku", SECTION_LEVELS)
def test_section_level_goes_back_as_reported(sku: str) -> None:
    for model in _with(sku, capability=Capability.SEGMENT_BRIGHTNESS):
        asked = _look(model, ASKED)
        for value in VALUES:
            restored = _look(model, value)
            assert len(restored) == len(asked)
            changed = {
                (old, new)
                for template, sent in zip(asked, restored, strict=True)
                for old, new in zip(template[:-1], sent[:-1], strict=True)
                if old != new
            }
            assert changed <= {(ASKED, value)}, (model.identity, value, changed)
        for value in (-1, 101, 255):
            with pytest.raises(ValueError, match="brightness must be between"):
                intents.frames(model, intents.SegmentBrightness((1,), value))


@pytest.mark.parametrize("sku", EDGES)
def test_edge_level_requests_are_limited(sku: str) -> None:
    for model in _with(sku, setting=VideoSetting.RELATIVE_BRIGHTNESS):
        assert model.video is not None
        for value in (0, 101):
            levels = (50, 50, 50, value)
            if model.video.inline_zones:
                with pytest.raises(ValueError, match="zone levels must be between"):
                    intents.check_video(model, intents.VideoIntent("movie", zones=levels))
            elif Read.RELATIVE_BRIGHTNESS in model.reads:
                with pytest.raises(ValueError, match="one percentage per edge"):
                    intents.frames(model, intents.EdgeBrightness(levels), defer_edges=True)


@pytest.mark.parametrize("sku", ["H6199", "H8604"])
def test_a_profile_cannot_ask_for_an_unlit_edge(sku: str) -> None:
    model = _with(sku, setting=VideoSetting.RELATIVE_BRIGHTNESS)[0]
    levels = dict.fromkeys(VIDEO_ZONES, 50)
    content = {"kind": "video", "mode": "movie", "relative_brightness": levels}
    compile_content(model, content)
    with pytest.raises(EffectError, match="unknown zone"):
        compile_content(model, {**content, "relative_brightness": {**levels, "extra": 50}})
    levels[VIDEO_ZONES[0]] = 0
    with pytest.raises(EffectError, match="must be"):
        compile_content(model, content)


@pytest.mark.parametrize("read", ["video_sensitivity", "video_saturation"])
@pytest.mark.parametrize("value", [0, 101])
def test_hdmi_levels_are_limited_where_they_are_asked_for(read: Read, value: int) -> None:
    with pytest.raises(ValueError, match="invalid video"):
        intents.frames(_h8604(), intents.VideoRegister(read, value))


@pytest.mark.parametrize("box", [(True, 101, True, 3), (True, 50, True, 11), (True, 50, False, 0)])
def test_hdmi_box_light_is_limited_where_it_is_asked_for(box: tuple[bool, int, bool, int]) -> None:
    with pytest.raises(ValueError, match="invalid video"):
        intents.frames(_h8604(), intents.VideoRegister("hdmi_box_light", box))


def test_reported_video_sound_goes_back_where_the_lamp_does_not_offer_it() -> None:
    silent = [
        model
        for model in MODELS["H6199"].variants
        if Capability.VIDEO in model.capabilities and model.video is not None and not model.video.sound_effects
    ]
    assert silent
    for model in silent:
        reported = _fields(model, 5, 0, 1, 0, 50, 1, 20, 30)
        resumed = intents.resumed(model, reported["mode"], reported.get)
        assert isinstance(resumed, intents.VideoIntent)
        assert intents.frames(model, resumed) == [frame(0x33, 5, 0, 1, 0, 50, 1, 20, 30)]
        profile = compile_content(model, {"kind": "video", "mode": "movie", "sound_effects_softness": 37})
        with pytest.raises(ValueError, match="does not support video sound_effects"):
            intents.frames(model, profile.intent)
        with pytest.raises(ValueError, match="does not support video sound_effects"):
            intents.frames(model, intents.VideoIntent("movie", sound_effects=True))


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
@pytest.mark.parametrize("level", [100, 101, 255])
async def test_effect_off_works_whatever_section_level_was_reported(hass, lamp, setup_entry, level: int) -> None:
    lamp.segments = [(level, colour) for _level, colour in lamp.segments]
    device = (await setup_entry("H617A")).runtime_data.device
    await device.refresh()
    snapshot = device.static_snapshot()
    assert snapshot is not None
    lamp.segments = [(10, colour) for _level, colour in lamp.segments]
    assert await device.submit(intents.PutBack(snapshot))
    assert {reported for reported, _colour in lamp.segments} == {level}


@pytest.mark.parametrize("lamp", ["H6046", "H6053", "H6125", "H6144"], indirect=True)
async def test_a_section_level_reported_as_zero_is_shown_as_full(hass, lamp, setup_entry) -> None:
    lamp.segments = [(0, colour) for _level, colour in lamp.segments]
    device = (await setup_entry(lamp.speaks.model.sku)).runtime_data.device
    await device.refresh()
    snapshot = device.static_snapshot()
    assert snapshot is not None
    assert {snapshot.appearance["level", n] for n in range(1, len(lamp.segments) + 1)} == {100}


@pytest.mark.parametrize("lamp", ["H617A", "H60A6", "H7046"], indirect=True)
async def test_a_section_level_reported_as_zero_is_shown_and_put_back_as_full(hass, lamp, setup_entry) -> None:
    lamp.segments = [(0, colour) for _level, colour in lamp.segments]
    device = (await setup_entry(lamp.speaks.model.sku)).runtime_data.device
    await device.refresh()
    snapshot = device.static_snapshot()
    assert snapshot is not None
    assert {snapshot.appearance["level", n] for n in range(1, len(lamp.segments) + 1)} == {100}
    lamp.segments = [(10, colour) for _level, colour in lamp.segments]
    assert await device.submit(intents.PutBack(snapshot))
    assert {reported for reported, _colour in lamp.segments} == {100}


def test_the_fake_lamp_refuses_levels_of_the_kind_it_does_not_take() -> None:
    numbered = SIMULATED["H1771"](lamp_for("H1771"))
    plain_levels = standard_commands.section_levels([100] * 15, group=None)
    with pytest.raises(AssertionError, match="group number"):
        numbered.apply_command(parse(schema_root(numbered.speaks.model.schema).Write, plain_levels).body, plain_levels)
