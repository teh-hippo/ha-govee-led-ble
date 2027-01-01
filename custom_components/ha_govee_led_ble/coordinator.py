"""A thin coordinator: entities subscribe to it; replies push changes and a routine poll sees outside changes."""

import asyncio
import logging
from collections.abc import Callable, Mapping
from contextlib import suppress
from datetime import timedelta

from bleak.exc import BleakError
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.hass_dict import HassKey

from .const import (
    CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
    CONF_PREFIX_EFFECT_NAMES,
    DOMAIN,
)
from .defaults import get_defaults
from .effect_names import Entry, categories_from_options, entries, native_categories, saved_effects
from .models.lamp_presets import PresetEdit
from .models.product import Part, Product, Resolved
from .models.registry import model_from_ble_name
from .models.status import Read
from .protocol.advertisement import ProtocolId
from .runtime.ble_connection import async_identify
from .runtime.commands import CompiledSubmission, DeviceCommandError, UnansweredError
from .runtime.device import Device
from .runtime.encryption import EncryptionLatch
from .runtime.identity import IdentityUnresolvedError
from .runtime.intents import Intent, RemotePairing
from .runtime.state import REMOTE_WAITING
from .studio import get_studio

_LOGGER = logging.getLogger(__name__)
_LONGEST_RETRY = timedelta(seconds=30)  # between checks of a lamp that will not connect
ENCRYPTION_LATCHES: HassKey[dict[str, EncryptionLatch]] = HassKey(f"{DOMAIN}_encryption")


class GoveeCoordinator(DataUpdateCoordinator[None]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, model: Product) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=model.sku,
            always_update=True,
            # A lamp reports few outside changes itself, so the poll is how HA sees them; it also keeps the link busy.
            update_interval=timedelta(seconds=model.pacing.poll),
        )
        self._poll = timedelta(seconds=model.pacing.poll)
        assert entry.unique_id is not None
        self.address = entry.unique_id
        self.model = model
        latch = hass.data.setdefault(ENCRYPTION_LATCHES, {}).setdefault(self.address, EncryptionLatch())
        self.chosen: dict[str, int] = {}  # action options, kept by their entities
        self.device = Device(hass, self.address, model, latch=latch)
        self.effect_confirmation: tuple[int, int] | None = None
        self.device.on_change = self._on_device_change
        self.device.on_lost = self._lost
        self.device.commands.saved = self._saved_default
        self._base: Resolved | None = None
        self._resolved: Resolved | None = None
        self._protocol_id: ProtocolId | None = None
        options = entry.options
        self._options = options
        self._prefix = options.get(CONF_PREFIX_EFFECT_NAMES) is True
        self._all_saved = options.get(CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS) is True
        self._saved: tuple[int, tuple[tuple[str, str, str], ...]] = (-1, ())  # library generation, listed items
        # Keyed by whether every identity's names are wanted, and the saved list.
        self._entries: dict[tuple[tuple[str, str, str], ...], tuple[Entry, ...]] = {}
        self._present = True
        entry.async_on_unload(
            bluetooth.async_register_callback(
                hass,
                self._seen,
                bluetooth.BluetoothCallbackMatcher(address=self.address, connectable=True),
                bluetooth.BluetoothScanningMode.ACTIVE,  # HA asks scanners for this lamp's scan response
            )
        )
        entry.async_on_unload(bluetooth.async_track_unavailable(hass, self._gone, self.address, connectable=True))

    def _update_failure(self, key: str, **details: str) -> UpdateFailed:
        return UpdateFailed(
            translation_domain=DOMAIN,
            translation_key=key,
            translation_placeholders={"model": self.model.sku, **details},
        )

    def _setup_failure(self, err: Exception) -> UpdateFailed:
        if isinstance(err, UpdateFailed):
            return err
        if isinstance(err, UnansweredError):
            if missing := self.device.identity.missing:
                return self._update_failure("missing_identity", missing=" and ".join(missing))
            return self._update_failure("update_unanswered")
        key = "update_timed_out" if isinstance(err, TimeoutError) else "update_communication_failed"
        return self._update_failure(key)

    async def _async_update_data(self) -> None:
        """Read the device: at setup, on each poll and on explicit refresh. Setup waits for the lamp's firmware and
        hardware, and its protocol ID where a rule names it, as the reference does; HA retries until they arrive."""
        seen = bluetooth.async_address_present(self.hass, self.address)
        if self._resolved is not None:
            self._set_present(seen)  # after setup, availability follows Bluetooth
        if not (seen or self.device.link.connected):
            if self._resolved is None:
                raise self._update_failure("not_seen")
            return
        if self._resolved is None and (info := await async_identify(self.hass, self.address, self.device.identity)):
            self.device.advertisement(info.manufacturer_data, info.name)
        try:
            await self.device.refresh()
            identity = self.device.identity
            if (reason := identity.unresolved()) is not None:
                raise IdentityUnresolvedError(reason)
            if missing := identity.missing:
                raise self._update_failure("missing_identity", missing=" and ".join(missing))
            self._adopt_identity(reload_changed=True)
        except IdentityUnresolvedError as err:
            reason = self.device.identity.unresolved() or str(err)
            self.async_update_listeners()  # entities follow `available`
            raise self._update_failure("unresolved_identity", reason=reason) from err
        except (BleakError, TimeoutError, UpdateFailed) as err:
            # A failed check after setup is skipped: a command shows its own error.
            if self._resolved is None:
                raise self._setup_failure(err) from err
            _LOGGER.debug("%s: check skipped: %s", self.address, type(err).__name__)
            if not self.device.link.connected:  # leave commands and other devices room to connect
                self.update_interval = min((self.update_interval or self._poll) * 2, _LONGEST_RETRY)
            return
        self.update_interval = self._poll

    def _adopt_identity(self, *, reload_changed: bool) -> None:
        identity = self.device.identity
        resolved, protocol_id = identity.current, identity.protocol_id
        base = identity.resolve(installed=False)
        if self._resolved is None:
            self._base, self._resolved, self._protocol_id = base, resolved, protocol_id
            return
        if (base, protocol_id) != (self._base, self._protocol_id):
            if not reload_changed or self.config_entry is None:
                return
            # A firmware update, or an optional Wi-Fi version arriving, changed what the lamp supports: set it
            # up again, as HA does for new capabilities, so everything built at setup (entities, repairs) follows.
            _LOGGER.info(
                "%s: identity changed to %s / %s, protocol ID %s; reloading",
                self.address,
                identity.firmware,
                identity.hardware,
                protocol_id,
            )
            self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
        elif resolved != self._resolved:
            self._resolved = resolved
            self._saved = (-1, ())
            self._entries.clear()

    def _sync_resolved(self, *, reload_changed: bool = False) -> None:
        """Update counts live, but wait for the whole identity exchange before scheduling a reload."""
        identity = self.device.identity
        if self._resolved is None or identity.missing:
            return
        try:
            self._adopt_identity(reload_changed=reload_changed)
        except IdentityUnresolvedError:
            return

    def _on_device_change(self) -> None:
        # A notification can arrive mid-write. Reloading here would close the active link.
        self._sync_resolved()
        self.async_update_listeners()

    def _saved_default(self, intent: Intent) -> Intent | None:
        if (defaults := get_defaults(self.hass)) is None or self.config_entry is None:
            return None
        return defaults.saved(self.config_entry.entry_id, self.device.identity.current, intent)

    @property
    def resolved(self) -> Resolved:
        """Changed features reload the entry; light count updates live."""
        if self._resolved is None:
            raise RuntimeError("identity is read before the entry is set up")
        return self._resolved

    @property
    def parts(self) -> list[Part]:
        """Every part some identity has, each as this lamp numbers it where it has it: each is an entity."""
        every = {part.key: part for variant in self.model.variants for part in variant.parts}
        return list((every | {part.key: part for part in self.resolved.parts}).values())

    @property
    def effect_categories(self) -> frozenset[str]:
        """The categories chosen in the options that this lamp's identity takes."""
        return categories_from_options(self.resolved, self._options)

    async def submit(
        self,
        intent: Intent,
        owner: object = None,
        *,
        when: Callable[[], bool] | None = None,
        still_current: Callable[[], bool] | None = None,
        selector_when: Callable[[], bool] | None = None,
        submission: CompiledSubmission | None = None,
        more: bool = False,
    ) -> bool:
        """Whether the lamp confirmed every value the request asked for. `more` holds a reload for the next command."""
        hold = False
        try:
            confirmed = await self.device.submit(
                intent,
                owner,
                when=when,
                still_current=still_current,
                selector_when=selector_when,
                submission=submission,
            )
            hold = more
            return confirmed
        except DeviceCommandError:
            raise
        except (BleakError, TimeoutError) as err:
            raise DeviceCommandError("Could not communicate with the light") from err
        except IdentityUnresolvedError as err:
            raise DeviceCommandError("The light advertises no supported protocol identity") from err
        finally:
            self._sync_resolved(reload_changed=not hold)
            if self.device.link.connected:
                self._resume_polling()
            self.async_update_listeners()

    async def change_remote(self, pair: bool) -> bool | None:
        """Whether the lamp reports that it paired a remote, or unpaired it; None while it is already waiting for one.
        Cancelled, it ends the lamp's wait, as a pairing left for the lamp's time limit does."""
        remote, state = self.resolved.remote, self.device.state
        assert remote is not None
        if pair and state.value(REMOTE_WAITING) is True:
            return None
        await self.submit(RemotePairing(pair))
        ended = asyncio.Event()

        @callback
        def check() -> None:
            if state.value(REMOTE_WAITING) is None:
                ended.set()

        stop = self.async_add_listener(check)
        try:
            check()
            with suppress(TimeoutError):
                async with asyncio.timeout(remote.wait if pair else None):
                    await ended.wait()
        finally:
            stop()
            if not ended.is_set():
                await self.device.commands.leave_remote_pairing()
        return state.value(Read.REMOTE_PAIRING) is pair

    async def read_remote(self) -> None:
        """Ask the lamp whether a remote is paired; what is already known stands where it cannot say."""
        with suppress(BleakError, TimeoutError, DeviceCommandError, IdentityUnresolvedError):
            await self.device.commands.read_remote()
        self.async_update_listeners()

    async def lamp_presets(self, edit: PresetEdit | None = None) -> list[Mapping[str, object]]:
        try:
            return await self.device.commands.lamp_presets(edit)
        except (BleakError, TimeoutError, IdentityUnresolvedError) as err:
            raise DeviceCommandError("Could not read lamp presets") from err
        finally:
            self._sync_resolved(reload_changed=True)
            if self.device.link.connected:
                self._resume_polling()
            self.async_update_listeners()

    async def async_shutdown(self) -> None:
        try:
            await self.device.shutdown()
        finally:
            await super().async_shutdown()

    @property
    def effect_context(self) -> tuple[int, int]:
        return self.device.link.generation, self.device.state.appearance_revision

    @property
    def available(self) -> bool:
        """A lamp whose advertisements select no rules is unavailable until a valid advertisement returns."""
        if self.device.identity.unresolved() is not None:
            return False
        return self.device.link.connected or self._present

    def effect_entries(self) -> tuple[Entry, ...]:
        """Effect names for this lamp's identity."""
        saved = self._saved_effects()
        if (cached := self._entries.get(saved)) is None:
            native = native_categories(self.resolved, self._options)
            cached = self._entries[saved] = entries(self.resolved, native, prefix=self._prefix, saved=saved)
        return cached

    def _saved_effects(self) -> tuple[tuple[str, str, str], ...]:
        """Saved effects this light runs, compiled once per library generation."""
        studio = get_studio(self.hass)
        if studio is None or self.config_entry is None:
            return ()
        if self._saved[0] != studio.library.generation:
            entry = self.config_entry
            items = studio.saved.compatible_items(entry)
            visible = None if self._all_saved else self.effect_categories
            self._saved = (studio.library.generation, saved_effects(items, visible))
            self._entries.clear()
        return self._saved[1]

    @callback
    def _lost(self) -> None:
        """Reconnect through the routine refresh, which also catches up on state; a lamp that keeps failing waits."""
        if self.update_interval == self._poll:
            self.hass.async_create_task(self.async_request_refresh(), "govee reconnect")

    @callback
    def _resume_polling(self) -> None:
        """Return to the lamp's own pace once it can be reached again."""
        if self.update_interval != self._poll:
            self.update_interval = self._poll
            self.hass.async_create_task(self.async_request_refresh(), "govee resume polling")

    @callback
    def _seen(self, info: bluetooth.BluetoothServiceInfoBleak, _change: bluetooth.BluetoothChange) -> None:
        if (sku := model_from_ble_name(info.name)) is not None and sku != self.model.sku:
            return
        before = self.device.identity.choice_generation
        self.device.advertisement(info.manufacturer_data, info.name)
        if self.device.identity.choice_generation != before:
            self._sync_resolved(reload_changed=True)
            self.async_update_listeners()
        self._set_present(True)

    @callback
    def _gone(self, _info: bluetooth.BluetoothServiceInfoBleak) -> None:
        self._set_present(False)

    @callback
    def _set_present(self, present: bool) -> None:
        if present == self._present:
            return
        self._present = present
        if present:
            self._resume_polling()
        _LOGGER.info("%s is %s", self.address, "seen again" if present else "not seen by any connectable scanner")
        self.async_update_listeners()
