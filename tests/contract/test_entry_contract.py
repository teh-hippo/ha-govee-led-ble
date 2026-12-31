"""Stored config entries, registry rows and options load unchanged, and HRGBIC offers its scene names."""

import json
import logging
from datetime import timedelta
from typing import Any
from unittest.mock import patch

import probatio as vol
import pytest
from bleak.exc import BleakError
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util.dt import utcnow
from pytest_homeassistant.common import async_fire_time_changed
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.catalogue import scenes
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.intents import Power
from tests.conftest import govee_entry
from tests.fake_lamp import ADDRESS, WHITE, Domain
from tests.identified import resolve_for
from tests.lamps.editors import STUDIO

MODEL = resolve_for(STUDIO, firmware="1.06.10")
assert MODEL.scenes is not None
SCENE = next(iter(scenes(MODEL.scenes.catalogue).values())).label
LAMP_SKU = MODEL.sku
ENTITY = "light.govee_hrgbic"


@pytest.fixture(autouse=True)
def _lamp_in_range(lamp) -> None:
    pass


async def test_current_entry_and_registry_rows_load_unchanged(hass, setup_entry) -> None:
    """An entry from an earlier release and the light row it created keep their ids; nothing else is created."""
    entry = govee_entry(MODEL.sku, options={"register_effect_studio": True, "connection_mode": "release"})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "light", DOMAIN, "aabbccddeeff", config_entry=entry, has_entity_name=True, suggested_object_id="govee_hrgbic"
    )

    await setup_entry(entry)

    assert entry.state is ConfigEntryState.LOADED
    assert (entry.version, entry.minor_version, entry.title) == (8, 1, "Govee HRGBIC")
    assert entry.data == {"model": "HRGBIC"}
    assert entry.options == {"register_effect_studio": True, "connection_mode": "release"}
    rows = er.async_entries_for_config_entry(registry, entry.entry_id)
    assert [
        (r.entity_id, r.domain, r.unique_id, r.translation_key, r.entity_category, r.disabled_by, r.hidden_by)
        for r in rows
    ] == [(ENTITY, "light", "aabbccddeeff", None, None, None, None)]
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, ADDRESS), entry.entry_id)
    assert device is not None and device.connections == {("bluetooth", ADDRESS)}
    assert (device.name, device.manufacturer, device.model, device.model_id) == (
        "Govee HRGBIC",
        "Govee",
        "HRGBIC",
        "HRGBIC",
    )
    assert (device.sw_version, device.hw_version) == ("1.06.10", "1.00.05")


async def test_upgrade_preserves_user_registry_changes(hass, setup_entry) -> None:
    entry = govee_entry(MODEL.sku)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    row = registry.async_get_or_create("light", DOMAIN, "aabbccddeeff", config_entry=entry)
    renamed = registry.async_update_entity(
        row.entity_id, new_entity_id="light.reading", name="Reading", disabled_by=er.RegistryEntryDisabler.USER
    )
    await setup_entry(entry)
    rows = er.async_entries_for_config_entry(registry, entry.entry_id)
    assert [(r.id, r.entity_id, r.name, r.disabled_by) for r in rows] == [
        (renamed.id, "light.reading", "Reading", er.RegistryEntryDisabler.USER)
    ]


async def test_conflicting_advertisement_does_not_rewrite_entry(hass, hass_client, setup_entry, lamp) -> None:
    with patch("custom_components.ha_govee_led_ble.model_from_ble_name", return_value="HVIDEO"):
        entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert entry.data == {"model": MODEL.sku}
    assert not lamp.written
    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert diagnostics["entry"]["state"] == "setup_error"
    assert diagnostics["coordinator"] is None


@pytest.mark.parametrize("prefix", [False, True], ids=["plain", "prefix"])
async def test_light_offers_its_scene_names(hass, setup_entry, prefix) -> None:
    await setup_entry(MODEL.sku, options={"prefix_effect_names": prefix})

    assert (f"Scene: {SCENE}" if prefix else SCENE) in hass.states.get(ENTITY).attributes["effect_list"]


async def test_setup_waits_for_identity(hass, hass_client, setup_entry, lamp, quick_reads) -> None:
    lamp.drop = {Domain.hardware: 99}  # hardware never answers
    entry = await setup_entry(MODEL.sku)

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert "hardware" in str(entry.reason)
    assert hass.states.get(ENTITY) is None
    assert not [data for data in lamp.written if data[:2] == bytes([QUERY_PREFIX, Domain.power])]  # nothing before
    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert diagnostics["entry"]["state"] == "setup_retry"
    assert "hardware" in diagnostics["entry"]["reason"]
    assert diagnostics["coordinator"]["model"] == MODEL.sku
    assert diagnostics["coordinator"]["runtime_trace"]["events"]


async def test_a_firmware_change_sets_the_lamp_up_again(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    before_update = hass.states.get(ENTITY).attributes["effect_list"]

    lamp.versions[Domain.firmware] = b"1.05.00"  # an update reboots the lamp, which ends the link
    lamp.clients[-1].lost(lamp.clients[-1])
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(ENTITY).attributes["effect_list"] != before_update  # scene format 0 runs fewer scenes


async def test_a_lost_link_keeps_the_effect_list(hass, setup_entry, lamp) -> None:
    await setup_entry(MODEL.sku)
    listed = hass.states.get(ENTITY).attributes["effect_list"]

    client = lamp.clients[-1]
    client.lost(client)
    await hass.async_block_till_done()

    assert hass.states.get(ENTITY).attributes["effect_list"] == listed


async def test_availability_recovers_when_a_scanner_sees_the_lamp_again(hass, setup_entry, lamp) -> None:
    with (
        patch.object(bluetooth, "async_track_unavailable") as track,
        patch.object(bluetooth, "async_register_callback") as register,
    ):
        entry = await setup_entry(MODEL.sku)
    await entry.runtime_data.device.link.release()
    info = bluetooth.async_last_service_info(hass, ADDRESS)
    track.call_args.args[1](info)
    assert hass.states.get(ENTITY).state == "unavailable"
    register.call_args.args[1](info, bluetooth.BluetoothChange.ADVERTISEMENT)
    assert hass.states.get(ENTITY).state != "unavailable"


async def test_the_poll_follows_the_model(setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku)

    assert entry.runtime_data.update_interval.total_seconds() == MODEL.pacing.poll


async def test_setup_reports_a_lamp_that_has_not_been_seen(setup_entry, lamp) -> None:
    with patch("homeassistant.components.bluetooth.async_address_present", return_value=False):
        entry = await setup_entry(MODEL.sku)

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.error_reason_translation_key == "not_seen"
    assert not lamp.clients


async def test_a_lamp_out_of_range_is_not_connected_to(hass, setup_entry, lamp, caplog) -> None:
    entry = await setup_entry(MODEL.sku)
    await entry.runtime_data.device.link.release()
    clients = len(lamp.clients)

    caplog.set_level(logging.INFO, logger="custom_components.ha_govee_led_ble.coordinator")
    with patch("homeassistant.components.bluetooth.async_address_present", return_value=False):
        await entry.runtime_data.async_refresh()
        await entry.runtime_data.async_refresh()

    assert hass.states.get(f"light.govee_{MODEL.sku.lower()}").state == STATE_UNAVAILABLE
    assert len(lamp.clients) == clients  # no connection was attempted
    await entry.runtime_data.async_refresh()
    await entry.runtime_data.async_refresh()
    assert hass.states.get(f"light.govee_{MODEL.sku.lower()}").state != STATE_UNAVAILABLE
    assert sum("not seen by any connectable scanner" in message for message in caplog.messages) == 1
    assert sum("seen again" in message for message in caplog.messages) == 1


async def test_a_link_reconnects_when_the_lamp_ends_it(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    client = lamp.clients[-1]

    client.lost(client)
    await hass.async_block_till_done()

    assert lamp.clients[-1] is not client and entry.runtime_data.device.link.connected


async def _attempts(hass, lamp, seconds: int) -> int:
    """How many connections are opened by what is due within this many seconds from now."""
    before = len(lamp.clients)
    async_fire_time_changed(hass, utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done(wait_background_tasks=True)
    return len(lamp.clients) - before


@pytest.fixture
async def failing(hass, setup_entry, lamp):
    """A light whose lamp connects and then fails, long enough to be tried only now and then."""
    coordinator = (await setup_entry(MODEL.sku)).runtime_data
    lamp.fail["notify"] = BleakError("no route")
    lamp.clients[-1].lost(lamp.clients[-1])
    for _ in range(6):
        await _attempts(hass, lamp, 31)
    return coordinator


async def test_a_lamp_that_keeps_failing_is_tried_less_often(hass, failing, lamp) -> None:
    for _ in range(2):
        assert await _attempts(hass, lamp, 28) == 0
        assert await _attempts(hass, lamp, 31) == 1

    lamp.fail.clear()
    await _attempts(hass, lamp, 31)
    assert failing.device.link.connected
    assert failing.update_interval.total_seconds() == MODEL.pacing.poll


async def test_a_command_that_reconnects_restores_the_poll(hass, failing, lamp) -> None:
    lamp.fail.clear()
    await failing.submit(Power(True))
    assert failing.device.link.connected
    assert failing.update_interval.total_seconds() == MODEL.pacing.poll


async def test_a_lamp_back_in_range_is_checked_at_once(hass, failing, lamp) -> None:
    lamp.fail.clear()
    with patch("homeassistant.components.bluetooth.async_address_present", return_value=False):
        await failing.async_refresh()
    assert not failing.available
    speaks, uuids = lamp.speaks, ["0000180f-0000-1000-8000-00805f9b34fb"]  # HA passes on only a changed advertisement
    info = bluetooth.BluetoothServiceInfo(speaks.name, ADDRESS, -55, speaks.advertised, {}, uuids, "local")
    inject_bluetooth_service_info(hass, info)
    await hass.async_block_till_done()
    assert failing.device.link.connected


async def test_stopping_home_assistant_disconnects_the_lamp(hass, setup_entry, lamp) -> None:
    await setup_entry(MODEL.sku)
    assert lamp.clients[-1].connected

    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert not lamp.clients[-1].connected


async def test_setup_leaves_existing_registry_rows_alone(hass, setup_entry) -> None:
    entry = govee_entry(MODEL.sku)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    existing = registry.async_get_or_create("select", DOMAIN, "aabbccddeeff_music_mode", config_entry=entry)

    await setup_entry(entry)

    assert registry.async_get(existing.entity_id) is not None


async def test_unknown_model_raises_the_same_repair(hass, setup_entry) -> None:
    entry = await setup_entry(MODEL.sku, data={"model": "H0000"})

    assert entry.state is ConfigEntryState.SETUP_ERROR
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"unsupported_model_{entry.entry_id}")
    assert issue is not None and issue.translation_placeholders == {"model": "H0000"}
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "not_supported")


async def test_segment_brightness_defaults_to_full(hass, setup_entry, lamp) -> None:
    await setup_entry(MODEL.sku)
    lamp.segments[0] = (40, WHITE)

    await hass.services.async_call(
        DOMAIN, "set_segment_brightness", {"entity_id": ENTITY, "segments": [1]}, blocking=True
    )

    assert lamp.segments[0] == (100, WHITE)


async def test_services_keep_names_and_fields(hass, setup_entry) -> None:
    await setup_entry(MODEL.sku)
    services = hass.services.async_services_for_domain(DOMAIN)
    assert sorted(services) == [
        "apply_custom_effect",  # registered because Studio storage loaded
        "edit_lamp_presets",
        "get_lamp_presets",
        "paint_segments",
        "set_dreamview_member_brightness",
        "set_dreamview_member_connect",
        "set_dreamview_same_brightness",
        "set_dreamview_saturation",
        "set_dreamview_sound_effects",
        "set_dreamview_switch",
        "set_dreamview_video_settings",
        "set_logo",
        "set_segment_brightness",
        "set_segment_color",
        "set_segment_color_temp",
        "start_breathing",
        "start_game",
        "start_game_round",
        "stop_game_round",
        "swap_light_bars",
    ]

    calls: dict[str, dict[str, Any]] = {
        "set_segment_color": {"segments": ["1", 2], "color": [0, 255, 0]},
        "paint_segments": {"groups": [{"segments": [3], "rgb_color": [200, 0, 100]}], "rgb_scale": "50"},
        "set_segment_color_temp": {"segments": [4], "color_temp_kelvin": "3000"},
        "set_segment_brightness": {"segments": [5], "brightness": 40},
    }
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "set_logo", {"entity_id": ENTITY}, blocking=True)
    for name, data in calls.items():
        await hass.services.async_call(DOMAIN, name, {"entity_id": ENTITY, **data}, blocking=True)
    state = hass.states.get(ENTITY)
    assert state.attributes["segment_colors"][:5] == [
        [0, 255, 0],
        [0, 255, 0],
        [100, 0, 50],
        [255, 185, 105],
        list(WHITE),
    ]
    assert state.attributes["segment_brightness"][3:6] == [100, 40, 100]

    for name, data in (
        ("set_logo", {"brightness": 42}),
        ("set_logo", {"color": [1, 2, 3]}),
        ("set_logo", {"color": [True, 2, 3], "brightness": 100}),
        ("set_segment_color", {"segments": [1.5], "color": [0, 0, 0]}),
        ("set_segment_color", {"segments": ["first"], "color": [0, 0, 0]}),
        ("set_dreamview_switch", {"enabled": "false"}),
        ("apply_custom_effect", {"effect": "Fade", "diy_destination": 2, "overwrite_confirmed": "yes"}),
        ("set_segment_brightness", {"segments": [True], "brightness": 10}),
        ("set_segment_brightness", {"segments": [1], "brightness": 0}),
        ("set_segment_color_temp", {"segments": [1], "color_temp_kelvin": True}),
    ):
        with pytest.raises(vol.Invalid):
            await hass.services.async_call(DOMAIN, name, {"entity_id": ENTITY, **data}, blocking=True)
    with pytest.raises(ServiceValidationError, match=r"kelvin_out_of_range|between"):
        await hass.services.async_call(
            DOMAIN,
            "set_segment_color_temp",
            {"entity_id": ENTITY, "segments": [1], "color_temp_kelvin": 9500},
            blocking=True,
        )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "set_segment_color",
            {"entity_id": ENTITY, "segments": [MODEL.segments + 1], "color": [1, 2, 3]},
            blocking=True,
        )


async def test_diagnostics_keep_the_entry_block_and_never_show_the_address(hass, hass_client, setup_entry) -> None:
    entry = await setup_entry(MODEL.sku)

    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert diagnostics["entry"]["data"] == {"model": "HRGBIC"}
    assert diagnostics["entry"]["options"] == {"register_effect_studio": True}
    assert diagnostics["entry"]["unique_id"] == "**REDACTED**"
    text = json.dumps(diagnostics)
    assert ADDRESS not in text and ADDRESS.replace(":", "").lower() not in text


async def test_discovery_and_manual_entry_create_the_same_entry(hass, lamp) -> None:
    await hass.async_block_till_done()
    # The manifest matcher may already have started discovery for the lamp; otherwise start it.
    if not hass.config_entries.flow.async_progress_by_handler(DOMAIN):
        await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "bluetooth"}, data=bluetooth.async_last_service_info(hass, ADDRESS)
        )
    (discovered,) = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert (discovered["step_id"], discovered["context"]["title_placeholders"]) == (
        "bluetooth_confirm",
        {"name": "HRGBIC"},
    )
    discovered = await hass.config_entries.flow.async_configure(discovered["flow_id"], {})
    assert discovered["step_id"] == "effect_studio"
    discovered = await hass.config_entries.flow.async_configure(discovered["flow_id"], {"register_effect_studio": True})
    assert discovered["type"] is FlowResultType.CREATE_ENTRY
    created = discovered["result"]
    assert (created.unique_id, created.title, created.data, created.options) == (
        ADDRESS,
        "Govee HRGBIC",
        {"model": "HRGBIC"},
        {"register_effect_studio": True},
    )
    await hass.config_entries.async_unload(created.entry_id)
    await hass.config_entries.async_remove(created.entry_id)

    manual = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    with patch("custom_components.ha_govee_led_ble.config_flow.async_validate_ble_connection"):
        manual = await hass.config_entries.flow.async_configure(
            manual["flow_id"], {"address": "aa-bb-cc-dd-ee-ff", "model": "HRGBIC"}
        )
    manual = await hass.config_entries.flow.async_configure(manual["flow_id"], {"register_effect_studio": False})
    assert manual["type"] is FlowResultType.CREATE_ENTRY
    assert (manual["result"].unique_id, manual["result"].data) == (ADDRESS, {"model": "HRGBIC"})
    await hass.config_entries.async_unload(manual["result"].entry_id)


@pytest.mark.parametrize(
    ("typed", "error"),
    [
        ("aa-bb-cc-dd-ee-ff", None),
        ("aabbccddeeff", None),
        (" AA:BB:CC:DD:EE:FF ", None),
        ("AA:BBCCDD-EEFF", None),
        ("aa:bb:cc:dd:ee", "invalid_address"),
        ("zz:bb:cc:dd:ee:ff", "invalid_address"),
    ],
)
async def test_a_typed_address_becomes_the_unique_id(hass, lamp, typed, error) -> None:
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    with patch("custom_components.ha_govee_led_ble.config_flow.async_validate_ble_connection"):
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"address": typed, "model": "HRGBIC"})

    if error is not None:
        assert flow["errors"] == {"address": error}
    else:
        assert flow["step_id"] == "effect_studio"
        assert hass.config_entries.flow.async_get(flow["flow_id"])["context"]["unique_id"] == ADDRESS


async def test_unknown_advertisement_is_ignored(hass) -> None:
    info = bluetooth.BluetoothServiceInfo("Unknown", ADDRESS, -60, {}, {}, [], "local")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "not_supported")


async def test_manual_model_mismatch_prevents_connection(hass) -> None:
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    with patch("custom_components.ha_govee_led_ble.config_flow.async_validate_ble_connection") as validate:
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"address": ADDRESS, "model": "HPART"})
    assert result["errors"] == {"base": "model_mismatch"}
    validate.assert_not_awaited()


@pytest.mark.parametrize("lamp", ["HPART"], indirect=True)
async def test_lamp_without_effects_skips_studio(hass, lamp) -> None:
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    with patch("custom_components.ha_govee_led_ble.config_flow.async_validate_ble_connection"):
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"address": ADDRESS, "model": "HPART"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.options == {}
    await hass.config_entries.async_unload(entry.entry_id)


async def test_correcting_model_drops_only_effect_preferences(hass, setup_entry) -> None:
    options = {"register_effect_studio": False, "effect_categories": ["scenes"], "prefix_effect_names": True}
    entry = await setup_entry("HPART", options=options)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    mismatch = await hass.config_entries.flow.async_configure(flow["flow_id"], {"model": "HPART"})
    assert mismatch["errors"] == {"base": "model_mismatch"}
    assert entry.options == options
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"model": MODEL.sku})
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {"model": MODEL.sku}
    assert entry.options == {"register_effect_studio": False}


async def test_reconfiguring_to_the_same_model_keeps_the_effect_options(hass, setup_entry) -> None:
    options = {"effect_categories": ["scenes"], "prefix_effect_names": True, "always_include_custom_effects": True}
    entry = await setup_entry(MODEL.sku, options=options)

    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"model": "HRGBIC"})
    await hass.async_block_till_done()

    assert result["reason"] == "reconfigure_successful"
    assert entry.options == options


async def test_options_keep_their_keys(hass, setup_entry) -> None:
    entry = await setup_entry(MODEL.sku, options={"keep_me": 1})

    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert form["step_id"] == "init"
    defaults = {str(key): key.default() for key in form["data_schema"].schema}
    result = await hass.config_entries.options.async_configure(form["flow_id"], defaults | {"reactive": False})
    await hass.async_block_till_done()

    assert entry.options == {
        "keep_me": 1,
        "register_effect_studio": True,
        "effect_categories": ["scenes", "effects", "multi_layered", "advanced"],
        "prefix_effect_names": False,
        "always_include_custom_effects": False,
    }
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_reconfiguring_a_stored_name_in_another_case_keeps_the_effect_options(hass, setup_entry) -> None:
    entry = await setup_entry(MODEL.sku, data={"model": "hrgbic"}, options={"effect_categories": ["scenes"]})
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    await hass.config_entries.flow.async_configure(flow["flow_id"], {"model": MODEL.sku})
    await hass.async_block_till_done()
    assert (entry.data["model"], entry.options) == (MODEL.sku, {"effect_categories": ["scenes"]})


async def test_a_different_model_seen_during_setup_is_not_added(hass) -> None:
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    with (
        patch("custom_components.ha_govee_led_ble.config_flow.bluetooth.async_last_service_info", return_value=None),
        patch("custom_components.ha_govee_led_ble.config_flow.async_validate_ble_connection"),
    ):
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"address": ADDRESS, "model": MODEL.sku})
    assert flow["step_id"] == "effect_studio"
    seen = bluetooth.BluetoothServiceInfo("ihoment_HPART_EEFF", ADDRESS, -60, {}, {}, [], "local")
    with patch("custom_components.ha_govee_led_ble.config_flow.bluetooth.async_last_service_info", return_value=seen):
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"register_effect_studio": True})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "model_mismatch")
    assert not hass.config_entries.async_entries(DOMAIN)
