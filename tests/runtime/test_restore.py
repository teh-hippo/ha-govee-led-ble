"""What leaving an effect writes back follows what this identity can be told."""

from dataclasses import replace

from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.runtime.intents import (
    Colour,
    ColourTemp,
    MusicIntent,
    Power,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    frames,
    restore,
)
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import InlineMusicObservation
from tests.identified import resolve_for
from tests.lamps import HVIDEO as VIDEO_MODEL
from tests.lamps import NATIVE as CEILING_MODEL

RED = (255, 0, 0)
WHOLE = resolve_for(CEILING_MODEL, firmware="1.00.41", hardware="1.04.03", protocol="1/1")
SECTIONS = resolve_for(CEILING_MODEL, firmware="1.00.41", hardware="1.04.03", protocol="1/0")
LEVELS = resolve_for(CEILING_MODEL, firmware="1.00.41", hardware="1.04.03", protocol="1/2")
VIDEO_PROTOCOL_1_1 = resolve_for(VIDEO_MODEL, firmware="1.05.00", hardware="1.00.05", protocol="1/1")


def _state(model: Resolved) -> DeviceState:
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=True)
    state.observe({"power": True, "brightness": 60})
    return state


def test_a_whole_colour_lamp_restores_its_one_colour() -> None:
    model = WHOLE
    state = _state(model)
    before = state.baseline
    state.observe({("colour", 1): RED})
    after = state.baseline
    assert before is None and after is not None
    assert restore(model, after) == [Colour(RED)]


def test_sections_without_section_brightness_restore_colours_only() -> None:
    for model in (SECTIONS, VIDEO_PROTOCOL_1_1):
        state = _state(model)
        state.observe({("colour", n): RED for n in range(1, model.segments + 1)})
        assert state.baseline is not None, model.sku
        intents = restore(model, state.baseline)
        assert intents and all(isinstance(i, SegmentColour) for i in intents)
        assert not any(isinstance(i, SegmentBrightness) for i in intents)


def test_baseline_needs_neither_power_nor_brightness() -> None:
    model = SECTIONS
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=True)
    before = state.baseline
    expected = {("colour", n): RED for n in range(1, model.segments + 1)}
    state.observe(expected)
    after = state.baseline
    assert before is None and after == expected
    assert restore(model, after) == [SegmentColour(((tuple(range(1, model.segments + 1)), RED),))]


def test_one_kelvin_goes_back_as_whole_lamp_kelvin_where_sections_take_no_kelvin() -> None:
    model = LEVELS
    state = _state(model)
    state.observe({("colour", n): RED for n in range(1, model.segments + 1)})
    state.observe({("level", n): 100 for n in range(1, model.segments + 1)})
    state.delivered({("colour", n): 4000 for n in range(1, model.segments + 1)})
    baseline = state.baseline
    assert baseline is not None
    restored = restore(model, baseline)
    assert restored[0] == ColourTemp(4000) and not any(isinstance(i, SegmentColourTemp) for i in restored)


def test_a_whole_lamp_kelvin_report_stays_kelvin() -> None:
    model = WHOLE
    state = _state(model)
    state.observe({("colour", 1): 4000})
    baseline = state.baseline
    assert baseline is not None
    assert restore(model, baseline) == [ColourTemp(4000)]


def test_mixed_kelvin_and_rgb_restore_as_groups_when_only_whole_lamp_kelvin_is_available() -> None:
    model = LEVELS
    white = model.commands.kelvin(4000)[1]
    restored = restore(model, {("colour", 1): 4000, ("colour", 2): RED, ("colour", 3): white})
    assert restored == [SegmentColour((((1, 3), white),)), SegmentColour((((2,), RED),))]


def test_direct_and_music_power_follow_the_resolved_writer() -> None:
    model = VIDEO_PROTOCOL_1_1
    commands = model.commands
    standard = commands.writers.power
    light = replace(model.light, power=lambda on: standard(not on))
    alternate = replace(
        model, declarations=tuple(light if item is model.light else item for item in model.declarations)
    )
    for on in (True, False):
        assert frames(alternate, Power(on)) == [standard(not on)]
    music = MusicIntent("rhythm")
    assert frames(alternate, music) == [standard(False), *frames(model, music)[1:]]
    assert frames(alternate, replace(music, power_on=False)) == frames(model, music)[1:]


def test_inline_music_detail_belongs_to_one_mode_observation_and_resolved_identity() -> None:
    model = SECTIONS
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    observed = InlineMusicObservation(37, RED)
    mode = {"mode": ("music", 0)}
    state.observe(mode, observed)
    state.observe({"brightness": 60})

    def current_detail() -> InlineMusicObservation | None:
        return state.inline_music

    assert current_detail() == observed
    state.finish(state.request(mode))
    assert current_detail() is None
    state.observe(mode, observed)
    assert current_detail() == observed
    state.observe(mode)
    assert current_detail() is None
    state.observe(mode, observed)
    model = resolve_for(CEILING_MODEL, firmware="1.00.42", hardware="1.04.03")
    assert current_detail() is None
    assert not state.mode_current
    state.observe(mode)
    assert state.mode_current
