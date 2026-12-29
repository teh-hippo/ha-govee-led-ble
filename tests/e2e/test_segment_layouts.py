"""An HPAGES through HA, for each identity: the lamp only answers the segment page layout it speaks."""

from dataclasses import replace
from functools import partial
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_ON
from homeassistant.exceptions import ServiceValidationError

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.product import Product
from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests.conftest import call, setup_loaded
from tests.fake_lamp import WHITE, Domain, Lamp, Speaks
from tests.identified import resolve_for
from tests.lamps.pages import HPAGES, describe

ENTITY = "light.govee_hpages"
NAME = "ihoment_HPAGES_EEFF"
RED = (255, 0, 0)


def _three_per_page(product: Product) -> Speaks:
    model = resolve_for(product, protocol="2/1", firmware="1.06.00", hardware="1.00.02")
    return Speaks(model, NAME, b"1.06.00", b"1.00.02", "segments", 3, {0x8803: bytes.fromhex("ec000201")})


# Manufacturer data keyed as HA keys it: company 0x88vv (broadcast version vv), then magic, type u2be, code.
THREE_PER_PAGE = _three_per_page(HPAGES)
# As an owner's lamp reported itself (architecture §3.1, the labelled deviation).
FOUR_PER_PAGE = Speaks(
    resolve_for(HPAGES, protocol="3/1", firmware="1.00.11", hardware="3.08.01"),
    NAME,
    b"1.00.11",
    b"3.08.01",
    "segments",
    4,
    {0x8803: bytes.fromhex("ec000301")},
)
SCALED_MODEL = replace(HPAGES, describe=partial(describe, scaled=True))
SCALED_LAMP = _three_per_page(SCALED_MODEL)
KELVIN_MODEL = replace(HPAGES, describe=partial(describe, confirm_white=True))
KELVIN_LAMP = _three_per_page(KELVIN_MODEL)
LAMPS = pytest.mark.parametrize(
    "lamp",
    [
        pytest.param(THREE_PER_PAGE, id="three-per-page"),
        pytest.param(FOUR_PER_PAGE, id="four-per-page"),
    ],
    indirect=True,
)


def _pages_read(lamp: Lamp) -> set[int]:
    return {data[1] for data in lamp.written if data[1] in (Domain.segments, Domain.colour_segments)}


@LAMPS
async def test_setup_reads_every_segment_in_the_layout_the_lamp_speaks(hass, setup_entry, lamp) -> None:
    lamp.power = True
    lamp.segments = [(n * 5, (n, 2 * n, 3 * n)) for n in range(1, lamp.speaks.model.segments + 1)]
    await setup_loaded(setup_entry, HPAGES)

    state = hass.states.get(ENTITY)
    assert state.state == STATE_ON
    assert _pages_read(lamp) == {Domain.segments}
    assert state.attributes["segment_colors"] == [list(rgb) for _level, rgb in lamp.segments]
    assert state.attributes["segment_brightness"] == [level for level, _rgb in lamp.segments]
    assert state.attributes["segment_state_source"] == "observed"


@LAMPS
async def test_segment_colour_and_brightness_are_confirmed(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, HPAGES)

    state = await call(hass, ENTITY, "set_segment_color", domain=DOMAIN, segments=["1", "15"], color=list(RED))
    assert [rgb for _level, rgb in lamp.segments] == [RED, *[WHITE] * 13, RED]
    assert state.attributes["segment_colors"][::14] == [list(RED)] * 2
    assert "unconfirmed_state_fields" not in state.attributes

    state = await call(hass, ENTITY, "set_segment_brightness", domain=DOMAIN, segments=["2"], brightness=30)
    assert lamp.segments[1][0] == 30
    assert "unconfirmed_state_fields" not in state.attributes


@LAMPS
@pytest.mark.parametrize(
    ("action", "given"),
    [("set_segment_color", {"color": list(RED)}), ("set_segment_brightness", {"brightness": 30})],
)
async def test_a_section_the_lamp_does_not_have_sends_nothing(hass, setup_entry, lamp, action, given) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, HPAGES)
    lamp.written.clear()

    with pytest.raises(ServiceValidationError):
        await call(hass, ENTITY, action, domain=DOMAIN, segments=["57"], **given)

    assert not lamp.written


@pytest.mark.parametrize("lamp", [KELVIN_LAMP], indirect=True)
async def test_kelvin_write_is_confirmed_by_segment_readback(hass, setup_entry, lamp) -> None:
    lamp.power = True
    with patch.dict(MODELS, {KELVIN_MODEL.sku: KELVIN_MODEL}):
        await setup_loaded(setup_entry, KELVIN_MODEL)

        state = await call(hass, ENTITY, color_temp_kelvin=2500)

    assert _pages_read(lamp) == {Domain.segments}
    expected = KELVIN_LAMP.model.commands.kelvin(2500)[1]
    assert [colour for _level, colour in lamp.segments] == [expected] * len(lamp.segments)
    assert "unconfirmed_state_fields" not in state.attributes


@pytest.mark.parametrize("lamp", [SCALED_LAMP], indirect=True)
@pytest.mark.parametrize("brightness", [0, 1, 50, 100])
@pytest.mark.parametrize("selection", ["first", "all"])
async def test_segment_brightness_uses_raw_percent_with_scaled_whole_brightness(
    hass, setup_entry, lamp, brightness: int, selection: str
) -> None:
    lamp.power = True
    indices = range(1, lamp.speaks.model.segments + 1)
    segments = ["1"] if selection == "first" else [str(n) for n in indices]
    with patch.dict(MODELS, {SCALED_MODEL.sku: SCALED_MODEL}):
        await setup_loaded(setup_entry, SCALED_MODEL)
        state = await call(
            hass, ENTITY, "set_segment_brightness", domain=DOMAIN, segments=segments, brightness=brightness
        )

    expected = [brightness if str(n) in segments else 100 for n in indices]
    assert [level for level, _rgb in lamp.segments] == expected
    assert state.attributes["segment_brightness"] == expected
    assert "unconfirmed_state_fields" not in state.attributes


@LAMPS
@pytest.mark.parametrize("effect", ["Afternoon", "Separation"])
async def test_scene_and_music_run_and_read_back(hass, setup_entry, lamp, effect: str) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, HPAGES)

    state = await call(hass, ENTITY, effect=effect)

    assert lamp.mode is not None
    assert state.attributes["effect"] == effect
    assert "unconfirmed_state_fields" not in state.attributes
