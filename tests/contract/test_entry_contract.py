"""Stored config entries, registry rows and options load unchanged, and HRGBIC offers its scene names."""

import json
from typing import Any
from unittest.mock import patch

import probatio as vol
import pytest
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.catalogue import scenes
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from tests.conftest import govee_entry
from tests.fake_lamp import ADDRESS, WHITE, Domain
from tests.lamps import HRGBIC as MODEL

assert MODEL.scenes is not None
SCENE = next(iter(scenes(MODEL.scenes.catalogue).values())).label
LAMP_SKU = MODEL.sku
ENTITY = "light.govee_hrgbic"
CATEGORIES = ["scenes", "effects", "multi_layered", "reactive", "advanced"]


@pytest.fixture(autouse=True)
def _lamp_in_range(lamp) -> None:
    pass


async def test_current_entry_and_registry_rows_load_unchanged(hass, setup_entry) -> None:
    """A version-8 entry and the light row it created keep their ids; nothing else is created."""
    entry = govee_entry(MODEL.sku, options={"register_effect_studio": True, "connection_mode": "hold"})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "light", DOMAIN, "aabbccddeeff", config_entry=entry, has_entity_name=True, suggested_object_id="govee_hrgbic"
    )

    await setup_entry(entry)

    assert entry.state is ConfigEntryState.LOADED
    assert (entry.version, entry.minor_version, entry.title) == (8, 1, "Govee HRGBIC")
    assert entry.data == {"model": "HRGBIC"}
    assert entry.options == {"register_effect_studio": True, "connection_mode": "hold"}
    assert entry.runtime_data.device.link.hold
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


@pytest.mark.parametrize(
    ("version", "title", "data", "options", "expected"),
    [
        pytest.param(
            1,
            "Govee HRGBIC Lamp",
            {},
            {"experimental": {"timers": True}, "keep_me": 1},
            {"keep_me": 1, "effect_categories": CATEGORIES},
            id="v1-model-from-title",
        ),
        pytest.param(
            7,
            "Govee HRGBIC",
            {"model": "hrgbic"},
            {"effect_families": ["music"], "prefix_effect_names": True},
            {"effect_categories": CATEGORIES, "prefix_effect_names": True},
            id="v7-legacy-families",
        ),
    ],
)
async def test_old_entries_migrate_as_before(hass, setup_entry, version, title, data, options, expected) -> None:
    entry = await setup_entry(MODEL.sku, version=version, title=title, data=data, options=options)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 8
    assert entry.data == {"model": "HRGBIC"}
    assert entry.title == title
    assert entry.options == {"prefix_effect_names": False, "always_include_custom_effects": False, **expected}


async def test_legacy_families_still_filter_names_until_categories_are_saved(hass, setup_entry) -> None:
    await setup_entry(MODEL.sku, options={"effect_families": ["music"]})

    effects = hass.states.get(ENTITY).attributes["effect_list"]
    assert effects[0] == "off" and len(effects) > 1 and SCENE not in effects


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
    assert diagnostics["coordinator"] is None


async def test_a_firmware_change_sets_the_lamp_up_again(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    newer = hass.states.get(ENTITY).attributes["effect_list"]

    lamp.versions[Domain.firmware] = b"1.05.00"  # an update reboots the lamp, which ends the link
    lamp.clients[-1].lost(lamp.clients[-1])
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(ENTITY).attributes["effect_list"] != newer  # scene format 0 runs fewer scenes


async def test_a_lost_link_keeps_the_effect_list(hass, setup_entry, lamp) -> None:
    await setup_entry(MODEL.sku)
    listed = hass.states.get(ENTITY).attributes["effect_list"]

    client = lamp.clients[-1]
    client.lost(client)
    await hass.async_block_till_done()

    assert hass.states.get(ENTITY).attributes["effect_list"] == listed


@pytest.mark.parametrize(("mode", "seconds"), [("release", 30), ("hold", MODEL.pacing.hold_poll)])
async def test_the_poll_follows_the_connection_mode(hass, setup_entry, lamp, mode, seconds) -> None:
    entry = await setup_entry(MODEL.sku, options={"register_effect_studio": True, "connection_mode": mode})

    assert entry.runtime_data.update_interval.total_seconds() == seconds


async def test_a_lamp_out_of_range_is_not_connected_to(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    await entry.runtime_data.device.release()
    clients = len(lamp.clients)

    with patch("homeassistant.components.bluetooth.async_address_present", return_value=False):
        await entry.runtime_data.async_refresh()

    assert not entry.runtime_data.last_update_success
    assert "not in range" in str(entry.runtime_data.last_exception)
    assert len(lamp.clients) == clients  # no connection was attempted


async def test_a_held_link_reconnects_when_the_lamp_ends_it(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku, options={"register_effect_studio": True, "connection_mode": "hold"})
    client = lamp.clients[-1]

    client.lost(client)
    await hass.async_block_till_done()

    assert lamp.clients[-1] is not client and entry.runtime_data.device.link.connected


async def test_legacy_entities_are_removed_but_the_light_survives(hass, setup_entry) -> None:
    entry = govee_entry(MODEL.sku)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    suffixes = [
        "_music_mode",
        "_scene_speed",
        "_gradual",
        "_power_on_behaviour",
        "_configured_strings",
        "_left_bar_enabled",
        "_camera_status",
        "_white_balance",
    ]
    for suffix in suffixes:
        registry.async_get_or_create("select", DOMAIN, f"aabbccddeeff{suffix}", config_entry=entry)
    light = registry.async_get_or_create("light", DOMAIN, "aabbccddeeff", config_entry=entry)

    await setup_entry(entry)

    remaining = {row.unique_id for row in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert remaining == {"aabbccddeeff"}
    assert registry.async_get(light.entity_id) is not None
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "music_mode_replaced")
    assert issue is not None and issue.translation_key == "music_mode_replaced"


async def test_unknown_model_raises_the_same_repair(hass, setup_entry) -> None:
    entry = await setup_entry(MODEL.sku, data={"model": "H0000"})

    assert entry.state is ConfigEntryState.SETUP_ERROR
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"unsupported_model_{entry.entry_id}")
    assert issue is not None and issue.translation_placeholders == {"model": "H0000"}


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
        "paint_segments",
        "set_dreamview_member_brightness",
        "set_dreamview_member_connect",
        "set_dreamview_same_brightness",
        "set_dreamview_saturation",
        "set_dreamview_sound_effects",
        "set_dreamview_switch",
        "set_dreamview_video_settings",
        "set_segment_brightness",
        "set_segment_color",
        "set_segment_color_temp",
    ]

    calls: dict[str, dict[str, Any]] = {
        "set_segment_color": {"segments": ["1", 2], "color": [0, 255, 0]},
        "paint_segments": {"groups": [{"segments": [3], "rgb_color": [200, 0, 100]}], "rgb_scale": "50"},
        "set_segment_color_temp": {"segments": [4], "color_temp_kelvin": "3000"},
        "set_segment_brightness": {"segments": [5], "brightness": 40},
    }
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
        ("set_segment_color", {"segments": [1.5], "color": [0, 0, 0]}),
        ("set_segment_brightness", {"segments": [True], "brightness": 10}),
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
            {"entity_id": ENTITY, "segments": [MODEL.commands.segments + 1], "color": [1, 2, 3]},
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


async def test_options_offer_release_by_default_and_keep_their_keys(hass, setup_entry) -> None:
    entry = await setup_entry(MODEL.sku, options={"effect_families": ["scenes"], "keep_me": 1})

    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert form["step_id"] == "init"
    defaults = {str(key): key.default() for key in form["data_schema"].schema}
    assert defaults["connection_mode"] == "release"
    result = await hass.config_entries.options.async_configure(form["flow_id"], defaults | {"reactive": False})
    await hass.async_block_till_done()

    assert entry.options == {
        "keep_me": 1,
        "connection_mode": "release",
        "register_effect_studio": True,
        "effect_categories": ["scenes", "effects", "multi_layered", "advanced"],
        "prefix_effect_names": False,
        "always_include_custom_effects": False,
    }
    assert "show_experimental_feedback" not in defaults  # Studio shows that notice only for Experimental models
    assert result["type"] is FlowResultType.CREATE_ENTRY
