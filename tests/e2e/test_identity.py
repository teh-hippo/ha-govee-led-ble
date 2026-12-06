"""Identity through HA: setup waits only for what the model needs; an action waits only for what its rules need."""

from dataclasses import replace
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_ON
from homeassistant.exceptions import HomeAssistantError

from custom_components.ha_govee_led_ble.models.catalogue import scenes
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import IdentityValue
from tests.fake_lamp import DEFAULT_SKU, Domain

ENTITY = "light.govee_h617a"
NEVER = 10**6  # replies dropped: the lamp never answers
QUICK_READ = 0.01  # seconds


@pytest.fixture
def scenes_wait_for_firmware():
    """The default lamp's model, where only scenes depend on the firmware version: setup needs only the hardware."""
    model = MODELS[DEFAULT_SKU]
    model = replace(
        model, setup_needs=frozenset({IdentityValue.HARDWARE}), pacing=replace(model.pacing, read=QUICK_READ)
    )
    with patch.dict(MODELS, {model.sku: model}):
        yield model


async def test_a_value_only_some_actions_need_does_not_hold_setup(
    hass, setup_entry, lamp, scenes_wait_for_firmware
) -> None:
    lamp.drop = {Domain.firmware: NEVER}

    entry = await setup_entry()

    assert entry.state.value == "loaded", entry.reason
    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY}, blocking=True)
    assert lamp.power
    assert hass.states.get(ENTITY).state == STATE_ON
    layered = next(name for name, scene in scenes("h617a").items() if scene.scene_format == 1)
    with pytest.raises(HomeAssistantError, match="firmware"):
        await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "effect": layered}, blocking=True)
