"""What leaving an effect writes back follows what this identity can be told."""

from collections.abc import Mapping
from dataclasses import replace

from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    ColourTemp,
    Intent,
    MusicIntent,
    Power,
    PutBack,
    SegmentColour,
    Snapshot,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import FieldKey, InlineMusicObservation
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
    state.observe({"power": True, "mode": ("static", 0), "brightness": 60, BRIGHTNESS_NUMBER: 60})
    return state


def _sent(model: Resolved, held: Mapping[FieldKey, object]) -> list[bytes]:
    return frames(model, PutBack(Snapshot(held)))


def _asked(model: Resolved, *asked: Intent) -> list[bytes]:
    return [packet for intent in asked for packet in frames(model, intent)]


def test_a_whole_colour_lamp_restores_its_one_colour() -> None:
    model = WHOLE
    state = _state(model)
    before = state.baseline
    state.observe({("colour", 1): RED})
    after = state.baseline
    assert before is None and after is not None
    assert _sent(model, after) == _asked(model, Brightness(60), Colour(RED))


def test_sections_without_section_brightness_restore_colours_only() -> None:
    for model in (SECTIONS, VIDEO_PROTOCOL_1_1):
        state = _state(model)
        state.observe({("colour", n): RED for n in range(1, model.segments + 1)})
        assert state.baseline is not None, model.sku
        every = tuple(range(1, model.segments + 1))
        assert _sent(model, state.baseline) == _asked(model, Brightness(60), SegmentColour(((every, RED),)))


def test_baseline_needs_neither_power_nor_brightness() -> None:
    model = SECTIONS
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=True)
    before = state.baseline
    expected = {("colour", n): RED for n in range(1, model.segments + 1)}
    state.observe(expected)
    after = state.baseline
    assert before is None and after == expected
    assert _sent(model, after) == _asked(model, SegmentColour(((tuple(range(1, model.segments + 1)), RED),)))


def test_a_kelvin_goes_back_as_its_look_alike_colour() -> None:
    white = WHOLE.commands.kelvin(4000)[1]
    for model in (WHOLE, LEVELS):
        held = {("colour", n): 4000 for n in range(1, model.segments + 1)}
        alike = {("colour", n): white for n in range(1, model.segments + 1)}
        assert _sent(model, held) == _sent(model, alike)
        assert _sent(model, held) != _asked(model, ColourTemp(4000))


def test_the_steady_brightness_goes_first_and_an_asked_one_replaces_it() -> None:
    model = SECTIONS
    state = _state(model)
    state.observe({("colour", n): RED for n in range(1, model.segments + 1)})
    baseline = state.baseline
    assert baseline is not None
    colour = _asked(model, SegmentColour(((tuple(range(1, model.segments + 1)), RED),)))
    assert _sent(model, baseline) == _asked(model, Brightness(60)) + colour
    assert frames(model, PutBack(Snapshot(baseline), 50)) == _asked(model, Brightness(50)) + colour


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
    assert frames(alternate, music) == frames(model, music)  # music sends no power command


def test_inline_music_detail_belongs_to_one_mode_observation_and_resolved_identity() -> None:
    model = SECTIONS
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    observed = InlineMusicObservation(37, RED, complete=True, style=0, zero_is_calm=False, forgets_colour=False)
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
