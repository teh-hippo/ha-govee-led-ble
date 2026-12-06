"""What leaving an effect writes back follows what this identity can be told."""

from custom_components.ha_govee_led_ble.models.h60a6 import MODEL as H60A6
from custom_components.ha_govee_led_ble.models.h6199 import MODEL as H6199
from custom_components.ha_govee_led_ble.models.vocab import Model, resolve
from custom_components.ha_govee_led_ble.runtime.intents import (
    Colour,
    ColourTemp,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    restore,
)
from custom_components.ha_govee_led_ble.runtime.state import DeviceState

RED = (255, 0, 0)


def _state(model: Model) -> DeviceState:
    state = DeviceState(lambda: model, retained_palette=True)
    state.observe({"power": True, "brightness": 60})
    return state


def test_a_whole_colour_lamp_restores_its_one_colour() -> None:
    model = resolve(H60A6, "1.00.41", "1.04.03", (1, 1))
    state = _state(model)
    before = state.baseline
    state.observe({("colour", 1): RED})
    after = state.baseline
    assert before is None and after is not None
    assert restore(model, after) == [Colour(RED)]


def test_sections_without_section_brightness_restore_colours_only() -> None:
    for model in (resolve(H60A6, "1.00.41", "1.04.03"), resolve(H6199, "1.05.00", "1.00.05", (1, 1))):
        state = _state(model)
        state.observe({("colour", n): RED for n in range(1, model.commands.segments + 1)})
        assert state.baseline is not None, model.sku
        intents = restore(model, state.baseline)
        assert intents and all(isinstance(i, SegmentColour) for i in intents)
        assert not any(isinstance(i, SegmentBrightness) for i in intents)


def test_one_kelvin_goes_back_as_whole_lamp_kelvin_where_sections_take_no_kelvin() -> None:
    model = resolve(H60A6, "1.00.41", "1.04.03", (1, 2))
    state = _state(model)
    state.observe({("colour", n): RED for n in range(1, model.commands.segments + 1)})
    state.observe({("level", n): 100 for n in range(1, model.commands.segments + 1)})
    state.delivered({("colour", n): 4000 for n in range(1, model.commands.segments + 1)})
    baseline = state.baseline
    assert baseline is not None
    restored = restore(model, baseline)
    assert restored[0] == ColourTemp(4000) and not any(isinstance(i, SegmentColourTemp) for i in restored)


def test_a_whole_lamp_kelvin_report_stays_kelvin() -> None:
    model = resolve(H60A6, "1.00.41", "1.04.03", (1, 1))
    state = _state(model)
    state.observe({("colour", 1): 4000})
    baseline = state.baseline
    assert baseline is not None
    assert restore(model, baseline) == [ColourTemp(4000)]
