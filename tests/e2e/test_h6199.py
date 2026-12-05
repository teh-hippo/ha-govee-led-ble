"""An H6199 through HA: the standard language with video, scenes by identity, and power only on protocol 1/1."""

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import State

from custom_components.ha_govee_led_ble.models.h6199 import MODEL
from tests.fake_lamp import Domain, Lamp, Speaks

ENTITY = "light.govee_h6199"
NAME = "ihoment_H6199_EEFF"
# Manufacturer data keyed as HA keys it: company 0x88vv (broadcast version vv), then magic, type u2be, code.
UPLOADS = Speaks(MODEL, NAME, b"1.10.04", b"3.02.01", "segments", 4, {0x8803: bytes.fromhex("ec000201")})
NO_UPLOADS = Speaks(MODEL, NAME, b"1.05.00", b"3.00.00", "segments", 4, {0x8803: bytes.fromhex("ec000201")})
OWN_LANGUAGE = Speaks(MODEL, NAME, b"1.06.00", b"1.00.05", "colour_segments", 4, {0x8803: bytes.fromhex("ec000101")})


def _lamps(*speaks: Speaks) -> pytest.MarkDecorator:
    return pytest.mark.parametrize("lamp", speaks, indirect=True, ids=lambda s: s.firmware.decode())


async def _setup(setup_entry, **options) -> None:
    entry = await setup_entry(title="Govee H6199", data={"model": MODEL.sku}, options=options)
    assert entry.state.value == "loaded", entry.reason


async def _turn_on(hass, **data) -> State:
    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, **data}, blocking=True)
    await hass.async_block_till_done()
    return hass.states.get(ENTITY)


@_lamps(UPLOADS, NO_UPLOADS)
async def test_video_modes_are_the_default_effects_and_run(hass, setup_entry, lamp: Lamp) -> None:
    lamp.power = True
    await _setup(setup_entry)
    assert {data[1] for data in lamp.written if data[1] in (Domain.segments, Domain.colour_segments)} == {
        Domain.segments
    }
    assert hass.states.get(ENTITY).attributes["effect_list"] == ["off", "Game", "Movie"]

    state = await _turn_on(hass, effect="Game")

    assert lamp.mode is not None and lamp.mode[0] == 0  # the video selector
    assert state.attributes["effect"] == "Game"
    assert "unconfirmed_state_fields" not in state.attributes


@pytest.mark.parametrize(
    ("lamp", "listed", "missing"),
    [
        pytest.param(UPLOADS, "Dracarys", None, id="uploads"),
        pytest.param(NO_UPLOADS, "Breathe", "Dracarys", id="selector-only"),
    ],
    indirect=["lamp"],
)
async def test_scenes_follow_the_firmware(hass, setup_entry, lamp: Lamp, listed: str, missing: str | None) -> None:
    lamp.power = True
    await _setup(setup_entry, effect_categories=["scenes"])
    effects = hass.states.get(ENTITY).attributes["effect_list"]
    assert listed in effects and missing not in effects

    state = await _turn_on(hass, effect=listed)

    assert state.attributes["effect"] == listed
    assert "unconfirmed_state_fields" not in state.attributes


@_lamps(OWN_LANGUAGE)
async def test_a_lamp_with_its_own_language_is_power_only(hass, setup_entry, lamp: Lamp) -> None:
    await _setup(setup_entry)
    state = hass.states.get(ENTITY)
    assert state.attributes["supported_color_modes"] == [ColorMode.ONOFF]
    assert "effect_list" not in state.attributes

    assert (await _turn_on(hass)).state == STATE_ON
    await hass.services.async_call("light", "turn_off", {"entity_id": ENTITY}, blocking=True)
    assert hass.states.get(ENTITY).state == STATE_OFF and not lamp.power
