"""Discovery and identity changes for shipped controllers."""

from unittest.mock import patch

import pytest
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.const import STATE_ON
from homeassistant.core import State
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import mock_restore_cache_with_extra_data
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import DOMAIN
from tests.fake_lamp import ADDRESS


@pytest.mark.parametrize(
    ("sku", "data"),
    [
        ("H605C", {0x8803: bytes.fromhex("ec000103")}),
        ("H6144", {}),
        ("H6179", {}),
        ("H7046", {0x8803: bytes.fromhex("ec000901")}),
        ("H6022", {0x8803: bytes.fromhex("ec000a01"), 0x8802: bytes.fromhex("ec000b01")}),
    ],
)
async def test_discovery_rejects_protocol_conflicts_before_connecting(hass, enable_bluetooth, sku, data) -> None:
    info = BluetoothServiceInfo(f"GBK_{sku}_EEFF", ADDRESS, -60, data, {}, [], "local")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    reason = "unsupported_protocol_id" if data else "missing_protocol_id"
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, reason)


@pytest.mark.parametrize("sku", ["H6138", "H6139", "H6159", "H6181", "H6182"])
async def test_discovery_waits_for_a_complete_named_controller(hass, enable_bluetooth, sku) -> None:
    info = BluetoothServiceInfo(f"GBK_{sku}_EEFF", ADDRESS, -60, {}, {}, [], "local")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "missing_protocol_id")


@pytest.mark.parametrize("lamp", ["H6022"], indirect=True)
async def test_an_advertisement_for_other_listed_rules_reloads_the_entry(hass, setup_entry, lamp) -> None:
    entry = await setup_entry("H6022")
    written = len(lamp.written)
    data = {0x8803: bytes.fromhex("ec000201")}
    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        inject_bluetooth_service_info(hass, BluetoothServiceInfo(lamp.speaks.name, ADDRESS, -60, data, {}, [], "local"))
        await hass.async_block_till_done()
    reload.assert_called_once_with(entry.entry_id)
    assert len(lamp.written) == written


@pytest.mark.parametrize("lamp", ["H6093"], indirect=True)
async def test_a_stored_white_is_ignored_without_white_control(hass, setup_entry, lamp) -> None:
    sku = lamp.speaks.model.sku
    entity = f"light.govee_{sku.lower()}"
    attributes = {"color_mode": "color_temp", "color_temp_kelvin": 2700, "effect": "off"}
    mock_restore_cache_with_extra_data(hass, [(State(entity, STATE_ON, attributes), {})])

    await setup_entry(sku)

    assert hass.states.get(entity) is not None
