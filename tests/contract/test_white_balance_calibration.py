"""A calibration action and its read-only diagnostic are independent HA surfaces."""

from dataclasses import replace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity

from custom_components.ha_govee_led_ble import button, sensor
from custom_components.ha_govee_led_ble.models.actions import Action, Completion
from custom_components.ha_govee_led_ble.models.own_protocol import OwnProtocol
from custom_components.ha_govee_led_ble.models.product import Specification
from custom_components.ha_govee_led_ble.models.status import exactly_one
from custom_components.ha_govee_led_ble.models.vocab import SensorSpec
from custom_components.ha_govee_led_ble.runtime.commands import CalibrationUncertainError
from custom_components.ha_govee_led_ble.runtime.intents import RunAction
from tests.fake_lamp import ADDRESS
from tests.identified import resolve_for
from tests.lamps import HRGBIC


async def test_calibration_entities_keep_unknown_and_do_not_infer_completion(hass) -> None:
    action_spec = Specification.actions(
        Action(
            "calibrate_white_balance",
            bytes,
            completion=Completion(bool, within=30.0),
            rearranges=False,
            button=True,
            confirm_start=False,
            upload=None,
        )
    )
    diagnostic_spec = OwnProtocol(
        sensors={
            "white_balance_calibrated": SensorSpec(
                "white_balance_calibrated",
                ("calibrated", "not_calibrated"),
                state={None: None, False: "not_calibrated", True: "calibrated"}.get,
                enabled_default=True,
            )
        }
    )
    product = replace(
        HRGBIC,
        describe=lambda unit, spec, via, read: iter(
            (
                spec.light(
                    power=via.power,
                    brightness=via.percent(confirm=read.ack),
                    confirm_power=read.power,
                    power_is_on=exactly_one,
                    confirm_rgb=None,
                    confirm_white=None,
                ),
                action_spec,
                diagnostic_spec,
            )
        ),
    )
    model = resolve_for(product)
    coordinator = Mock(
        model=product, resolved=model, address=ADDRESS, available=True, last_update_success=True, chosen={}
    )
    coordinator.submit = AsyncMock(side_effect=CalibrationUncertainError())
    entry = Mock(runtime_data=coordinator)
    entities: list[Entity] = []
    await button.async_setup_entry(hass, entry, entities.extend)
    await sensor.async_setup_entry(hass, entry, entities.extend)
    action, diagnostic = entities
    assert isinstance(action, button.GoveeAction)
    assert isinstance(diagnostic, sensor.GoveeDiagnosticSensor)
    with pytest.raises(HomeAssistantError) as error:
        await action.async_press()
    assert error.value.translation_key == "calibration_uncertain"
    coordinator.submit.assert_awaited_once_with(RunAction("calibrate_white_balance"), submission=None, more=False)
    for observed, value in [(None, None), (False, "not_calibrated"), (True, "calibrated")]:
        coordinator.device.state.value.return_value = observed
        assert diagnostic.native_value == value
    coordinator.resolved = replace(model, declarations=(diagnostic_spec,))
    assert (diagnostic.available, action.available) == (True, False)
    coordinator.resolved = replace(model, declarations=(action_spec,))
    assert (diagnostic.available, action.available) == (False, True)
