"""Discovery and protocol repairs for shipped controllers."""

from dataclasses import replace
from unittest.mock import patch

import pytest
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import DOMAIN
from tests.conftest import call
from tests.fake_lamp import ADDRESS, lamp_for
from tests.studio_client import saved


@pytest.mark.parametrize(
    ("sku", "data"),
    [
        ("H605C", {0x8803: bytes.fromhex("ec000102")}),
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
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "not_supported")


@pytest.mark.parametrize("lamp", [replace(lamp_for("H6022"), advertised={})], indirect=True)
@pytest.mark.parametrize("effect", [None, "Glow"])
async def test_a_changed_identity_reloads_after_the_whole_action(
    hass, setup_entry, lamp, hass_ws_client, effect
) -> None:
    await setup_entry("H6022")
    if effect:
        content = {"kind": "palette", "family": 0, "variant": 0, "speed": 50, "palette": [[0, 0, 255], [255, 0, 0]]}
        await saved(await hass_ws_client(hass), effect, content)
    data = {0x8803: bytes.fromhex("ec000b01")}
    inject_bluetooth_service_info(hass, BluetoothServiceInfo(lamp.speaks.name, ADDRESS, -60, data, {}, [], "local"))
    await hass.async_block_till_done()
    written = []
    extra = {"effect": effect} if effect else {}
    with patch.object(
        hass.config_entries, "async_schedule_reload", side_effect=lambda _: written.append(len(lamp.written))
    ):
        await call(hass, "light.govee_h6022", brightness=128, **extra)
        await hass.async_block_till_done()
    assert lamp.brightness == 50
    assert written == [len(lamp.written)]


@pytest.mark.parametrize("lamp", [replace(lamp_for("H6022"), advertised={})], indirect=True)
@pytest.mark.parametrize("command", [True, False])
async def test_first_unlisted_advertisement_after_setup_creates_repair(hass, setup_entry, lamp, command) -> None:
    entry = await setup_entry("H6022")
    issue_id = f"unlisted_protocol_id_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    data = {0x8803: bytes.fromhex("ec000b01")}
    inject_bluetooth_service_info(hass, BluetoothServiceInfo(lamp.speaks.name, ADDRESS, -60, data, {}, [], "local"))
    await hass.async_block_till_done()
    if command:
        await call(hass, "light.govee_h6022", brightness=128)
    else:
        await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None and issue.translation_placeholders is not None
    assert issue.translation_placeholders["protocol_id"] == "11/1"
