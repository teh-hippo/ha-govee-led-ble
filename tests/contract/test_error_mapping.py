"""Failure contracts at the HA, Studio and storage boundaries."""

import logging
from unittest.mock import AsyncMock, patch

import pytest
from bleak.exc import BleakError
from bleak_retry_connector import BleakOutOfConnectionSlotsError
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.setup import async_setup_component
from homeassistant.util.json import SerializationError

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.coordinator import GoveeCoordinator
from custom_components.ha_govee_led_ble.effects.content import PAINTED_KIND
from custom_components.ha_govee_led_ble.models.vocab import ProtocolConflictError
from custom_components.ha_govee_led_ble.runtime.commands import (
    CalibrationUncertainError,
    DeviceCommandError,
    RejectedError,
    UnansweredError,
)
from custom_components.ha_govee_led_ble.storage import Document, StorageError
from custom_components.ha_govee_led_ble.studio import get_studio
from tests.conftest import govee_entry
from tests.fake_lamp import ADDRESS
from tests.lamps import HRGBIC
from tests.studio_client import saved, ws

LAMP_SKU = HRGBIC.sku
_PRIVATE = "internal detail"


@pytest.mark.parametrize(
    ("exception", "key"),
    [
        (RejectedError, "device_command_rejected"),
        (UnansweredError, "device_command_unanswered"),
        (CalibrationUncertainError, "calibration_uncertain"),
        (TimeoutError, "device_command_timed_out"),
        (BleakError, "device_communication_failed"),
        (ProtocolConflictError, "device_command_failed"),
    ],
)
async def test_entity_command_error_keeps_translation_and_cause(hass, setup_entry, lamp, exception, key) -> None:
    entry = await setup_entry(HRGBIC.sku)
    cause = exception(_PRIVATE)
    with (
        patch.object(entry.runtime_data.device, "submit", AsyncMock(side_effect=cause)),
        pytest.raises(HomeAssistantError) as exc,
    ):
        await hass.services.async_call(
            "light",
            "turn_off",
            {"entity_id": "light.govee_hrgbic"},
            blocking=True,
        )
    assert exc.value.translation_domain == DOMAIN
    assert exc.value.translation_key == key
    wrapped = exc.value.__cause__
    if isinstance(cause, (RejectedError, UnansweredError)):
        assert wrapped is cause
    else:
        assert wrapped is not None and wrapped.__cause__ is cause
    assert _PRIVATE not in str(exc.value)


@pytest.mark.parametrize(
    ("exception", "key"),
    [
        (BleakError, "update_communication_failed"),
        (TimeoutError, "update_timed_out"),
        (UnansweredError, "update_unanswered"),
    ],
)
async def test_coordinator_update_reports_observed_failure(hass, lamp, exception, key) -> None:
    entry = govee_entry(HRGBIC.sku)
    entry.add_to_hass(hass)
    coordinator = GoveeCoordinator(hass, entry, HRGBIC)  # not yet set up: a failed first check is reported
    speaks = lamp.speaks
    coordinator.device.advertisement(speaks.advertised, speaks.name)
    coordinator.device.identity.update({"firmware": speaks.firmware.decode(), "hardware": "1.00.05"})
    assert await async_setup_component(hass, DOMAIN, {})  # for its translated messages
    cause = exception(_PRIVATE)
    with patch.object(coordinator.device, "refresh", AsyncMock(side_effect=cause)):
        await coordinator.async_refresh()
    error = coordinator.last_exception
    assert isinstance(error, UpdateFailed)
    assert (error.translation_domain, error.translation_key) == (DOMAIN, key)
    assert HRGBIC.sku in str(error)
    assert error.__cause__ is cause
    assert _PRIVATE not in str(error)


@pytest.mark.parametrize(
    ("exception", "reported"),
    [(UnansweredError, False), (TimeoutError, False), (BleakError, False), (ProtocolConflictError, True)],
)
async def test_only_an_identity_conflict_fails_a_check_after_setup(setup_entry, lamp, exception, reported) -> None:
    coordinator = (await setup_entry(HRGBIC.sku)).runtime_data
    with patch.object(coordinator.device, "refresh", AsyncMock(side_effect=exception(_PRIVATE))):
        await coordinator.async_refresh()
    assert coordinator.last_update_success is not reported


@pytest.mark.parametrize("exception", [UnansweredError, TimeoutError, BleakError, ProtocolConflictError])
async def test_recovery_does_not_offer_a_snapshot_after_read_failure(setup_entry, lamp, exception) -> None:
    coordinator = (await setup_entry(HRGBIC.sku)).runtime_data
    failure = exception(_PRIVATE)
    with (
        patch.object(coordinator.device, "snapshot", return_value=None),
        patch.object(coordinator.device, "refresh", side_effect=failure),
        pytest.raises(DeviceCommandError) as raised,
    ):
        await coordinator.recovery_snapshot()
    if isinstance(failure, DeviceCommandError):
        assert raised.value is failure
    else:
        assert raised.value.__cause__ is failure
        assert _PRIVATE not in str(raised.value)


@pytest.mark.parametrize(
    ("exception", "code"),
    [
        (None, "device_not_found"),
        (BleakOutOfConnectionSlotsError, "no_connection_slots"),
        (BleakError, "cannot_connect"),
        (RuntimeError, "unknown"),
    ],
)
async def test_manual_config_flow_reports_connection_failure(hass, exception, code) -> None:
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    with (
        patch(
            "homeassistant.components.bluetooth.async_ble_device_from_address",
            return_value=object() if exception else None,
        ),
        patch("custom_components.ha_govee_led_ble.runtime.ble_connection.establish_connection", side_effect=exception),
    ):
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"address": ADDRESS, "model": HRGBIC.sku}
        )
    assert result["errors"] == {"base": code}


async def test_manual_config_flow_logs_redacted_connection_failure(hass, caplog) -> None:
    error = BleakError(f"Connection failed for {ADDRESS}")
    with (
        caplog.at_level(logging.DEBUG, logger="custom_components.ha_govee_led_ble.config_flow"),
        patch(
            "homeassistant.components.bluetooth.async_ble_device_from_address",
            return_value=object(),
        ),
        patch(
            "homeassistant.components.bluetooth.async_address_reachability_diagnostics",
            return_value="No connectable proxy",
        ),
        patch("custom_components.ha_govee_led_ble.runtime.ble_connection.establish_connection", side_effect=error),
    ):
        flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"address": ADDRESS, "model": HRGBIC.sku}
        )

    assert result["errors"] == {"base": "cannot_connect"}
    assert "Bluetooth connection validation failed (BleakError)" in caplog.text
    assert "Connection failed for <address>" in caplog.text
    assert "No connectable proxy" in caplog.text
    assert ADDRESS not in caplog.text


async def test_conflicting_protocol_ids_suspend_updates_until_one_is_observed(setup_entry, lamp) -> None:
    coordinator = (await setup_entry(HRGBIC.sku)).runtime_data
    identity = coordinator.device.identity
    identity.observe_advertisement(frozenset({(1, 1), (10, 1)}))
    await coordinator.async_refresh()
    assert isinstance(coordinator.last_exception, UpdateFailed)
    assert "protocol IDs" in str(coordinator.last_exception)
    identity.observe_advertisement(frozenset({(10, 1)}))
    await coordinator.async_refresh()
    assert coordinator.last_update_success


async def test_identity_changes_after_a_poll_cannot_publish_an_unresolved_model(setup_entry, lamp) -> None:
    coordinator = (await setup_entry(HRGBIC.sku)).runtime_data
    previous = coordinator.resolved
    identity = coordinator.device.identity
    with patch.object(coordinator.device, "refresh"):
        identity.firmware = None
        await coordinator.async_refresh()
        assert coordinator.last_update_success and coordinator.resolved is previous  # a skipped check
        identity.firmware = "1.06.10"
        identity.observe_advertisement(frozenset({(1, 1), (10, 1)}))
        coordinator.device.on_change()
        await coordinator.async_refresh()
        assert "protocol IDs" in str(coordinator.last_exception)
        assert coordinator.resolved is previous


async def test_studio_apply_does_not_expose_backend_errors(hass, setup_entry, lamp, hass_ws_client) -> None:
    entry = await setup_entry(HRGBIC.sku, options={"register_effect_studio": True})
    client = await hass_ws_client(hass)
    studio = get_studio(hass)
    assert studio is not None
    item = await saved(
        client,
        "User effect",
        {
            "kind": PAINTED_KIND,
            "effect": "clockwise",
            "speed": 50,
            "brightness": 80,
            "segments": [None] * HRGBIC.segments,
        },
    )
    for failure, code, target, method in [
        (RejectedError(_PRIVATE), "device_command_rejected", entry.runtime_data.device, "submit"),
        (TimeoutError(_PRIVATE), "device_command_timed_out", entry.runtime_data.device, "submit"),
        (BleakError(_PRIVATE), "device_communication_failed", entry.runtime_data.device, "submit"),
        (StorageError(_PRIVATE), "storage_failed", studio, "apply"),
    ]:
        with patch.object(target, method, AsyncMock(side_effect=failure)):
            result = await ws(
                client,
                "apply",
                config_entry_id=entry.entry_id,
                item_id=item["id"],
                expected_version=item["version"],
                updated_at=item["updated_at"],
            )
        assert result["error"]["code"] == code
        assert _PRIVATE not in result["error"]["message"]
        with (
            patch.object(target, method, AsyncMock(side_effect=failure)),
            pytest.raises(HomeAssistantError) as raised,
        ):
            await hass.services.async_call(
                DOMAIN,
                "apply_custom_effect",
                {"entity_id": "light.govee_hrgbic", "effect_id": item["id"]},
                blocking=True,
            )
        assert raised.value.translation_key == ("effect_result_unsaved" if code == "storage_failed" else code)
        assert _PRIVATE not in str(raised.value)


async def test_storage_write_error_leaves_document_at_last_saved_state(hass) -> None:
    document = Document(hass, f"{DOMAIN}.test", (1, 1, {"items": {}}))
    await document.load()
    with pytest.raises(StorageError) as exc:
        await document.update(lambda _: {"items": {_PRIVATE: object()}})
    assert isinstance(exc.value.__cause__, SerializationError)
    assert _PRIVATE not in str(exc.value)
    assert document.data == {"items": {}}


async def test_storage_read_failure_is_not_an_empty_document(hass) -> None:
    document = Document(hass, f"{DOMAIN}.test", (1, 1, {"items": {}}))
    cause = HomeAssistantError(_PRIVATE)
    with patch.object(Store, "async_load", AsyncMock(side_effect=cause)), pytest.raises(StorageError) as exc:
        await document.load()
    assert exc.value.__cause__ is cause
    assert _PRIVATE not in str(exc.value)
