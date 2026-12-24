"""Govee LED BLE integration."""

from urllib.parse import urlencode

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.typing import ConfigType

from .const import CONF_MODEL, CONF_REGISTER_EFFECT_STUDIO, DOMAIN, ISSUES_URL
from .coordinator import ENCRYPTION_LATCHES, GoveeCoordinator
from .defaults import async_setup_defaults
from .migration import async_upgrade_profiles
from .models import catalogue
from .models.product import Product
from .models.registry import MODELS, model_from_ble_name, resolve_model
from .protocol.frame import schema_root
from .services import async_register_services, async_register_studio_services
from .studio import async_setup_studio, entry_removed, get_studio
from .studio.panel import async_update_panel, editor_url
from .studio.websocket import async_register as async_register_studio_websocket

type GoveeConfigEntry = ConfigEntry[GoveeCoordinator]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BUTTON, Platform.LIGHT, Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]


async def async_setup(hass: HomeAssistant, _config: ConfigType) -> bool:
    async_register_services(hass)
    upgraded = await async_upgrade_profiles(hass)
    defaults = await async_setup_defaults(hass)
    loaded = await async_setup_studio(hass)
    if upgraded and defaults is not None and loaded is not None:
        ir.async_delete_issue(hass, DOMAIN, "studio_storage")
    else:
        ir.async_create_issue(
            hass,
            DOMAIN,
            "studio_storage",
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="studio_storage",
            learn_more_url="https://github.com/teh-hippo/ha-govee-led-ble/blob/master/docs/compatibility.md#open-upgrade-gaps",
        )
    if loaded is not None:
        async_register_studio_websocket(hass)
        async_register_studio_services(hass)
    await async_update_panel(hass, studio=loaded is not None)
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
    ir.async_delete_issue(hass, DOMAIN, issue_id)
    info = bluetooth.async_last_service_info(hass, entry.unique_id, connectable=True)
    advertised = model_from_ble_name(info.name) if info is not None else None
    if advertised is not None and advertised != sku:
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="model_mismatch",
            translation_placeholders={"configured": sku, "advertised": advertised},
        )
    model = MODELS[sku]
    await hass.async_add_executor_job(_warm_entry, model)

    coordinator = GoveeCoordinator(hass, entry, model)
    entry.runtime_data = coordinator
    coordinator.device.on_unexpected = lambda: _flag_unexpected(hass, entry, coordinator)
    entry.async_on_unload(lambda: _clear_unexpected(hass, entry))
    await async_update_panel(hass, studio=get_studio(hass) is not None)
    await coordinator.async_config_entry_first_refresh()
    _flag_unlisted_protocol_id(hass, entry, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _link_studio(hass, entry)
    return True


def _link_studio(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The device page links to this light's Studio page while Studio is registered for it."""
    assert entry.unique_id is not None
    registry = dr.async_get(hass)
    device = registry.async_get_device_by_identifier((DOMAIN, entry.unique_id), entry.entry_id)
    if device is not None:
        linked = entry.options.get(CONF_REGISTER_EFFECT_STUDIO, True) and bool(entry.runtime_data.effect_categories)
        registry.async_update_device(device.id, configuration_url=editor_url(entry.entry_id) if linked else None)


async def async_unload_entry(hass: HomeAssistant, entry: GoveeConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    await async_update_panel(hass, studio=get_studio(hass) is not None)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, f"unsupported_model_{entry.entry_id}")
    ir.async_delete_issue(hass, DOMAIN, f"unlisted_protocol_id_{entry.entry_id}")
    ir.async_delete_issue(hass, DOMAIN, f"unexpected_messages_{entry.entry_id}")
    if entry.unique_id is not None:
        hass.data.get(ENCRYPTION_LATCHES, {}).pop(entry.unique_id, None)
    entry_removed(hass, entry.entry_id)
    await async_update_panel(hass, studio=get_studio(hass) is not None, excluding=entry.entry_id)


def _warm_entry(model: Product) -> None:
    schema_root(model.schema)
    catalogue.warm_scenes(model)
    _ = model.required_reads


def _flag_unlisted_protocol_id(hass: HomeAssistant, entry: ConfigEntry, coordinator: GoveeCoordinator) -> None:
    """A protocol ID the model does not list is our miss: ask for a report, pre-filled with what identifies the lamp."""
    issue_id = f"unlisted_protocol_id_{entry.entry_id}"
    identity, model = coordinator.device.identity, coordinator.model
    if not coordinator.unlisted_protocol_id:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return
    facts = {
        "model": model.sku,
        "protocol_id": str(identity.protocol_id),
        "using_protocol_id": str(identity.selection.effective),
        "firmware": str(identity.firmware),
        "hardware": str(identity.hardware),
    }
    title = f"{model.sku}: unlisted protocol ID {facts['protocol_id']}"
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        config_entry_id=entry.entry_id,
        is_persistent=True,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="unlisted_protocol_id",
        translation_placeholders=facts,
        learn_more_url=_report_url(title, facts),
    )


def _report_url(title: str, facts: dict[str, str]) -> str:
    body = "\n".join(f"- {name.replace('_', ' ').capitalize()}: {value}" for name, value in facts.items())
    return f"{ISSUES_URL}/new?{urlencode({'title': title, 'body': body})}"


def _clear_unexpected(hass: HomeAssistant, entry: ConfigEntry) -> None:
    issue_id = f"unexpected_messages_{entry.entry_id}"
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    if issue is not None and issue.dismissed_version is None:  # deleting it would forget that it was ignored
        ir.async_delete_issue(hass, DOMAIN, issue_id)


def _flag_unexpected(hass: HomeAssistant, entry: ConfigEntry, coordinator: GoveeCoordinator) -> None:
    """One notice per light, listing everything it did that its model should cover."""
    identity, sku = coordinator.device.identity, coordinator.model.sku
    if not (found := coordinator.device.unexpected.reportable):
        _clear_unexpected(hass, entry)
        return
    messages = ", ".join(sorted({item.message for item in found}))
    facts = {
        "model": sku,
        "protocol_id": str(identity.protocol_id),
        "firmware": str(identity.firmware),
        "hardware": str(identity.hardware),
        "messages": messages,
    }
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"unexpected_messages_{entry.entry_id}",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="unexpected_messages",
        translation_placeholders={"name": entry.title, **facts},
        learn_more_url=_report_url(f"{sku}: unexpected {messages}", facts),
    )
