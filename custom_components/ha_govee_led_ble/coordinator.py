"""A thin coordinator: entities subscribe to it; replies push changes and a routine poll sees outside changes."""

import logging
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from bleak.exc import BleakError
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
    CONF_CONNECTION_MODE,
    CONF_PREFIX_EFFECT_NAMES,
    CONNECTION_MODE_HOLD,
)
from .effect_names import Entry, categories_from_options, entries, native_categories, saved_effects
from .models.vocab import Model, outcomes
from .runtime.device import Device
from .runtime.intents import Intent
from .studio import get_studio

_LOGGER = logging.getLogger(__name__)


class GoveeCoordinator(DataUpdateCoordinator[None]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, model: Model) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=model.sku,
            always_update=True,
            update_interval=timedelta(seconds=30) if model.status.reads else None,  # nothing readable: no poll
        )
        assert entry.unique_id is not None
        self.address = entry.unique_id
        self.model = model
        self.device = Device(hass, self.address, model)
        self.device.on_change = self.async_update_listeners
        self.device.link.hold = entry.options.get(CONF_CONNECTION_MODE) == CONNECTION_MODE_HOLD
        options: Mapping[str, Any] = entry.options
        self.effect_categories = categories_from_options(model, options)
        self._native = native_categories(model, options)
        self._prefix = options.get(CONF_PREFIX_EFFECT_NAMES) is True
        self._all_saved = options.get(CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS) is True
        self._saved: tuple[int, tuple[tuple[str, str, str], ...]] = (-1, ())  # library generation, listed items
        # Keyed by (firmware, hardware), or None for every identity, and the saved list.
        self._entries: dict[tuple[object, tuple[tuple[str, str, str], ...]], tuple[Entry, ...]] = {}
        self._present = True
        entry.async_on_unload(
            bluetooth.async_register_callback(
                hass,
                self._seen,
                bluetooth.BluetoothCallbackMatcher(address=self.address, connectable=True),
                bluetooth.BluetoothScanningMode.PASSIVE,
            )
        )
        entry.async_on_unload(bluetooth.async_track_unavailable(hass, self._gone, self.address, connectable=True))

    async def _async_update_data(self) -> None:
        """Read the device: at setup, on each poll and on explicit refresh."""
        try:
            await self.device.refresh()
        except (BleakError, TimeoutError) as err:
            raise UpdateFailed(f"{self.model.sku} did not answer: {type(err).__name__}") from err

    async def submit(self, intent: Intent) -> int:
        try:
            return await self.device.submit(intent)
        finally:
            self.async_update_listeners()

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        await self.device.release()

    @property
    def available(self) -> bool:
        return self.device.link.connected or self._present

    def effect_entries(self, *, ceiling: bool = False) -> tuple[Entry, ...]:
        """Effect names for this lamp's identity, or every name some identity of the model allows."""
        identity = self.device.identity
        saved = self._saved_effects()
        key = (None if ceiling else (identity.fw, identity.hw), saved)
        if (cached := self._entries.get(key)) is None:
            # Built once per identity and saved list: every state write reads this list.
            models = outcomes(self.model) if ceiling else [identity.current]
            found = (entries(model, self._native, prefix=self._prefix, saved=saved) for model in models)
            cached = self._entries[key] = tuple(dict.fromkeys(entry for listed in found for entry in listed))
        return cached

    def _saved_effects(self) -> tuple[tuple[str, str, str], ...]:
        """Saved effects this light runs, compiled once per library generation."""
        studio = get_studio(self.hass)
        if studio is None or self.config_entry is None:
            return ()
        if self._saved[0] != studio.library.generation:
            entry = self.config_entry
            compatible = studio.compatibilities(entry)
            items = [i for i in studio.library.items() if compatible[i.id]["state"] == "compatible"]
            visible = None if self._all_saved else self.effect_categories
            self._saved = (studio.library.generation, saved_effects(items, visible))
            self._entries.clear()
        return self._saved[1]

    @callback
    def _seen(self, info: bluetooth.BluetoothServiceInfoBleak, _change: bluetooth.BluetoothChange) -> None:
        self.device.identity.advertisement(info.manufacturer_data)
        if not self._present:
            self._present = True
            self.async_update_listeners()

    @callback
    def _gone(self, _info: bluetooth.BluetoothServiceInfoBleak) -> None:
        self._present = False
        self.async_update_listeners()
