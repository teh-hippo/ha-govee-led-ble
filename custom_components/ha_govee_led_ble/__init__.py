"""Govee LED BLE integration."""

import logging
from typing import Any
from urllib.parse import urlencode

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
    CONF_EFFECT_CATEGORIES,
    CONF_EFFECT_FAMILIES,
    CONF_MODEL,
    CONF_PREFIX_EFFECT_NAMES,
    CONF_REGISTER_EFFECT_STUDIO,
    CONFIG_ENTRY_VERSION,
    DOMAIN,
    ISSUES_URL,
    address_id,
)
from .coordinator import GoveeCoordinator
from .defaults import async_setup_defaults
from .effect_names import every_category
from .models.catalogue import catalogue, studio
from .models.registry import MODELS, model_from_ble_name, resolve_model
from .models.vocab import CameraControl, Model, Switch, any_identity, outcomes
from .protocol.frame import schema_root
from .services import async_register_services, async_register_studio_services
from .storage import async_restore
from .studio import async_setup_studio, entry_removed, get_studio
from .studio.panel import async_update_panel, editor_url
from .studio.websocket import async_register as async_register_studio_websocket

type GoveeConfigEntry = ConfigEntry[GoveeCoordinator]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.LIGHT, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]
_LOGGER = logging.getLogger(__name__)
_EXPERIMENTAL_OPTION_RETIRED = 2  # entries before this version may carry the retired "experimental" option

# Unique_id suffixes of entities no longer offered. Their registry rows are removed
# at setup, so no entity may be created with a unique_id that ends in one of these.
_LEGACY_SUFFIXES = (
    *("_active_mode", "_blank_screen", "_effect_preview", "_music_daynight_segments", "_music_daynight_speed"),
    *("_music_fountain_direction", "_music_hopping_brightness", "_music_piano_key_count", "_music_sensitivity"),
    *("_music_separation_gradient", "_music_separation_point", "_music_style", "_poweroff_memory", "_reduce_motion"),
    *("_relative_brightness", "_relative_brightness_bottom", "_relative_brightness_left"),
    *("_relative_brightness_right", "_relative_brightness_top", "_scene_speed", "_sleep_timer"),
    *("_sleep_timer_duration", "_video_brightness", "_video_capture_region", "_video_saturation"),
    *("_video_sound_effects", "_video_sound_effects_softness", "_wakeup_timer", "_wakeup_timer_time"),
    *("_white_brightness", "_white_balance_blue", "_white_balance", "_white_balance_preset", "_white_balance_red"),
    *("_music_calm", "_music_mode"),
    *("_limit", "_power_off_memory", "_left_bar_enabled", "_middle_enabled", "_right_bar_enabled"),
    "_configured_strings",
)
# Rows a model keeps where any identity gives camera controls, though setup creates them for some identities only.
_CAMERA_SUFFIXES = (*(f"_{control}" for control in CameraControl), "_camera_status")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    await hass.async_add_executor_job(_load_model_files)
    async_register_services(hass)
    loaded = None
    if await async_restore(hass):
        await async_setup_defaults(hass)
        loaded = await async_setup_studio(hass)
    if loaded is not None:
        async_register_studio_websocket(hass)
        async_register_studio_services(hass)
    await async_update_panel(hass, studio=loaded is not None)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    options = dict(entry.options)
    if entry.version < _EXPERIMENTAL_OPTION_RETIRED:
        options.pop("experimental", None)
    data = dict(entry.data)
    sku = resolve_model(data.get(CONF_MODEL))
    if sku is None:
        sku = next((candidate for candidate in MODELS if candidate in entry.title.upper()), None)
    if sku is not None:
        data[CONF_MODEL] = sku
        options.pop(CONF_EFFECT_FAMILIES, None)
        options.setdefault(CONF_EFFECT_CATEGORIES, list(every_category(MODELS[sku])))
        options.setdefault(CONF_PREFIX_EFFECT_NAMES, False)
        options.setdefault(CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS, False)
    hass.config_entries.async_update_entry(entry, data=data, options=options, version=CONFIG_ENTRY_VERSION)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GoveeConfigEntry) -> bool:
    assert entry.unique_id is not None
    raw = entry.data.get(CONF_MODEL)
    sku = resolve_model(raw)
    issue_id = f"unsupported_model_{entry.entry_id}"
    if sku is None:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="unsupported_model",
            translation_placeholders={"model": str(raw or "missing")},
        )
        return False
    info = bluetooth.async_last_service_info(hass, entry.unique_id, connectable=True)
    advertised = model_from_ble_name(info.name) if info is not None else None
    if advertised is not None and advertised != sku:
        _LOGGER.info("Migrating config entry %s from %s to advertised model %s", entry.entry_id, sku, advertised)
        _switch_model(hass, entry, sku, advertised)
        sku = advertised
    ir.async_delete_issue(hass, DOMAIN, issue_id)

    coordinator = GoveeCoordinator(hass, entry, MODELS[sku])
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _flag_music_mode_replaced(hass, entry)
    _flag_unlisted_protocol_id(hass, entry, coordinator)
    _cleanup_legacy_entities(hass, entry, MODELS[sku])
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _link_studio(hass, entry)
    return True


def _load_model_files() -> None:
    """Import and read every model's files here, off the event loop: Studio lists every model, and an entry may
    switch model or never load, so later uses on the loop only ever hit the caches."""
    for model in MODELS.values():
        schema_root(model.schema)
        studio(model.folder)
        for outcome in outcomes(model):
            if outcome.scenes is not None:
                catalogue(outcome.scenes.catalogue, outcome.scenes.compatible)


def _link_studio(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The device page links to this light's Studio page while Studio is registered for it."""
    assert entry.unique_id is not None
    registry = dr.async_get(hass)
    device = registry.async_get_device_by_identifier((DOMAIN, entry.unique_id), entry.entry_id)
    if device is not None:
        linked = entry.options.get(CONF_REGISTER_EFFECT_STUDIO, True) and bool(entry.runtime_data.effect_categories)
        registry.async_update_device(device.id, configuration_url=editor_url(entry.entry_id) if linked else None)


async def async_unload_entry(hass: HomeAssistant, entry: GoveeConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, f"unsupported_model_{entry.entry_id}")
    ir.async_delete_issue(hass, DOMAIN, f"unlisted_protocol_id_{entry.entry_id}")
    entry_removed(hass, entry.entry_id)
    await async_update_panel(hass, studio=get_studio(hass) is not None, excluding=entry.entry_id)


def _switch_model(hass: HomeAssistant, entry: ConfigEntry, old: str, new: str) -> None:
    """The device advertises another registered model: follow it, keeping what the user customised."""
    options = dict(entry.options)
    options.pop(CONF_EFFECT_FAMILIES, None)
    if CONF_EFFECT_CATEGORIES in options:
        supported = every_category(MODELS[new])
        selected = options[CONF_EFFECT_CATEGORIES]
        kept = [c for c in supported if c in selected] if isinstance(selected, list) else []
        if supported:
            options[CONF_EFFECT_CATEGORIES] = kept or list(supported)
        else:
            options.pop(CONF_EFFECT_CATEGORIES)
    title = f"Govee {new}" if entry.title == f"Govee {old}" else entry.title
    hass.config_entries.async_update_entry(entry, title=title, data={**entry.data, CONF_MODEL: new}, options=options)
    entry_removed(hass, entry.entry_id)  # per-device Studio records and defaults belong to the old model
    registry = dr.async_get(hass)
    assert entry.unique_id is not None
    device = registry.async_get_device_by_identifier((DOMAIN, entry.unique_id), entry.entry_id)
    if device is not None:
        updates: dict[str, Any] = {"model": new}
        if device.name in (None, f"Govee {old}"):
            updates["name"] = f"Govee {new}"
        registry.async_update_device(device.id, **updates)


def _flag_music_mode_replaced(hass: HomeAssistant, entry: ConfigEntry) -> None:
    old = er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{address_id(entry.unique_id or '')}_music_mode")
    if old is not None:
        ir.async_create_issue(
            hass,
            DOMAIN,
            "music_mode_replaced",
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="music_mode_replaced",
            translation_placeholders={"old": old},
        )


def _flag_unlisted_protocol_id(hass: HomeAssistant, entry: ConfigEntry, coordinator: GoveeCoordinator) -> None:
    """A protocol ID the model does not list is our miss: ask for a report, pre-filled with what identifies the lamp."""
    issue_id = f"unlisted_protocol_id_{entry.entry_id}"
    identity, model = coordinator.device.identity, coordinator.model
    if identity.protocol_id is None or identity.protocol_id in model.protocol_ids:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return
    facts = {
        "model": model.sku,
        "protocol_id": "/".join(map(str, identity.protocol_id)),
        "firmware": str(identity.firmware),
        "hardware": str(identity.hardware),
    }
    title = f"{model.sku}: unlisted protocol ID {facts['protocol_id']}"
    body = "\n".join(f"- {name.replace('_', ' ').capitalize()}: {value}" for name, value in facts.items())
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="unlisted_protocol_id",
        translation_placeholders=facts,
        learn_more_url=f"{ISSUES_URL}/new?{urlencode({'title': title, 'body': body})}",
    )


def _cleanup_legacy_entities(hass: HomeAssistant, entry: ConfigEntry, model: Model) -> None:
    widest = any_identity(model)
    switches = tuple(f"_{switch.value}" for switch in Switch if switch not in widest.switches)
    live = {f"_{part.key}_enabled" for part in widest.parts}  # a part's switch, whose old name it keeps
    camera = () if widest.camera_controls else _CAMERA_SUFFIXES
    retired = tuple(suffix for suffix in (*_LEGACY_SUFFIXES, *switches, *camera) if suffix not in live)
    registry = er.async_get(hass)
    for row in er.async_entries_for_config_entry(registry, entry.entry_id):
        if row.unique_id.endswith(retired):
            registry.async_remove(row.entity_id)
