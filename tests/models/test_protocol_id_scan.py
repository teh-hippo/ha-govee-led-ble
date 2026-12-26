"""A lamp may send its name before the scan response that carries its protocol ID."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from habluetooth import get_manager
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests import ADDRESS
from tests.conftest import govee_entry
from tests.fake_lamp import lamp_for

BULB = "H6008"
NAME = f"ihoment_{BULB}_EEFF"
ANSWER = {0x8802: bytes.fromhex("ec000101")}
NAME_ONLY = replace(lamp_for(BULB), name=NAME, advertised={})


def _seen(hass, manufacturer_data) -> None:
    inject_bluetooth_service_info(hass, BluetoothServiceInfo(NAME, ADDRESS, -60, manufacturer_data, {}, [], "local"))


@pytest.fixture
def scans(hass, enable_bluetooth, request):
    """Every active scan asked for; `answer` is what the lamp then sends."""
    manager = get_manager()
    asked = []

    async def scan(duration=None) -> None:
        asked.append(duration)
        if scan.answer:
            await asyncio.sleep(0)
            _seen(hass, scan.answer)

    scan.answer = getattr(request, "param", ANSWER)
    scan.asked = asked
    with patch.object(type(manager), "async_request_active_scan", lambda _self, duration=None: scan(duration)):
        yield scan


async def _finish_discovery(hass, scans) -> None:
    """A lamp in range starts a discovery flow, which may scan first."""
    await hass.async_block_till_done(wait_background_tasks=True)
    scans.asked.clear()


async def _add_by_hand(hass):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    with patch("custom_components.ha_govee_led_ble.config_flow.async_validate_ble_connection"):
        return await hass.config_entries.flow.async_configure(flow["flow_id"], {"address": ADDRESS, "model": BULB})


async def test_discovery_scans_for_a_missing_protocol_id(hass, scans) -> None:
    _seen(hass, {})
    await hass.async_block_till_done(wait_background_tasks=True)
    (flow,) = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert flow["step_id"] == "bluetooth_confirm"
    assert len(scans.asked) == 1


@pytest.mark.parametrize("scans", [None], indirect=True)
async def test_discovery_scans_once_for_a_lamp_that_never_answers(hass, scans) -> None:
    for data in ({}, {1: b"\x01"}, {1: b"\x02"}):
        _seen(hass, data)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert len(scans.asked) == 1
    _seen(hass, ANSWER)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN)


@pytest.mark.parametrize("scans", [None], indirect=True)
async def test_discovery_does_not_scan_for_an_id_the_name_rules_out(hass, scans) -> None:
    info = BluetoothServiceInfo("GVH6125AABB", ADDRESS, -60, {}, {}, [], "local")
    inject_bluetooth_service_info(hass, info)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not scans.asked


@pytest.mark.parametrize("answers", [True, False])
async def test_manual_setup_scans_for_a_missing_protocol_id(hass, scans, answers) -> None:
    answer, scans.answer = scans.answer, None  # discovery gives up first
    _seen(hass, {})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    if answers:
        scans.answer = answer
    result = await _add_by_hand(hass)
    if answers:
        assert (result["type"], result.get("errors")) == (FlowResultType.FORM, None)
        assert result["step_id"] == "effect_studio"
    else:
        assert result["errors"] == {"base": "missing_protocol_id"}


async def test_reconfigure_scans_for_a_missing_protocol_id(hass, scans) -> None:
    entry = govee_entry(BULB)
    entry.add_to_hass(hass)
    _seen(hass, {})
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"model": BULB})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")


@pytest.mark.parametrize(("scans", "lamp"), [(None, NAME_ONLY)], indirect=True)
async def test_startup_scans_before_choosing_a_controller(hass, scans, lamp, setup_entry) -> None:
    await _finish_discovery(hass, scans)
    scans.answer = ANSWER
    entry = await setup_entry(BULB)
    assert entry.state is ConfigEntryState.LOADED, entry.reason
    assert len(scans.asked) == 1


async def test_a_received_protocol_id_needs_no_scan(hass, scans) -> None:
    _seen(hass, scans.answer)
    await hass.async_block_till_done(wait_background_tasks=True)
    (flow,) = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert flow["step_id"] == "bluetooth_confirm"
    assert not scans.asked


async def test_an_unsupported_protocol_id_needs_no_scan(hass, scans) -> None:
    _seen(hass, {0x8802: bytes.fromhex("ec000909")})
    await hass.async_block_till_done(wait_background_tasks=True)
    result = await _add_by_hand(hass)
    assert result["errors"] == {"base": "unsupported_protocol_id"}
    assert not scans.asked


@pytest.mark.parametrize(("scans", "lamp"), [(None, NAME_ONLY)], indirect=True)
async def test_startup_uses_a_protocol_id_heard_by_another_scanner(hass, scans, lamp, setup_entry) -> None:
    """The preferred scanner may hold only the name."""
    await _finish_discovery(hass, scans)
    preferred = bluetooth.async_last_service_info(hass, ADDRESS, connectable=True)
    other = SimpleNamespace(
        scanner=SimpleNamespace(source="other"), advertisement=SimpleNamespace(manufacturer_data=ANSWER)
    )
    with patch.object(bluetooth, "async_scanner_devices_by_address", return_value=[other]):
        entry = await setup_entry(BULB)
    assert preferred is not None and not preferred.manufacturer_data
    assert entry.state is ConfigEntryState.LOADED, entry.reason
    assert not scans.asked


@pytest.mark.parametrize("sku", MODELS)
@pytest.mark.parametrize("prefix", ["ihoment_", "Govee_", "Minger_", "GBK_", "GV"])
def test_setup_never_waits_for_an_id_it_would_ignore(sku, prefix) -> None:
    model = MODELS[sku]
    name = f"{prefix}{sku}_EEFF"
    for pair in model.identity.protocol_ids:
        observed = model.identity.observe(sku, name, frozenset({pair}), known=False)
        if observed is not None and not observed.ids:
            assert not model.awaits_protocol_id(name)
