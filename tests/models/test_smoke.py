"""A thin Home Assistant smoke check for every shipped model."""

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import State
from pytest_homeassistant.common import mock_restore_cache_with_extra_data

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Capability, WhiteBalanceScale
from tests.conftest import call


@pytest.mark.parametrize(("model", "lamp"), [(model, model.sku) for model in MODELS.values()], indirect=["lamp"])
async def test_every_model_sets_up_controls_and_unloads(hass, setup_entry, model, lamp) -> None:
    if model.video and model.video.white_balance is WhiteBalanceScale.DIRECT_POSITION:
        lamp.white_balance_position = bytes([37])  # simulated observed state, not a model default
    entry = await setup_entry(model.sku)
    entity = f"light.govee_{model.sku.lower()}"
    resolved = entry.runtime_data.resolved

    state = await call(hass, entity)
    assert state.state == STATE_ON and not state.attributes.get("assumed_state")
    if resolved.restorable:
        assert state.attributes["segment_state_source"] == "observed"
    if Capability.RGB in resolved.capabilities:
        assert not (await call(hass, entity, rgb_color=[255, 0, 0])).attributes.get("assumed_state")
    if Capability.COLOUR_TEMP in resolved.capabilities:
        kelvin = resolved.commands.kelvin.display_bounds[0]
        assert not (await call(hass, entity, color_temp_kelvin=kelvin)).attributes.get("assumed_state")
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        resolved = entry.runtime_data.resolved
        state = hass.states.get(entity)
        assert state is not None and not state.attributes.get("assumed_state")
        if resolved.restorable:
            assert state.attributes["segment_state_source"] == "observed"
            assert state.attributes["color_temp_kelvin"] == kelvin
    if entries := [e.display_label for e in entry.runtime_data.effect_entries() if e.source != "saved"]:
        state = await call(hass, entity, effect=entries[0])
        assert not state.attributes.get("assumed_state") and state.attributes.get("effect") == entries[0]
        if resolved.restorable:
            state = await call(hass, entity, effect="off")
            assert not state.attributes.get("assumed_state") and state.attributes.get("effect") == "off"
    assert (await call(hass, entity, "turn_off")).state == STATE_OFF
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_translated_kelvin_survives_a_restart(hass, setup_entry, lamp) -> None:
    entry = await setup_entry("H6072")
    entity = "light.govee_h6072"
    attrs = hass.states.get(entity).attributes
    assert (attrs["min_color_temp_kelvin"], attrs["max_color_temp_kelvin"]) == (2200, 6500)
    for requested, command, shown in ((2200, 2000, 2200), (6500, 9000, 6500), (4350, 5500, 4400)):
        state = await call(hass, entity, color_temp_kelvin=requested)
        assert lamp.kelvin == command
        assert state.attributes["color_temp_kelvin"] == shown

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(entity).attributes["color_temp_kelvin"] == 4400


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_uniform_segment_kelvin_survives_a_restart(hass, setup_entry, lamp) -> None:
    entry = await setup_entry("H6072")
    entity = "light.govee_h6072"
    await call(hass, entity, color_temp_kelvin=4400)
    state = await call(
        hass, entity, "set_segment_color_temp", domain=DOMAIN, segments=list(range(1, 9)), color_temp_kelvin=4350
    )
    assert lamp.kelvin == 5500
    assert state.attributes["color_temp_kelvin"] == 4400
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    attrs = hass.states.get(entity).attributes
    assert (attrs["color_mode"], attrs["color_temp_kelvin"]) == (ColorMode.COLOR_TEMP, 4400)


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_restore_legacy_command_kelvin(hass, setup_entry, lamp) -> None:
    entity = "light.govee_h6072"
    lamp.power = True
    lamp.segments = [(100, (255, 238, 222))] * 8
    attributes = {"color_mode": "color_temp", "color_temp_kelvin": 5500}
    mock_restore_cache_with_extra_data(hass, [(State(entity, STATE_ON, attributes), attributes)])
    await setup_entry("H6072")
    assert hass.states.get(entity).attributes["color_temp_kelvin"] == 4400
