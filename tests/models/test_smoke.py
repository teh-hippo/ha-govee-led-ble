"""A thin Home Assistant smoke check for every shipped model."""

import pytest
from homeassistant.const import STATE_OFF, STATE_ON

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Capability
from tests.conftest import call


@pytest.mark.parametrize(("model", "lamp"), [(model, model.sku) for model in MODELS.values()], indirect=["lamp"])
async def test_every_model_sets_up_controls_and_unloads(hass, setup_entry, model, lamp) -> None:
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
        kelvin = resolved.commands.kelvin.low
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
