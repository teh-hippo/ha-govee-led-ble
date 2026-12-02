import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest
from bleak import BleakClient, BleakError
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.ha_govee_led_ble import (
    _async_cleanup_legacy_entities,
    _effect_studio_sidebar_visible,
    async_remove_entry,
    async_setup,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.ha_govee_led_ble.ble_connection import mark_stale_gatt_recovery, stale_gatt_recovery_pending
from custom_components.ha_govee_led_ble.ble_device_resolver import BLEDeviceResolution
from custom_components.ha_govee_led_ble.const import (
    CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
    CONF_H6102_APP_FIRMWARE,
    CONF_H6102_APP_HARDWARE,
    CONF_MODEL,
    CONF_REGISTER_EFFECT_STUDIO,
    DOMAIN,
    MODEL_PROFILES,
)
from custom_components.ha_govee_led_ble.coordinator import AVAILABILITY_UNAVAILABLE_DATA_KEY, GoveeBLECoordinator
from custom_components.ha_govee_led_ble.editor import (
    EDITOR_PANEL_PATH,
    EDITOR_ROUTE_SEGMENT,
    editor_url,
)
from custom_components.ha_govee_led_ble.transport import xor_checksum


@pytest.fixture(autouse=True)
def mock_last_service_info():
    with patch("custom_components.ha_govee_led_ble.bluetooth.async_last_service_info", return_value=None):
        yield


def _entry(**kw):
    runtime_data = kw.pop("runtime_data", None)
    entry = MockConfigEntry(
        **(
            {
                "domain": DOMAIN,
                "entry_id": "test_entry_id",
                "unique_id": "AA:BB:CC:DD:EE:FF",
                "data": {CONF_MODEL: "H617A"},
                "options": {},
                "disabled_by": None,
                "state": ConfigEntryState.LOADED,
            }
            | kw
        )
    )
    entry.runtime_data = runtime_data
    return entry


def _reply_to_state_query(client, packet):
    values = {
        0x01: [1],
        0x04: [42],
        0x05: [0x04, 0x9D, 0x08],
        0x06: list(b"3.02.24"),
        0x07: [0x03, *b"3.01.01"],
        0xA5: [packet[2], *([100, 10, 20, 30] * 3)],
    }
    if packet[1] in values:
        payload = bytearray([0xAA, packet[1], *values[packet[1]]])
        payload.extend(b"\x00" * (19 - len(payload)))
        payload.append(xor_checksum(payload))
        client.start_notify.await_args.args[1](None, payload)


async def test_setup_entry(hass: HomeAssistant):
    entry = _entry(options={CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: True})
    with (
        patch("custom_components.ha_govee_led_ble.GoveeBLECoordinator", autospec=True) as cls,
        patch(
            "custom_components.ha_govee_led_ble.editor_url",
            return_value="homeassistant://ha-govee-led-ble/editor/test_entry_id",
        ) as build_url,
        patch("custom_components.ha_govee_led_ble._async_cleanup_legacy_entities", new_callable=AsyncMock) as cleanup,
        patch("custom_components.ha_govee_led_ble._async_update_editor_panel", new_callable=AsyncMock) as update_panel,
        patch.object(hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock) as fwd,
    ):
        cls.return_value.async_config_entry_first_refresh = AsyncMock()
        cls.return_value.profile = MODEL_PROFILES["H617A"]
        assert await async_setup_entry(hass, entry) is True
    cls.assert_called_once_with(
        hass,
        "AA:BB:CC:DD:EE:FF",
        "H617A",
        configuration_url="homeassistant://ha-govee-led-ble/editor/test_entry_id",
        connection_mode="release",
        effect_families=frozenset({"scenes", "music"}),
        effect_categories=frozenset(
            {"scenes", "effects", "multi_layered", "reactive", "advanced"},
        ),
        prefix_effect_names=False,
        always_include_custom_effects=True,
        initial_identity=None,
    )
    build_url.assert_called_once_with(entry.entry_id)
    assert entry.runtime_data is cls.return_value
    cleanup.assert_awaited_once_with(hass, entry)
    fwd.assert_awaited_once()
    update_panel.assert_awaited_once_with(hass)


@pytest.mark.parametrize("model", ["H6076", "H6102"])
@pytest.mark.parametrize("options", [{}, {CONF_REGISTER_EFFECT_STUDIO: False}])
async def test_setup_entry_links_effect_studio_for_models_with_effects(hass: HomeAssistant, model: str, options):
    entry = _entry(data={CONF_MODEL: model}, options=options)
    with (
        patch("custom_components.ha_govee_led_ble.GoveeBLECoordinator", autospec=True) as cls,
        patch("custom_components.ha_govee_led_ble._async_cleanup_legacy_entities", new_callable=AsyncMock),
        patch.object(hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock),
    ):
        cls.return_value.async_config_entry_first_refresh = AsyncMock()
        cls.return_value.profile = MODEL_PROFILES[model]

        assert await async_setup_entry(hass, entry) is True

    assert (cls.call_args.kwargs["configuration_url"] is not None) is options.get(CONF_REGISTER_EFFECT_STUDIO, True)


async def test_setup_entry_passes_configured_h6102_firmware_context(hass: HomeAssistant):
    entry = _entry(
        data={
            CONF_MODEL: "H6102",
            CONF_H6102_APP_FIRMWARE: "1.03.01",
            CONF_H6102_APP_HARDWARE: "1.00.03",
        }
    )
    with (
        patch("custom_components.ha_govee_led_ble.GoveeBLECoordinator", autospec=True) as cls,
        patch("custom_components.ha_govee_led_ble._async_cleanup_legacy_entities", new_callable=AsyncMock),
        patch.object(hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock),
    ):
        cls.return_value.async_config_entry_first_refresh = AsyncMock()
        cls.return_value.profile = MODEL_PROFILES["H6102"]

        assert await async_setup_entry(hass, entry) is True

    identity = cls.call_args.kwargs["initial_identity"]
    assert identity.firmware == "1.03.01"
    assert identity.firmware_source == "configured"
    assert identity.hardware == "1.00.03"
    assert identity.hardware_source == "configured"


async def test_setup_entry_ignores_stale_h6102_firmware_for_other_models(hass: HomeAssistant):
    entry = _entry(
        data={
            CONF_MODEL: "H617A",
            CONF_H6102_APP_FIRMWARE: "1.03.01",
        }
    )
    with (
        patch("custom_components.ha_govee_led_ble.GoveeBLECoordinator", autospec=True) as cls,
        patch("custom_components.ha_govee_led_ble._async_cleanup_legacy_entities", new_callable=AsyncMock),
        patch.object(hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock),
    ):
        cls.return_value.async_config_entry_first_refresh = AsyncMock()
        cls.return_value.profile = MODEL_PROFILES["H617A"]

        assert await async_setup_entry(hass, entry) is True

    assert cls.call_args.kwargs["initial_identity"] is None


async def test_setup_entry_reconciles_loaded_coordinator_with_effect_cache(hass: HomeAssistant):
    entry = _entry()
    backend = MagicMock(
        engine=MagicMock(),
        preview=MagicMock(async_load_device=AsyncMock()),
    )
    with (
        patch("custom_components.ha_govee_led_ble.GoveeBLECoordinator", autospec=True) as cls,
        patch("custom_components.ha_govee_led_ble.get_effect_backend", return_value=backend),
        patch("custom_components.ha_govee_led_ble._async_cleanup_legacy_entities", new_callable=AsyncMock),
        patch.object(hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock),
    ):
        cls.return_value.async_config_entry_first_refresh = AsyncMock()
        cls.return_value.profile = MODEL_PROFILES["H617A"]

        assert await async_setup_entry(hass, entry) is True

    backend.engine.reconcile_current.assert_called_once()
    backend.preview.async_load_device.assert_awaited_once_with(entry.entry_id)
    assert backend.engine.reconcile_current.call_args.args == (cls.return_value,)
    assert backend.engine.reconcile_current.call_args.kwargs["config_entry_id"] == entry.entry_id
    assert backend.engine.reconcile_current.call_args.kwargs["refreshed"] is True


@pytest.mark.parametrize("data", [{}, {CONF_MODEL: "H9999"}])
async def test_setup_entry_rejects_unknown_model(hass: HomeAssistant, data):
    entry = _entry(data=data)
    with patch("custom_components.ha_govee_led_ble.GoveeBLECoordinator", autospec=True) as cls:
        assert await async_setup_entry(hass, entry) is False
    cls.assert_not_called()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"unsupported_model_{entry.entry_id}")
    assert issue is not None
    assert issue.severity is ir.IssueSeverity.ERROR


@pytest.mark.parametrize(
    ("old_model", "advertised_name", "expected_model"),
    [
        ("H617A", "ihoment_H6125_311D", "H6125"),
        ("H617A", "Govee_H6102_ABCD", "H6102"),
        ("H617A", "GVH60A6_ABCD", "H60A6"),
        ("H61F5", "Govee_H1AB2_ABCD", "H1AB2"),
        ("H1A42", "Govee_H1AB2_ABCD", "H1AB2"),
    ],
)
async def test_setup_entry_migrates_known_advertised_model_mismatch(
    hass: HomeAssistant,
    old_model: str,
    advertised_name: str,
    expected_model: str,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="AA:BB:CC:DD:EE:FF",
        title=f"Govee {old_model}",
        data={CONF_MODEL: old_model, CONF_H6102_APP_FIRMWARE: "1.03.01"},
        options={"effect_categories": ["scenes", "video"], "effect_families": ["scenes"], "connection_mode": "hold"},
    )
    entry.add_to_hass(hass)
    service_info = MagicMock()
    service_info.name = advertised_name
    backend = MagicMock(
        engine=MagicMock(),
        preview=MagicMock(async_load_device=AsyncMock()),
        scene_defaults=MagicMock(async_delete_device=AsyncMock()),
        template_defaults=MagicMock(async_delete_device=AsyncMock()),
        active_workspaces=MagicMock(async_delete_device=AsyncMock()),
        device_cache=MagicMock(async_delete_device=AsyncMock()),
    )
    with (
        patch("custom_components.ha_govee_led_ble.bluetooth.async_last_service_info", return_value=service_info),
        patch("custom_components.ha_govee_led_ble.get_effect_backend", return_value=backend),
        patch("custom_components.ha_govee_led_ble.GoveeBLECoordinator", autospec=True) as cls,
        patch("custom_components.ha_govee_led_ble._async_cleanup_legacy_entities", new_callable=AsyncMock),
        patch("custom_components.ha_govee_led_ble._async_update_editor_panel", new_callable=AsyncMock),
        patch.object(hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock),
    ):
        cls.return_value.async_config_entry_first_refresh = AsyncMock()
        cls.return_value.profile = MODEL_PROFILES[expected_model]
        assert await async_setup_entry(hass, entry) is True

    expected_data = (
        {CONF_MODEL: "H6102", CONF_H6102_APP_FIRMWARE: "1.03.01"}
        if expected_model == "H6102"
        else {CONF_MODEL: expected_model}
    )
    expected_options = {"effect_categories": ["scenes"], "connection_mode": "hold"}
    assert entry.data == expected_data
    assert entry.title == f"Govee {expected_model}"
    assert entry.options == expected_options
    assert cls.call_args.args[2] == expected_model
    backend.scene_defaults.async_delete_device.assert_awaited_once_with(entry.entry_id)
    backend.template_defaults.async_delete_device.assert_awaited_once_with(entry.entry_id)
    backend.active_workspaces.async_delete_device.assert_awaited_once_with(entry.entry_id)
    backend.device_cache.async_delete_device.assert_awaited_once_with(entry.entry_id)


async def test_late_advertisement_model_mismatch_schedules_single_reload(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="AA:BB:CC:DD:EE:FF", data={CONF_MODEL: "H617A"})
    entry.add_to_hass(hass)
    coordinator = GoveeBLECoordinator(hass, entry.unique_id, "H617A", configuration_url=None)
    coordinator.config_entry = entry
    service_info = MagicMock()
    service_info.name = "ihoment_H6125_311D"
    service_info.manufacturer_data = {34817: bytes.fromhex("ec000101")}
    with patch.object(hass.config_entries, "async_schedule_reload") as schedule_reload:
        coordinator._note_advertisement(service_info)
        coordinator._note_advertisement(service_info)

    schedule_reload.assert_called_once_with(entry.entry_id)
    assert coordinator.pact_type is None and coordinator.pact_code is None


@pytest.mark.parametrize("first_failure", ["connect", "notify", "identity"])
async def test_scheduled_setup_retry_replaces_coordinator_and_retains_recovery(hass, freezer, first_failure):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="AA:BB:CC:DD:EE:FF", data={CONF_MODEL: "H617A"})
    entry.add_to_hass(hass)
    hass.state = CoreState.running
    coordinators = []
    order = []

    def create_coordinator(*args, **kwargs):
        coordinator = GoveeBLECoordinator(*args, **kwargs)
        coordinators.append(coordinator)
        return coordinator

    def client(name):
        return MagicMock(
            is_connected=True,
            services=[],
            start_notify=AsyncMock(),
            write_gatt_char=AsyncMock(),
            clear_cache=AsyncMock(side_effect=lambda: order.append((name, "clear")) or True),
            disconnect=AsyncMock(side_effect=lambda: order.append((name, "disconnect"))),
        )

    stale = client("stale")
    error = BleakError("GATT characteristic not found")
    if first_failure == "notify":
        stale.start_notify.side_effect = error
    elif first_failure == "identity":
        stale.write_gatt_char.side_effect = error
    bootstrap = client("bootstrap")
    failed = client("failed")
    failed.start_notify.side_effect = BleakError("notify failed")
    retry_bootstrap = client("retry-bootstrap")
    recovered = client("recovered")

    async def reply(_uuid, packet, **_kwargs):
        _reply_to_state_query(recovered, packet)

    recovered.write_gatt_char.side_effect = reply
    with (
        patch("custom_components.ha_govee_led_ble.GoveeBLECoordinator", side_effect=create_coordinator),
        patch("custom_components.ha_govee_led_ble.coordinator.bluetooth"),
        patch(
            "custom_components.ha_govee_led_ble.coordinator.async_resolve_ble_device",
            return_value=BLEDeviceResolution(MagicMock(), BleakClient),
        ),
        patch(
            "custom_components.ha_govee_led_ble.coordinator.establish_connection",
            side_effect=[
                error if first_failure == "connect" else stale,
                bootstrap,
                failed,
                retry_bootstrap,
                recovered,
            ],
        ) as connect,
        patch("custom_components.ha_govee_led_ble._async_update_editor_panel", new_callable=AsyncMock),
        patch.object(hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock) as forward,
    ):
        await entry.async_setup_locked(hass)
        assert entry.state is ConfigEntryState.SETUP_RETRY
        assert len(coordinators) == 1
        assert coordinators[0].fresh_services_required
        assert coordinators[0]._client is None
        forward.assert_not_awaited()

        freezer.tick(timedelta(seconds=10))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done(wait_background_tasks=True)
        assert entry.state is ConfigEntryState.SETUP_RETRY
        assert len(coordinators) == 2
        assert all(c.fresh_services_required for c in coordinators)
        assert all(c._client is None for c in coordinators)
        forward.assert_not_awaited()

        freezer.tick(timedelta(seconds=20))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done(wait_background_tasks=True)
        assert entry.state is ConfigEntryState.LOADED
        assert len(coordinators) == 3
        assert len({id(c) for c in coordinators}) == 3
        assert entry.runtime_data is coordinators[-1]
        assert entry.runtime_data.is_on
        assert entry.runtime_data.brightness_pct == 42
        assert all(not c.fresh_services_required for c in coordinators)
        assert entry.runtime_data.fresh_service_discovery_forced
        forward.assert_awaited_once()
        assert [item.kwargs["use_services_cache"] for item in connect.await_args_list] == [True] + [False] * 4
        for index, native in ((1, bootstrap), (3, retry_bootstrap)):
            assert "disconnected_callback" not in connect.await_args_list[index].kwargs
            native.start_notify.assert_not_awaited()
            native.write_gatt_char.assert_not_awaited()
            native.clear_cache.assert_awaited_once_with()
            native.disconnect.assert_awaited_once_with()
        assert connect.await_args_list[2].kwargs["disconnected_callback"] == coordinators[1]._disconnected_callback
        assert connect.await_args_list[4].kwargs["disconnected_callback"] == coordinators[2]._disconnected_callback
        assert order == ([] if first_failure == "connect" else [("stale", "clear"), ("stale", "disconnect")]) + [
            ("bootstrap", "clear"),
            ("bootstrap", "disconnect"),
            ("failed", "disconnect"),
            ("retry-bootstrap", "clear"),
            ("retry-bootstrap", "disconnect"),
            ("recovered", "disconnect"),
        ]


@pytest.mark.parametrize("failure", [RuntimeError, asyncio.CancelledError])
async def test_hold_setup_failure_after_real_refresh_cleans_up_ble(hass, failure):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="AA:BB:CC:DD:EE:FF",
        data={CONF_MODEL: "H617A"},
        options={"connection_mode": "hold"},
    )
    entry.add_to_hass(hass)
    coordinators = []
    keep_alive_tasks = []
    listeners = hass.bus.async_listeners().get(EVENT_HOMEASSISTANT_STOP, 0)
    client = MagicMock(
        is_connected=True,
        services=[],
        start_notify=AsyncMock(),
        write_gatt_char=AsyncMock(),
        disconnect=AsyncMock(),
    )

    def create_coordinator(*args, **kwargs):
        coordinator = GoveeBLECoordinator(*args, **kwargs)
        coordinators.append(coordinator)
        return coordinator

    async def reply(_uuid, packet, **_kwargs):
        _reply_to_state_query(client, packet)

    async def fail_after_refresh(*_args):
        coordinator = coordinators[-1]
        assert coordinator._client is client and coordinator._state_read_available
        assert coordinator.is_on and coordinator.brightness_pct == 42
        keep_alive_tasks.append(coordinator._keep_alive_task)
        raise failure("post-refresh failure")

    client.write_gatt_char.side_effect = reply
    with (
        patch("custom_components.ha_govee_led_ble.GoveeBLECoordinator", side_effect=create_coordinator),
        patch("custom_components.ha_govee_led_ble.coordinator.bluetooth"),
        patch("custom_components.ha_govee_led_ble.coordinator.async_establish_ble_connection", return_value=client),
        patch.object(hass.config_entries, "async_forward_entry_setups", side_effect=fail_after_refresh),
    ):
        await entry.async_setup_locked(hass)

    coordinator = coordinators[-1]
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert keep_alive_tasks and all(task.done() for task in keep_alive_tasks)
    assert coordinator._client is None and coordinator._keep_alive_task is None
    assert coordinator._cancel_disconnect is None
    assert hass.bus.async_listeners().get(EVENT_HOMEASSISTANT_STOP, 0) == listeners
    client.disconnect.assert_awaited_once_with()


@pytest.mark.parametrize("unload_ok", [True, False])
async def test_unload_retains_pending_recovery_but_entry_removal_clears_only_its_address(hass, unload_ok):
    entry = _entry(unique_id="aa:bb:cc:dd:ee:ff", runtime_data=MagicMock(disconnect=AsyncMock()))
    other_address = "11:22:33:44:55:66"
    mark_stale_gatt_recovery(hass, entry.unique_id.upper())
    mark_stale_gatt_recovery(hass, other_address)
    with (
        patch("custom_components.ha_govee_led_ble.get_effect_backend", return_value=None),
        patch("custom_components.ha_govee_led_ble._async_update_editor_panel", new_callable=AsyncMock),
        patch.object(
            hass.config_entries,
            "async_unload_platforms_or_raise",
            side_effect=None if unload_ok else ConfigEntryError("unload failed"),
        ),
    ):
        if unload_ok:
            await async_unload_entry(hass, entry)
        else:
            with pytest.raises(ConfigEntryError, match="unload failed"):
                await async_unload_entry(hass, entry)
        assert stale_gatt_recovery_pending(hass, entry.unique_id)
        assert stale_gatt_recovery_pending(hass, other_address)
        await async_remove_entry(hass, entry)
        assert not stale_gatt_recovery_pending(hass, entry.unique_id)
        assert stale_gatt_recovery_pending(hass, other_address)
        await async_remove_entry(hass, entry)
        assert stale_gatt_recovery_pending(hass, other_address)


@pytest.mark.parametrize("unload_ok,disc", [(True, "assert_awaited_once"), (False, "assert_not_awaited")])
async def test_unload_entry(hass: HomeAssistant, unload_ok, disc):
    entry = _entry(runtime_data=MagicMock(disconnect=AsyncMock()))
    with (
        patch("custom_components.ha_govee_led_ble._async_update_editor_panel", new_callable=AsyncMock) as update_panel,
        patch.object(
            hass.config_entries,
            "async_unload_platforms_or_raise",
            new_callable=AsyncMock,
            side_effect=None if unload_ok else ConfigEntryError("unload failed"),
        ),
    ):
        if unload_ok:
            await async_unload_entry(hass, entry)
        else:
            with pytest.raises(ConfigEntryError, match="unload failed"):
                await async_unload_entry(hass, entry)
    getattr(entry.runtime_data.disconnect, disc)()
    if unload_ok:
        update_panel.assert_awaited_once_with(hass)
    else:
        update_panel.assert_not_awaited()


async def test_unload_entry_stops_preview_before_platforms_and_disconnect(hass: HomeAssistant):
    order = []
    preview = MagicMock()
    preview.async_unload_device = AsyncMock(side_effect=lambda _entry_id: order.append("preview"))
    preview.async_load_device = AsyncMock()
    entry = _entry(runtime_data=MagicMock())
    entry.runtime_data.disconnect = AsyncMock(side_effect=lambda: order.append("disconnect"))

    async def unload_platforms(_entry, _platforms):
        order.append("platforms")

    with (
        patch(
            "custom_components.ha_govee_led_ble.get_effect_backend",
            return_value=MagicMock(preview=preview),
        ),
        patch.object(hass.config_entries, "async_unload_platforms_or_raise", side_effect=unload_platforms),
    ):
        await async_unload_entry(hass, entry)

    assert order == ["preview", "platforms", "disconnect"]


async def test_unload_entry_preserves_legacy_boolean_contract(hass: HomeAssistant):
    entry = _entry(runtime_data=MagicMock(disconnect=AsyncMock()))
    with (
        patch.object(hass.config_entries, "async_unload_platforms_or_raise", None),
        patch.object(
            hass.config_entries,
            "async_unload_platforms",
            new_callable=AsyncMock,
            return_value=True,
        ),
        patch("custom_components.ha_govee_led_ble._async_update_editor_panel", new_callable=AsyncMock),
    ):
        assert await async_unload_entry(hass, entry) is True
    entry.runtime_data.disconnect.assert_awaited_once()


async def test_remove_entry_purges_all_device_scoped_effect_state(hass: HomeAssistant):
    entry = _entry()
    hass.data.setdefault(DOMAIN, {})[AVAILABILITY_UNAVAILABLE_DATA_KEY] = {entry.unique_id}
    backend = MagicMock()
    backend.scene_defaults.async_delete_device = AsyncMock()
    backend.template_defaults.async_delete_device = AsyncMock()
    backend.active_workspaces.async_delete_device = AsyncMock()
    backend.device_cache.async_delete_device = AsyncMock()
    backend.deployments.async_delete_device = AsyncMock()
    backend.user_state.async_clear_config_entry = AsyncMock()

    with (
        patch(
            "custom_components.ha_govee_led_ble.get_effect_backend",
            return_value=backend,
        ),
        patch("custom_components.ha_govee_led_ble._async_update_editor_panel", new_callable=AsyncMock) as update_panel,
    ):
        await async_remove_entry(hass, entry)

    backend.scene_defaults.async_delete_device.assert_awaited_once_with(entry.entry_id)
    backend.template_defaults.async_delete_device.assert_awaited_once_with(entry.entry_id)
    backend.active_workspaces.async_delete_device.assert_awaited_once_with(entry.entry_id)
    backend.device_cache.async_delete_device.assert_awaited_once_with(entry.entry_id)
    backend.deployments.async_delete_device.assert_awaited_once_with(entry.entry_id)
    backend.user_state.async_clear_config_entry.assert_awaited_once_with(entry.entry_id)
    assert hass.data[DOMAIN][AVAILABILITY_UNAVAILABLE_DATA_KEY] == set()
    update_panel.assert_awaited_once_with(hass, excluding_entry_id=entry.entry_id)


@pytest.mark.parametrize(
    ("models", "disabled", "opted_out", "visible"),
    [
        ([], set(), set(), False),
        (["H6076"], set(), set(), True),
        (["H6102"], set(), set(), True),
        (["H617A"], set(), set(), True),
        (["H6076", "H6199"], set(), set(), True),
        (["H617A"], {0}, set(), False),
        (["H6199"], set(), {0}, False),
        (["H6076", "H6199"], set(), {0}, True),
        (["H6076", "H6199"], set(), {0, 1}, False),
        (["H6076", "H6199"], {1}, {0}, False),
    ],
)
def test_effect_studio_sidebar_visibility_uses_enabled_configured_capabilities(
    models,
    disabled,
    opted_out,
    visible,
):
    hass = MagicMock()
    entries = [
        _entry(
            entry_id=f"entry-{index}",
            data={CONF_MODEL: model},
            options={CONF_REGISTER_EFFECT_STUDIO: False} if index in opted_out else {},
            disabled_by=ConfigEntryDisabler.USER if index in disabled else None,
        )
        for index, model in enumerate(models)
    ]
    hass.config_entries.async_entries.return_value = entries

    assert _effect_studio_sidebar_visible(hass) is visible


async def test_cleanup_legacy_entities(hass: HomeAssistant):
    entry = _entry()
    registry = MagicMock()
    stale = MagicMock(unique_id="112233445566_video_brightness", entity_id="number.govee_video_brightness")
    stale2 = MagicMock(unique_id="112233445566_white_brightness", entity_id="number.govee_white_brightness")
    stale4 = MagicMock(unique_id="112233445566_music_calm", entity_id="switch.govee_music_calm")
    removed_surface = [
        MagicMock(unique_id="112233445566_effect_preview", entity_id="image.govee_effect_preview"),
        MagicMock(unique_id="112233445566_reduce_motion", entity_id="switch.govee_reduce_motion"),
        MagicMock(unique_id="112233445566_scene_speed", entity_id="number.govee_scene_speed"),
        MagicMock(unique_id="112233445566_white_balance_red", entity_id="number.govee_white_balance_red"),
        MagicMock(unique_id="112233445566_white_balance_blue", entity_id="number.govee_white_balance_blue"),
        MagicMock(unique_id="112233445566_white_balance_preset", entity_id="select.govee_white_balance"),
        MagicMock(unique_id="112233445566_video_saturation", entity_id="number.govee_video_saturation"),
        MagicMock(unique_id="112233445566_video_sound_effects", entity_id="switch.govee_video_sound_effects"),
        MagicMock(
            unique_id="112233445566_video_sound_effects_softness",
            entity_id="number.govee_video_sound_effects_softness",
        ),
        MagicMock(unique_id="112233445566_video_capture_region", entity_id="select.govee_video_capture_region"),
        MagicMock(unique_id="112233445566_white_balance", entity_id="number.govee_white_balance"),
        MagicMock(unique_id="112233445566_blank_screen", entity_id="switch.govee_blank_screen"),
        MagicMock(unique_id="112233445566_relative_brightness", entity_id="number.govee_relative_brightness"),
        MagicMock(
            unique_id="112233445566_relative_brightness_left",
            entity_id="number.govee_relative_brightness_left",
        ),
        MagicMock(
            unique_id="112233445566_relative_brightness_top",
            entity_id="number.govee_relative_brightness_top",
        ),
        MagicMock(
            unique_id="112233445566_relative_brightness_right",
            entity_id="number.govee_relative_brightness_right",
        ),
        MagicMock(
            unique_id="112233445566_relative_brightness_bottom",
            entity_id="number.govee_relative_brightness_bottom",
        ),
    ]
    retired = MagicMock(unique_id="112233445566_music_sensitivity", entity_id="number.govee_music_sensitivity")
    with (
        patch("custom_components.ha_govee_led_ble.er.async_get", return_value=registry),
        patch(
            "custom_components.ha_govee_led_ble.er.async_entries_for_config_entry",
            return_value=[stale, stale2, stale4, *removed_surface, retired],
        ),
    ):
        await _async_cleanup_legacy_entities(hass, entry)
    registry.async_remove.assert_has_calls(
        [
            call("number.govee_video_brightness"),
            call("number.govee_white_brightness"),
            call("switch.govee_music_calm"),
            *[call(entity.entity_id) for entity in removed_surface],
            call(retired.entity_id),
        ]
    )
    assert registry.async_remove.call_count == 4 + len(removed_surface)


@pytest.mark.parametrize(
    ("model", "removed_controls", "retained_controls"),
    [
        ("H8604", {"left_bar_enabled", "middle_enabled", "right_bar_enabled"}, {"gradual"}),
        ("H6046", {"middle_enabled"}, {"left_bar_enabled", "right_bar_enabled"}),
        ("H60B2", {"left_bar_enabled", "right_bar_enabled"}, {"middle_enabled"}),
    ],
)
async def test_cleanup_legacy_entities_respects_native_control_contracts(
    hass: HomeAssistant, model, removed_controls, retained_controls
):
    entry = _entry(data={CONF_MODEL: model})
    controls = removed_controls | retained_controls
    entities = {
        control: MagicMock(
            unique_id=f"112233445566_{control}",
            entity_id=f"switch.govee_{control}",
        )
        for control in controls
    }
    registry = MagicMock()

    with (
        patch("custom_components.ha_govee_led_ble.er.async_get", return_value=registry),
        patch(
            "custom_components.ha_govee_led_ble.er.async_entries_for_config_entry",
            return_value=list(entities.values()),
        ),
    ):
        await _async_cleanup_legacy_entities(hass, entry)

    removed = {call.args[0] for call in registry.async_remove.call_args_list}
    assert removed == {entities[control].entity_id for control in removed_controls}


async def test_async_setup_skips_effect_studio_without_capable_device():
    hass = MagicMock()
    hass.data = {}
    hass.async_add_executor_job = AsyncMock()
    hass.http.async_register_static_paths = AsyncMock()
    with (
        patch("custom_components.ha_govee_led_ble.editor.frontend.async_register_built_in_panel") as register,
        patch("custom_components.ha_govee_led_ble.async_register_light_services") as register_services,
        patch(
            "custom_components.ha_govee_led_ble.async_setup_effects",
            new_callable=AsyncMock,
        ) as setup_effects,
        patch(
            "custom_components.ha_govee_led_ble.async_recover_dreamview_claims",
            new_callable=AsyncMock,
        ) as recover_claims,
    ):
        assert await async_setup(hass, {}) is True
        await hass.async_create_task.call_args.args[0]

    register_services.assert_called_once_with(hass)
    setup_effects.assert_awaited_once_with(hass)
    recover_claims.assert_awaited_once_with(hass)
    hass.http.async_register_static_paths.assert_not_awaited()
    register.assert_not_called()


def test_editor_device_url_path_matches_registered_panel():
    url = editor_url("test_entry_id")

    assert url == f"homeassistant://{EDITOR_PANEL_PATH}/{EDITOR_ROUTE_SEGMENT}/test_entry_id"
