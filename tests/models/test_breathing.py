"""Guided breathing programmes are uploaded whole, started, and left for the lamp to play."""

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.intents import RunAction, frames
from tests.conftest import call
from tests.fake_lamp import ADDRESS, frame, lamp_for
from tests.identified import resolve_for

START, STOP = frame(0x33, 0x05, 0x20, 0x01), frame(0x33, 0x05, 0x20, 0x02)
BREATHING = 0x70

# H607C relaxing: 80 %, 15 rounds of 19.6 s in 5 minutes, light kept on, inhale 4 s, hold 7 s, exhale 8 s.
H607C_RELAXING = bytes.fromhex(
    "3800 50 0f00 0a 01 01 01 03"
    "1000 01 04 0000 02 faf096 ffaa00 0000000000"
    "0d00 02 07 0000 01 1c9bff 0000000000"
    "0d00 03 08 0000 01 14ffb2 0000000000"
)
# H6022 balance: 18 rounds of 16.6 s, and a second hold after the exhale.
H6022_BALANCE = bytes.fromhex(
    "4700 50 1200 0a 01 01 02 04"
    "1000 01 04 0000 02 00ffc8 ffff00 0000000000"
    "0d00 02 04 0000 01 0096ff 0000000000"
    "0d00 03 04 0000 01 00ff23 0000000000"
    "0d00 02 04 0000 01 0096ff 0000000000"
)


@pytest.mark.parametrize(
    ("sku", "action", "body"),
    [("H607C", "start_relaxing_breathing", H607C_RELAXING), ("H6022", "start_balance_breathing", H6022_BALANCE)],
)
def test_a_programme_is_uploaded_and_then_started(sku, action, body) -> None:
    *upload, start = frames(resolve_for(MODELS[sku]), RunAction(action))

    (_end, envelope) = next(uploads(upload))
    assert envelope[2:].startswith(bytes((BREATHING,)) + body)
    assert not any(envelope[3 + len(body) :])
    assert start == START


@pytest.mark.parametrize("sku", ["H607C", "H6022"])
def test_each_programme_fills_five_minutes_with_whole_rounds(sku) -> None:
    model = resolve_for(MODELS[sku])
    rounds = {
        name: next(uploads(frames(model, RunAction(f"start_{name}_breathing"))[:-1]))[1][6]
        for name in ("relaxing", "balance", "focus", "quick")
    }

    assert rounds == {"relaxing": 15, "balance": 18, "focus": 21, "quick": 31}
    assert frames(model, RunAction("stop_breathing")) == [STOP]


@pytest.mark.parametrize("lamp", [lamp_for("H607C"), lamp_for("H6022")], indirect=True, ids=["H607C", "H6022"])
async def test_the_buttons_start_and_stop_it(hass, setup_entry, lamp) -> None:
    await setup_entry(lamp.speaks.model.sku)
    registry = er.async_get(hass)

    for name, command in (("start_quick_breathing", START), ("stop_breathing", STOP)):
        entity_id = registry.async_get_entity_id("button", DOMAIN, f"{ADDRESS.replace(':', '').lower()}_{name}")
        await call(hass, entity_id, "press", domain="button")
        assert command in lamp.written


# H607C relaxing chosen at 1 minute and 30 %, going off at the end: 3 rounds.
H607C_CHOSEN = bytes.fromhex("3800 1e 0300 0a 00 01 01 03")


@pytest.mark.parametrize("lamp", [lamp_for("H607C")], indirect=True, ids=["H607C"])
async def test_the_next_start_uses_the_settings_kept_across_a_reload(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(lamp.speaks.model.sku)
    registry = er.async_get(hass)

    def entity(domain, name):
        return registry.async_get_entity_id(domain, DOMAIN, f"{ADDRESS.replace(':', '').lower()}_{name}")

    before = len(lamp.written)
    await call(hass, entity("number", "breathing_duration"), "set_value", domain="number", value=1)
    await call(hass, entity("switch", "breathing_light_off"), "turn_on", domain="switch")
    assert len(lamp.written) == before
    await call(hass, entity("number", "breathing_brightness"), "set_value", domain="number", value=30)
    assert frame(0x33, 0x04, 30) in lamp.written

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    lamp.written.clear()
    await call(hass, entity("button", "start_relaxing_breathing"), "press", domain="button")

    _end, envelope = next(uploads([each for each in lamp.written if each[0] == 0xA3]))
    assert envelope[3:].startswith(H607C_CHOSEN)


# H6022 relaxing with each step's colour chosen: both inhale colours become the one chosen.
H6022_CHOSEN_COLOURS = bytes.fromhex(
    "3800 1e 0300 0a 00 01 01 03"
    "1000 01 04 0000 02 010203 010203 0000000000"
    "0d00 02 07 0000 01 040506 0000000000"
    "0d00 03 08 0000 01 070809 0000000000"
)


@pytest.mark.parametrize("lamp", [lamp_for("H6022")], indirect=True, ids=["H6022"])
async def test_the_action_starts_a_programme_with_chosen_step_colours(hass, setup_entry, lamp) -> None:
    await setup_entry(lamp.speaks.model.sku)
    lamp.written.clear()

    await call(
        hass,
        f"light.govee_{lamp.speaks.model.sku.lower()}",
        "start_breathing",
        domain=DOMAIN,
        programme="relaxing",
        inhale_color=[1, 2, 3],
        hold_color=[4, 5, 6],
        exhale_color=[7, 8, 9],
        duration=1,
        brightness=30,
        light_off=True,
    )

    assert frame(0x33, 0x04, 30) in lamp.written
    _end, envelope = next(uploads([each for each in lamp.written if each[0] == 0xA3]))
    assert envelope[2:].startswith(bytes((BREATHING,)) + H6022_CHOSEN_COLOURS)
    assert START in lamp.written


def test_the_two_holds_of_balance_take_their_own_colours() -> None:
    model = resolve_for(MODELS["H6022"])
    chosen = {"hold_color": (4, 5, 6), "second_hold_color": (7, 8, 9)}

    _end, envelope = next(uploads(frames(model, RunAction("start_balance_breathing", chosen))[:-1]))
    first, second = bytes.fromhex("0204000001040506"), bytes.fromhex("0204000001070809")
    assert 0 < envelope.index(first) < envelope.index(second)

    with pytest.raises(ValueError, match="no second hold"):
        frames(model, RunAction("start_relaxing_breathing", chosen))


@pytest.mark.parametrize("lamp", [lamp_for("H607C"), lamp_for("H6022")], indirect=True, ids=["H607C", "H6022"])
@pytest.mark.parametrize(
    "asked",
    [
        {"programme": "drowsy"},
        {"programme": "relaxing", "duration": 61},
        {"programme": "relaxing", "brightness": 19},
        {"programme": "relaxing", "brightness": 0},
    ],
)
async def test_a_value_the_lamp_does_not_offer_sends_nothing(hass, setup_entry, lamp, asked) -> None:
    await setup_entry(lamp.speaks.model.sku)
    lamp.written.clear()

    with pytest.raises(ServiceValidationError):
        await call(hass, f"light.govee_{lamp.speaks.model.sku.lower()}", "start_breathing", domain=DOMAIN, **asked)

    assert not lamp.written


def test_the_lamps_own_bounds_decide_what_an_action_takes() -> None:
    model = resolve_for(MODELS["H607C"])
    with pytest.raises(ValueError, match="breathing_duration must be from 1 to 60"):
        frames(model, RunAction("start_relaxing_breathing", {"breathing_duration": 61}))
