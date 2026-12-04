"""An H618A through HA, for each identity whose segment pages differ: the lamp only answers the layout it speaks."""

import pytest
from homeassistant.const import STATE_ON
from homeassistant.core import State

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.h618a import MODEL
from tests.fake_lamp import WHITE, Domain, Lamp, Speaks

ENTITY = "light.govee_h618a"
NAME = "ihoment_H618A_EEFF"
RED = (255, 0, 0)
# Manufacturer data keyed as HA keys it: company 0x88vv (broadcast version vv), then magic, type u2be, code.
THREE_PER_PAGE = Speaks(MODEL, NAME, b"1.06.00", b"1.00.02", "segments", 3, {0x8803: bytes.fromhex("ec000201")})
# As an owner's lamp reported itself (architecture §3.1, the labelled deviation).
FOUR_PER_PAGE = Speaks(MODEL, NAME, b"1.00.11", b"3.08.01", "segments", 4, {0x8803: bytes.fromhex("ec000301")})
# An older lamp: broadcast version 0 carries no protocol ID.
COLOUR_ONLY = Speaks(MODEL, NAME, b"1.05.00", b"1.00.01", "colour_segments", 4, {0x8800: bytes.fromhex("ec000201")})
LAMPS = pytest.mark.parametrize(
    "lamp",
    [
        pytest.param(THREE_PER_PAGE, id="three-per-page"),
        pytest.param(FOUR_PER_PAGE, id="four-per-page"),
        pytest.param(COLOUR_ONLY, id="colour-only"),
    ],
    indirect=True,
)


async def _setup(setup_entry) -> None:
    entry = await setup_entry(title="Govee H618A", data={"model": MODEL.sku})
    assert entry.state.value == "loaded", entry.reason


async def _call(hass, domain: str, service: str, **data) -> State:
    await hass.services.async_call(domain, service, {"entity_id": ENTITY, **data}, blocking=True)
    await hass.async_block_till_done()
    return hass.states.get(ENTITY)


def _pages_read(lamp: Lamp) -> set[int]:
    return {data[1] for data in lamp.written if data[1] in (Domain.segments, Domain.colour_segments)}


@LAMPS
async def test_setup_reads_every_segment_in_the_layout_the_lamp_speaks(hass, setup_entry, lamp) -> None:
    lamp.power = True
    lamp.segments = [(n * 5, (n, 2 * n, 3 * n)) for n in range(1, MODEL.commands.segments + 1)]
    await _setup(setup_entry)

    state = hass.states.get(ENTITY)
    assert state.state == STATE_ON
    assert _pages_read(lamp) == {Domain[lamp.speaks.pages]}
    assert state.attributes["segment_colors"] == [list(rgb) for _level, rgb in lamp.segments]
    has_levels = lamp.speaks.pages == "segments"
    assert state.attributes["segment_brightness"] == ([level for level, _rgb in lamp.segments] if has_levels else None)
    assert state.attributes["segment_state_source"] == "observed"


@LAMPS
async def test_segment_colour_and_brightness_are_confirmed(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await _setup(setup_entry)

    state = await _call(hass, DOMAIN, "set_segment_color", segments=["1", "15"], color=list(RED))
    assert [rgb for _level, rgb in lamp.segments] == [RED, *[WHITE] * 13, RED]
    assert state.attributes["segment_colors"][::14] == [list(RED)] * 2
    assert "unconfirmed_state_fields" not in state.attributes

    state = await _call(hass, DOMAIN, "set_segment_brightness", segments=["2"], brightness=30)
    assert lamp.segments[1][0] == 30
    assert "unconfirmed_state_fields" not in state.attributes  # pages or, colour-only, the acknowledgement


@LAMPS
@pytest.mark.parametrize("effect", ["Afternoon", "Separation"])
async def test_scene_and_music_run_and_read_back(hass, setup_entry, lamp, effect: str) -> None:
    lamp.power = True
    await _setup(setup_entry)

    state = await _call(hass, "light", "turn_on", effect=effect)

    assert lamp.mode is not None
    assert state.attributes["effect"] == effect
    assert "unconfirmed_state_fields" not in state.attributes
