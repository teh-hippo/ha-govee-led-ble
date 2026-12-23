"""An HPAGES through HA, for each identity: the lamp only answers the segment page layout it speaks."""

from dataclasses import replace
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_ON

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.converters import BrightnessRegister
from tests.conftest import call, setup_loaded
from tests.fake_lamp import WHITE, Domain, Lamp, Speaks
from tests.lamps import HPAGES as MODEL
from tests.lamps import STANDARD_CONFIRM, Capability, Read

ENTITY = "light.govee_hpages"
NAME = "ihoment_HPAGES_EEFF"
RED = (255, 0, 0)
# Manufacturer data keyed as HA keys it: company 0x88vv (broadcast version vv), then magic, type u2be, code.
THREE_PER_PAGE = Speaks(MODEL, NAME, b"1.06.00", b"1.00.02", "segments", 3, {0x8803: bytes.fromhex("ec000201")})
# As an owner's lamp reported itself (architecture §3.1, the labelled deviation).
FOUR_PER_PAGE = Speaks(MODEL, NAME, b"1.00.11", b"3.08.01", "segments", 4, {0x8803: bytes.fromhex("ec000301")})
# An older lamp, read as every HPAGES is: broadcast version 0 carries no protocol ID.
OLDER = Speaks(MODEL, NAME, b"1.05.00", b"1.00.01", "segments", 3, {0x8800: bytes.fromhex("ec000201")})
_BRIGHTNESS_REGISTER = BrightnessRegister(6, 254)
SCALED_MODEL = replace(
    MODEL,
    commands=replace(MODEL.commands, brightness=_BRIGHTNESS_REGISTER.to_wire),
    status=replace(MODEL.status, brightness_reply=_BRIGHTNESS_REGISTER.from_wire),
)
SCALED_LAMP = replace(THREE_PER_PAGE, model=SCALED_MODEL)
KELVIN_MODEL = replace(
    MODEL,
    confirm={**STANDARD_CONFIRM, Capability.COLOUR_TEMP: Read.SEGMENTS},
)
KELVIN_LAMP = replace(THREE_PER_PAGE, model=KELVIN_MODEL)
LAMPS = pytest.mark.parametrize(
    "lamp",
    [
        pytest.param(THREE_PER_PAGE, id="three-per-page"),
        pytest.param(FOUR_PER_PAGE, id="four-per-page"),
        pytest.param(OLDER, id="older"),
    ],
    indirect=True,
)


def _pages_read(lamp: Lamp) -> set[int]:
    return {data[1] for data in lamp.written if data[1] in (Domain.segments, Domain.colour_segments)}


@LAMPS
async def test_setup_reads_every_segment_in_the_layout_the_lamp_speaks(hass, setup_entry, lamp) -> None:
    lamp.power = True
    lamp.segments = [(n * 5, (n, 2 * n, 3 * n)) for n in range(1, MODEL.segments + 1)]
    await setup_loaded(setup_entry, MODEL)

    state = hass.states.get(ENTITY)
    assert state.state == STATE_ON
    assert _pages_read(lamp) == {Domain.segments}
    assert state.attributes["segment_colors"] == [list(rgb) for _level, rgb in lamp.segments]
    assert state.attributes["segment_brightness"] == [level for level, _rgb in lamp.segments]
    assert state.attributes["segment_state_source"] == "observed"


@LAMPS
async def test_segment_colour_and_brightness_are_confirmed(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, MODEL)

    state = await call(hass, ENTITY, "set_segment_color", domain=DOMAIN, segments=["1", "15"], color=list(RED))
    assert [rgb for _level, rgb in lamp.segments] == [RED, *[WHITE] * 13, RED]
    assert state.attributes["segment_colors"][::14] == [list(RED)] * 2
    assert "unconfirmed_state_fields" not in state.attributes

    state = await call(hass, ENTITY, "set_segment_brightness", domain=DOMAIN, segments=["2"], brightness=30)
    assert lamp.segments[1][0] == 30
    assert "unconfirmed_state_fields" not in state.attributes


@pytest.mark.parametrize("lamp", [KELVIN_LAMP], indirect=True)
async def test_kelvin_write_is_confirmed_by_segment_readback(hass, setup_entry, lamp) -> None:
    lamp.power = True
    with patch.dict(MODELS, {KELVIN_MODEL.sku: KELVIN_MODEL}):
        await setup_loaded(setup_entry, KELVIN_MODEL)

        state = await call(hass, ENTITY, color_temp_kelvin=2500)

    assert _pages_read(lamp) == {Domain.segments}
    expected = KELVIN_MODEL.commands.kelvin(2500)[1]
    assert [colour for _level, colour in lamp.segments] == [expected] * len(lamp.segments)
    assert "unconfirmed_state_fields" not in state.attributes


@pytest.mark.parametrize("lamp", [SCALED_LAMP], indirect=True)
@pytest.mark.parametrize("brightness", [0, 1, 50, 100])
@pytest.mark.parametrize("selection", ["first", "all"])
async def test_segment_brightness_uses_raw_percent_with_scaled_whole_brightness(
    hass, setup_entry, lamp, brightness: int, selection: str
) -> None:
    lamp.power = True
    segments = ["1"] if selection == "first" else [str(n) for n in range(1, MODEL.segments + 1)]
    with patch.dict(MODELS, {SCALED_MODEL.sku: SCALED_MODEL}):
        await setup_loaded(setup_entry, SCALED_MODEL)
        state = await call(
            hass, ENTITY, "set_segment_brightness", domain=DOMAIN, segments=segments, brightness=brightness
        )

    expected = [brightness if str(n) in segments else 100 for n in range(1, MODEL.segments + 1)]
    assert [level for level, _rgb in lamp.segments] == expected
    assert state.attributes["segment_brightness"] == expected
    assert "unconfirmed_state_fields" not in state.attributes


@LAMPS
@pytest.mark.parametrize("effect", ["Afternoon", "Separation"])
async def test_scene_and_music_run_and_read_back(hass, setup_entry, lamp, effect: str) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, MODEL)

    state = await call(hass, ENTITY, effect=effect)

    assert lamp.mode is not None
    assert state.attributes["effect"] == effect
    assert "unconfirmed_state_fields" not in state.attributes
