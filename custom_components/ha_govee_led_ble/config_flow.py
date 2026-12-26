"""Config flow: Bluetooth discovery, manual entry, reconfigure and options."""

import logging
import re
from typing import Any

import probatio as vol
from bleak.exc import BleakError
from bleak_retry_connector import BleakNotFoundError, BleakOutOfConnectionSlotsError
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback
from homeassistant.helpers.device_registry import format_mac
from homeassistant.util.hass_dict import HassKey

from .const import (
    CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
    CONF_CONNECTION_MODE,
    CONF_EFFECT_CATEGORIES,
    CONF_MODEL,
    CONF_PREFIX_EFFECT_NAMES,
    CONF_REGISTER_EFFECT_STUDIO,
    CONFIG_ENTRY_VERSION,
    CONNECTION_MODE_HOLD,
    CONNECTION_MODE_RELEASE,
    DOMAIN,
)
from .effect_names import every_category
from .models.registry import MODELS, discovery_model_from_ble_name, model_from_ble_name, resolve_model
from .protocol.advertisement import protocol_ids
from .runtime.ble_connection import (
    async_identifying_advertisement,
    async_scan_for_protocol_id,
    async_validate_ble_connection,
)
from .runtime.identity import Identity, ProtocolConflictError
from .studio import entry_removed

_LOGGER = logging.getLogger(__name__)
_ADDRESS = re.compile(r"[0-9A-F]{12}")
_DISCOVERY_SCANS: HassKey[set[str]] = HassKey(f"{DOMAIN}_discovery_scans")


def _normalise_address(address: str) -> str:
    """Any mix of `:` and `-` separators, in HA's MAC format, upper-case as the unique_id stores it."""
    compact = address.strip().upper().replace(":", "").replace("-", "")
    if not _ADDRESS.fullmatch(compact):
        raise ValueError("invalid BLE address")
    return format_mac(compact).upper()


def _log_validation_failure(err: BleakError | TimeoutError) -> None:
    details = " ".join((str(err), *getattr(err, "__notes__", ())))
    details = re.sub(r"(?i)(?:[0-9a-f]{2}[:_-]){5}[0-9a-f]{2}|[0-9a-f]{12}", "<address>", details)
    _LOGGER.debug("Bluetooth connection validation failed (%s): %s", type(err).__name__, details)


def _protocol_error(sku: str, info: BluetoothServiceInfo | None, *, discovery: bool = False) -> str | None:
    if info is None:
        return None
    received = bool(protocol_ids(info.manufacturer_data))
    identity = Identity(MODELS[sku])
    identity.advertisement(info.manufacturer_data, info.name)
    try:
        _ = identity.protocol_id
    except ProtocolConflictError:
        return "unsupported_protocol_id" if received else "missing_protocol_id"
    policy = identity.model.identity
    if discovery and (
        (policy.require_named_protocol_id and not identity.protocol_known)
        or not policy.accepts_discovery_name(info.name, has_protocol_id=received)
    ):
        return "not_supported"
    return None


class GoveeConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = CONFIG_ENTRY_VERSION

    _model: str

    @staticmethod
    @callback
    def async_get_options_flow(_config_entry: ConfigEntry) -> GoveeOptionsFlow:
        return GoveeOptionsFlow()

    async def _advertisement_error(self, address: str, model: str) -> str | None:
        info = await async_identifying_advertisement(self.hass, address, MODELS[model])
        if info is not None and (advertised := model_from_ble_name(info.name)) is not None and advertised != model:
            return "model_mismatch"
        return _protocol_error(model, info)

    async def _claim(self, address: str) -> None:
        await self.async_set_unique_id(address.strip().upper())
        self._abort_if_unique_id_configured()

    async def async_step_bluetooth(self, discovery_info: BluetoothServiceInfo) -> ConfigFlowResult:
        model = discovery_model_from_ble_name(discovery_info.name)
        if model is None:
            return self.async_abort(reason="not_supported")
        error = _protocol_error(model, discovery_info, discovery=True)
        scanned = self.hass.data.setdefault(_DISCOVERY_SCANS, set())
        if (
            error
            and not protocol_ids(discovery_info.manufacturer_data)
            and not MODELS[model].identity.name_settles_controller(discovery_info.name)
            and (address := discovery_info.address) not in scanned
        ):
            await self._claim(address)  # a configured lamp needs no scan
            scanned.add(address)
            info = await async_scan_for_protocol_id(self.hass, address)
            error = _protocol_error(model, info or discovery_info, discovery=True)
        if error:
            bluetooth.async_clear_address_from_match_history(self.hass, discovery_info.address)
            return self.async_abort(reason=error)
        await self._claim(discovery_info.address)
        self._model = model
        self.context["title_placeholders"] = {"name": model}  # the model only, never the name or address
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="bluetooth_confirm", description_placeholders={"model": self._model})
        return await self.async_step_effect_studio()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self._user_form()
        try:
            address = _normalise_address(user_input[CONF_ADDRESS])
        except ValueError:
            return self._user_form({CONF_ADDRESS: "invalid_address"})
        await self.async_set_unique_id(address, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        model = user_input[CONF_MODEL]
        if error := await self._advertisement_error(address, model):
            return self._user_form({"base": error})
        try:
            await async_validate_ble_connection(self.hass, address)
        except BleakNotFoundError as err:
            _log_validation_failure(err)
            return self._user_form({"base": "device_not_found"})
        except BleakOutOfConnectionSlotsError as err:
            _log_validation_failure(err)
            return self._user_form({"base": "no_connection_slots"})
        except (BleakError, TimeoutError) as err:
            _log_validation_failure(err)
            return self._user_form({"base": "cannot_connect"})
        except Exception:
            _LOGGER.exception("Unexpected error validating a Govee BLE device")
            return self._user_form({"base": "unknown"})
        self._abort_if_unique_id_configured()
        self._model = model
        return await self.async_step_effect_studio()

    async def async_step_effect_studio(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        options = {}
        if every_category(MODELS[self._model]):
            if user_input is None:
                return self.async_show_form(
                    step_id="effect_studio",
                    data_schema=vol.Schema({vol.Required(CONF_REGISTER_EFFECT_STUDIO, default=True): bool}),
                )
            options[CONF_REGISTER_EFFECT_STUDIO] = user_input[CONF_REGISTER_EFFECT_STUDIO]
        self._abort_if_unique_id_configured()
        assert self.unique_id is not None
        if error := await self._advertisement_error(self.unique_id, self._model):
            return self.async_abort(reason=error)
        return self.async_create_entry(title=f"Govee {self._model}", data={CONF_MODEL: self._model}, options=options)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        if user_input is None:
            return self._reconfigure_form(entry)
        model = user_input[CONF_MODEL]
        assert entry.unique_id is not None
        if error := await self._advertisement_error(entry.unique_id, model):
            return self._reconfigure_form(entry, {"base": error})
        dropped: set[str] = set()
        if model != resolve_model(
            entry.data.get(CONF_MODEL)
        ):  # effect options and Studio records belong to the old model
            entry_removed(self.hass, entry.entry_id)
            dropped = {
                CONF_EFFECT_CATEGORIES,
                CONF_PREFIX_EFFECT_NAMES,
                CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
            }
        return self.async_update_reload_and_abort(
            entry,
            title=f"Govee {model}",
            data={**entry.data, CONF_MODEL: model},
            options={key: value for key, value in entry.options.items() if key not in dropped},
        )

    def _user_form(self, errors: dict[str, str] | None = None) -> ConfigFlowResult:
        schema = vol.Schema({vol.Required(CONF_ADDRESS): str, vol.Required(CONF_MODEL): vol.In(list(MODELS))})
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    def _reconfigure_form(self, entry: ConfigEntry, errors: dict[str, str] | None = None) -> ConfigFlowResult:
        default = resolve_model(entry.data.get(CONF_MODEL)) or next(iter(MODELS))
        schema = vol.Schema({vol.Required(CONF_MODEL, default=default): vol.In(list(MODELS))})
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)


class GoveeOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        sku = resolve_model(self.config_entry.data.get(CONF_MODEL))
        if sku is None:
            return self.async_abort(reason="not_supported")
        model = MODELS[sku]
        supported = every_category(model)
        current = self.config_entry.options
        if user_input is not None:
            options = dict(current)
            options[CONF_CONNECTION_MODE] = user_input[CONF_CONNECTION_MODE]
            if supported:
                options[CONF_REGISTER_EFFECT_STUDIO] = user_input[CONF_REGISTER_EFFECT_STUDIO]
                options[CONF_EFFECT_CATEGORIES] = [category for category in supported if user_input[category]]
                options[CONF_PREFIX_EFFECT_NAMES] = user_input[CONF_PREFIX_EFFECT_NAMES]
                options[CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS] = user_input[CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS]
            return self.async_create_entry(data=options)
        selected = current.get(CONF_EFFECT_CATEGORIES, list(supported))
        modes = {CONNECTION_MODE_RELEASE: "Release", CONNECTION_MODE_HOLD: "Hold"}
        schema: dict[Any, Any] = {
            vol.Required(CONF_CONNECTION_MODE, default=current.get(CONF_CONNECTION_MODE, CONNECTION_MODE_RELEASE)): (
                vol.In(modes)
            )
        }
        if supported:
            schema[
                vol.Required(CONF_REGISTER_EFFECT_STUDIO, default=current.get(CONF_REGISTER_EFFECT_STUDIO, True))
            ] = bool
            schema |= {vol.Required(category, default=category in selected): bool for category in supported}
            schema[vol.Required(CONF_PREFIX_EFFECT_NAMES, default=current.get(CONF_PREFIX_EFFECT_NAMES, False))] = bool
            schema[
                vol.Required(
                    CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS, default=current.get(CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS, False)
                )
            ] = bool
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))
