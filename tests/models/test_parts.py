"""Paired and split bar power through Home Assistant."""

from dataclasses import replace

import pytest
from homeassistant.const import STATE_ON
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from tests.conftest import call, setup_loaded
from tests.fake_lamp import ADDRESS, Domain, Speaks, frame, lamp_for

_ADDR = ADDRESS.replace(":", "").lower()


def _flow_bars(firmware: str) -> Speaks:
    lamp = lamp_for("H6053")
    model = MODELS["H6053"].resolve(
        firmware=firmware, hardware=lamp.hardware.decode(), protocol="2/1", advertised=bool(lamp.advertised)
    )
    return replace(lamp, model=model, firmware=firmware.encode(), section_count=model.segments)


BAR_LAMP = pytest.mark.parametrize(
    "lamp",
    ["H6046", _flow_bars("1.00.11"), _flow_bars("1.00.12")],
    ids=["H6046", "H6053-paired", "H6053-split"],
    indirect=True,
)


@pytest.mark.parametrize("lamp", ["H6046", _flow_bars("1.00.12")], indirect=True)
async def test_white_bar_rejects_the_whole_level_selection_but_not_master_dimming(hass, setup_entry, lamp) -> None:
    lamp.power = True
    lamp.bar_kelvin[0] = 4000
    await setup_loaded(setup_entry, lamp.speaks.model.product)
    main = er.async_get(hass).async_get_entity_id("light", DOMAIN, _ADDR)
    assert main
    other = lamp.speaks.model.segments
    lamp.written.clear()
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, main, "set_segment_brightness", domain=DOMAIN, segments=[other, 1], brightness=30)
    assert error.value.translation_key == "white_bar_brightness"
    assert not lamp.written
    await call(hass, main, "set_segment_brightness", domain=DOMAIN, segments=[other], brightness=30)
    assert lamp.segments[other - 1][0] == 30
    await call(hass, main, brightness=128)
    assert lamp.brightness == 50
    left = er.async_get(hass).async_get_entity_id("light", DOMAIN, f"{_ADDR}_left_bar")
    assert left
    await call(hass, left, rgb_color=(255, 0, 0), brightness=102)
    assert lamp.segments[0][1] == (255, 0, 0)


@BAR_LAMP
async def test_waking_one_bar_preserves_the_other_bars_fresh_state(hass, setup_entry, lamp) -> None:
    product = lamp.speaks.model.product
    lamp.power = False
    lamp.parts = [False, False]
    await setup_loaded(setup_entry, product)
    registry = er.async_get(hass)
    main = registry.async_get_entity_id("light", DOMAIN, _ADDR)
    left = registry.async_get_entity_id("light", DOMAIN, f"{_ADDR}_left_bar")
    right = registry.async_get_entity_id("light", DOMAIN, f"{_ADDR}_right_bar")
    assert main and left and right
    lamp.parts[1] = True
    lamp.written.clear()

    assert (await call(hass, left)).state == STATE_ON
    assert hass.states.get(main).state == STATE_ON
    assert hass.states.get(right).state == STATE_ON
    assert [packet[:3] for packet in lamp.written if packet[0] == 0x33] == [b"\x33\x01\x01", b"\x33\x33\x11"]


@BAR_LAMP
async def test_unknown_bar_bits_refuse_a_change_despite_a_cached_mask(hass, setup_entry, lamp) -> None:
    product = lamp.speaks.model.product
    lamp.power = True
    await setup_loaded(setup_entry, product)
    right = er.async_get(hass).async_get_entity_id("light", DOMAIN, f"{_ADDR}_right_bar")
    assert right and hass.states.get(right).state == STATE_ON
    lamp.part_mask_override = 0x91
    lamp.written.clear()

    with pytest.raises(HomeAssistantError):
        await call(hass, right, "turn_off")
    assert frame(QUERY_PREFIX, Domain.parts) in lamp.written
    assert not [packet for packet in lamp.written if packet[0] != QUERY_PREFIX]
