"""A thin Home Assistant smoke check for every shipped model."""

import pytest
from homeassistant.const import STATE_OFF, STATE_ON

from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests.conftest import call


@pytest.mark.parametrize(("model", "lamp"), [(model, model.sku) for model in MODELS.values()], indirect=["lamp"])
async def test_every_model_sets_up_controls_and_unloads(hass, setup_entry, model, lamp) -> None:
    entry = await setup_entry(model.sku)
    entity = f"light.govee_{model.sku.lower()}"

    assert (await call(hass, entity)).state == STATE_ON
    assert (await call(hass, entity, "turn_off")).state == STATE_OFF
    assert await hass.config_entries.async_unload(entry.entry_id)
