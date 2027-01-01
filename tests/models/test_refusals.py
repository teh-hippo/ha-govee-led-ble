"""Changes a lamp's present state refuses: the control stays usable, and nothing is sent."""

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.refusals import BlockedError, allow
from tests.conftest import call
from tests.fake_lamp import ADDRESS
from tests.identified import resolve_for

_ADDR = ADDRESS.replace(":", "").lower()
_WHITE = (255, 213, 161)  # 4000 K
_RED = (255, 0, 0)


def _colours(*shown: object):
    return lambda key: shown[key[1] - 1] if key[0] == "colour" else None


@pytest.mark.parametrize(
    ("sku", "shown", "picked", "refused"),
    [
        ("H612A", (4000, _WHITE), (1,), True),
        ("H612A", (4000, _RED), (1,), False),
        ("H612A", (2000, 2000), (1,), False),  # whites outside 2700 to 6500
        ("H6072", (_WHITE, _RED), (2,), True),
        ("H6076", (_WHITE, _RED), (2,), True),
        ("H6072", (_RED, _RED), (2,), False),
        ("H607C", (4000, 4000), (1,), True),
        ("H607C", (4000, 2700), (1,), False),
        ("H6020", (_WHITE, _WHITE), (1,), True),
        ("H6020", (_WHITE, _RED), (1,), False),
        ("H61E5", (_WHITE, _RED), (1,), True),
        ("H61E5", (_WHITE, _RED), (2,), False),
    ],
)
def test_segment_brightness_is_refused_on_white_as_each_lamp_does(sku, shown, picked, refused) -> None:
    model = resolve_for(MODELS[sku])
    every = (*shown, *([shown[-1]] * model.segments))[: model.segments]
    change = intents.SegmentBrightness(picked, 30)
    if refused:
        with pytest.raises(BlockedError):
            allow(model, [change], _colours(*every))
    else:
        allow(model, [change], _colours(*every))


@pytest.mark.parametrize("lamp", ["H6076"], indirect=True)
async def test_a_refused_brightness_sends_nothing_and_leaves_the_light_usable(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_entry("H6076")
    main = er.async_get(hass).async_get_entity_id("light", DOMAIN, _ADDR)
    assert main
    await call(hass, main, color_temp_kelvin=4000)
    lamp.written.clear()
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, main, "set_segment_brightness", domain=DOMAIN, segments=[1], brightness=30)
    assert error.value.translation_placeholders == {
        "reason": "Segment brightness can't be changed while any segment shows white."
    }
    assert not lamp.written
    assert hass.states.get(main).state == "on"


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_segments_of_a_part_that_is_off_are_refused(hass, setup_entry, lamp) -> None:
    lamp.power, lamp.parts = True, [True, False]
    await setup_entry("H607C")
    main = er.async_get(hass).async_get_entity_id("light", DOMAIN, _ADDR)
    assert main
    lamp.written.clear()
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, main, "set_segment_color", domain=DOMAIN, segments=[1, 9], color=list(_RED))
    assert error.value.translation_placeholders == {"reason": "Turn the base on to change its segments."}
    assert not lamp.written
    await call(hass, main, "set_segment_color", domain=DOMAIN, segments=[1, 8], color=list(_RED))
    assert lamp.written


def test_a_part_switched_on_by_the_same_action_takes_its_segments() -> None:
    model = resolve_for(MODELS["H607C"])
    paint = intents.SegmentColour((((9,), _RED),))
    off = {("part", 1): False}.get
    with pytest.raises(BlockedError):
        allow(model, [paint], off)
    allow(model, [intents.PartPower("base", True), paint], off)


@pytest.mark.parametrize("setting", ["speaker_pairing", "shield_mode"])
def test_speaker_settings_are_refused_while_the_speaker_is_off(setting) -> None:
    model = resolve_for(MODELS["H6020"])
    with pytest.raises(BlockedError, match=r"Turn on the Bluetooth speaker first\."):
        allow(model, [intents.SetRegister(setting, 1)], {"bluetooth_speaker": 0}.get)
    allow(model, [intents.SetRegister(setting, 1)], {"bluetooth_speaker": 1}.get)
    allow(model, [intents.SetRegister("bluetooth_speaker", 1)], {"bluetooth_speaker": 0}.get)


@pytest.mark.parametrize(
    ("sound_now", "sound_asked", "level", "refused"),
    [
        (True, True, 25, True),
        (True, None, 25, True),
        (True, True, 50, False),  # the sensitivity the lamp already has
        (True, False, 25, False),
        (False, True, 25, False),
    ],
)
def test_sensitivity_is_refused_while_sound_effects_is_on(sound_now, sound_asked, level, refused) -> None:
    model = resolve_for(MODELS["H8604"])
    shown = {"video_sound_effects": sound_now, "video_sensitivity": 50}.get
    change = intents.VideoIntent(
        "movie", sound_effects=sound_asked, settings=(intents.VideoRegister("video_sensitivity", level),)
    )
    if refused:
        with pytest.raises(BlockedError, match=r"Turn off Sound Effects to change Sensitivity\."):
            allow(model, [change], shown)
    else:
        allow(model, [change], shown)


@pytest.mark.parametrize("lamp", ["H8604"], indirect=True)
async def test_sensitivity_is_refused_from_what_the_lamp_reports(hass, setup_entry, lamp) -> None:
    lamp.power, lamp.mode = True, bytes([0, 0, 9, 50, 1, 2, 50])  # video, with sound effects on
    entry = await setup_entry("H8604")
    change = intents.VideoIntent("movie", whole_screen=True, settings=(intents.VideoRegister("video_sensitivity", 25),))
    lamp.written.clear()
    with pytest.raises(BlockedError):
        await entry.runtime_data.submit(change)
    assert not lamp.written
