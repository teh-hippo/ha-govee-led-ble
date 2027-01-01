"""Config flow: Bluetooth discovery, manual entry, reconfigure and options."""

import asyncio
import logging
import re
from typing import Any

import probatio as vol
from bleak.exc import BleakError
from bleak_retry_connector import BleakNotFoundError, BleakOutOfConnectionSlotsError
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback
from homeassistant.helpers.device_registry import format_mac
from homeassistant.util.hass_dict import HassKey

from .const import (
    CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
    CONF_EFFECT_CATEGORIES,
    CONF_MODEL,
    CONF_PREFIX_EFFECT_NAMES,
    CONF_REGISTER_EFFECT_STUDIO,
    CONFIG_ENTRY_VERSION,
    DOMAIN,
)
from .coordinator import GoveeCoordinator
from .effect_names import every_category
from .models.identity import AwaitAdvertisement, Rejected, RejectReason
from .models.registry import MODELS, discovery_model_from_ble_name, model_from_ble_name, resolve_model
from .models.status import Read
from .runtime.ble_connection import async_identify, async_validate_ble_connection
from .runtime.commands import DeviceCommandError, LampOffError, RejectedError
from .runtime.identity import Identity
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


def _identity_error(identity: Identity) -> str | None:
    """The abort or form error for advertisements that select no rules."""
    match identity.decision:
        case Rejected(reason=reason):
            return reason.value
        case AwaitAdvertisement():
            return RejectReason.MISSING_PROTOCOL_ID.value
    return None


def _remote_failure(err: DeviceCommandError) -> str:
    match err:
        case LampOffError():
            return "lamp_off"
        case RejectedError():
            return "refused"
    return "unreachable"


class GoveeConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = CONFIG_ENTRY_VERSION

    _model: str

    @staticmethod
    @callback
    def async_get_options_flow(_config_entry: ConfigEntry) -> GoveeOptionsFlow:
        return GoveeOptionsFlow()

    async def _advertisement_error(self, address: str, model: str) -> str | None:
        identity = Identity(MODELS[model])
        info = await async_identify(self.hass, address, identity)
        if info is None:
            return None
        if (advertised := model_from_ble_name(info.name)) is not None and advertised != model:
            return "model_mismatch"
        return _identity_error(identity)

    async def _claim(self, address: str) -> None:
        await self.async_set_unique_id(address.strip().upper())
        self._abort_if_unique_id_configured()

    async def async_step_bluetooth(self, discovery_info: BluetoothServiceInfo) -> ConfigFlowResult:
        model = discovery_model_from_ble_name(discovery_info.name)
        if model is None:
            return self.async_abort(reason="not_supported")
        identity = Identity(MODELS[model])
        identity.advertisement(discovery_info.manufacturer_data, discovery_info.name)
        scanned = self.hass.data.setdefault(_DISCOVERY_SCANS, set())
        if isinstance(identity.decision, AwaitAdvertisement) and (address := discovery_info.address) not in scanned:
            await self._claim(address)  # a configured lamp needs no scan
            scanned.add(address)
            await async_identify(self.hass, address, identity)
        if error := _identity_error(identity):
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
    """The lamp's options, and pairing its own remote where it has one. Only the options change the entry."""

    _change: asyncio.Task[bool | None] | None = None
    _pair = True  # what the window was asked to do: pair a remote, or unpair one
    _failure = ""  # why the last pairing did not happen

    def _coordinator(self) -> GoveeCoordinator | None:
        entry = self.config_entry
        return entry.runtime_data if entry.state is ConfigEntryState.LOADED else None

    def _remote_paired(self) -> bool | None:
        """Whether a remote is paired; None where the lamp has no remote or has not said."""
        if (coordinator := self._coordinator()) is None or coordinator.resolved.remote is None:
            return None
        paired = coordinator.device.state.value(Read.REMOTE_PAIRING)
        return None if paired is None else bool(paired)

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        coordinator = self._coordinator()
        if user_input is None and coordinator and coordinator.resolved.remote:
            return await self.async_step_read_remote()
        return await self.async_step_device_options(user_input)

    async def async_step_read_remote(self, _user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if coordinator := self._coordinator():
            await coordinator.read_remote()
        return await self.async_step_menu()

    async def async_step_menu(self, _user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        action = {True: "unpair_remote", False: "pair_remote", None: "read_remote"}[self._remote_paired()]
        return self.async_show_menu(step_id="menu", menu_options=["device_options", action])

    async def async_step_pair_remote(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="pair_remote")
        if self._coordinator() and self._remote_paired() is not False:  # it changed while the form was open
            return await self.async_step_menu()
        self._pair = True
        return await self.async_step_pairing()

    async def async_step_unpair_remote(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="unpair_remote")
        self._pair = False
        return await self.async_step_pairing()

    async def async_step_try_again(self, _user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._change = None
        return await self.async_step_pair_remote({})

    async def async_step_pairing(self, _user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._change is None:
            if (coordinator := self._coordinator()) is None:
                return self._failed("unreachable")
            # Closing the window cancels this task, which ends the lamp's wait.
            self._change = self.config_entry.async_create_background_task(
                self.hass, coordinator.change_remote(self._pair), "govee remote pairing"
            )
        if not self._change.done():
            step = "pairing" if self._pair else "unpairing"
            return self.async_show_progress(step_id=step, progress_action=step, progress_task=self._change)
        return self.async_show_progress_done(next_step_id="pairing_ended")

    async_step_unpairing = async_step_pairing

    async def async_step_pairing_ended(self, _user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        task = self._change
        assert task is not None
        if task.cancelled():
            return self._failed("unreachable")
        try:
            done = task.result()
        except DeviceCommandError as err:
            return self._failed(_remote_failure(err))
        match done:
            case None:
                return self._failed("busy")
            case False:
                return self._failed("not_found" if self._pair else "still_paired")
        return self.async_abort(reason="remote_paired" if self._pair else "remote_unpaired")

    async def async_step_pair_failed(self, _user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self._failed(self._failure)

    # Home Assistant wants a step for every menu it shows.
    async_step_pair_not_found = async_step_pair_lamp_off = async_step_pair_unreachable = async_step_pair_failed
    async_step_pair_busy = async_step_pair_refused = async_step_pair_failed

    def _failed(self, why: str) -> ConfigFlowResult:
        """A failed pairing offers another try; a failed unpair says why and closes."""
        if not self._pair:
            return self.async_abort(reason=f"remote_{why}")
        self._failure = why
        return self.async_show_menu(step_id=f"pair_{why}", menu_options=["try_again"])

    async def async_step_device_options(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        sku = resolve_model(self.config_entry.data.get(CONF_MODEL))
        if sku is None:
            return self.async_abort(reason="not_supported")
        model = MODELS[sku]
        supported = every_category(model)
        current = self.config_entry.options
        if user_input is not None:
            options = {
                **current,
                CONF_REGISTER_EFFECT_STUDIO: user_input[CONF_REGISTER_EFFECT_STUDIO],
                CONF_EFFECT_CATEGORIES: [category for category in supported if user_input[category]],
                CONF_PREFIX_EFFECT_NAMES: user_input[CONF_PREFIX_EFFECT_NAMES],
                CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: user_input[CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS],
            }
            return self.async_create_entry(data=options)
        selected = current.get(CONF_EFFECT_CATEGORIES, list(supported))

        def switch(name: str, default: bool) -> dict[Any, Any]:
            return {vol.Required(name, default=default): bool}

        schema = switch(CONF_REGISTER_EFFECT_STUDIO, current.get(CONF_REGISTER_EFFECT_STUDIO, True))
        for category in supported:
            schema |= switch(category, category in selected)
        schema |= switch(CONF_PREFIX_EFFECT_NAMES, current.get(CONF_PREFIX_EFFECT_NAMES, False))
        schema |= switch(CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS, current.get(CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS, False))
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))
