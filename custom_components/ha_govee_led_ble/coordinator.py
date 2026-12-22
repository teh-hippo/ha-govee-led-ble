"""A thin coordinator: entities subscribe to it; replies push changes and a routine poll sees outside changes."""

import logging
from collections.abc import Callable
from datetime import timedelta

from bleak.exc import BleakError
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.hass_dict import HassKey

from .const import (
    CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
    CONF_CONNECTION_MODE,
    CONF_PREFIX_EFFECT_NAMES,
    CONNECTION_MODE_HOLD,
    DOMAIN,
)
from .defaults import get_defaults
from .effect_names import Entry, categories_from_options, entries, native_categories, saved_effects
from .models.vocab import Model, Part, ProtocolId, any_identity, outcomes, resolve
from .runtime.commands import CompiledSubmission, DeviceCommandError, UnansweredError
from .runtime.device import Device
from .runtime.encryption import EncryptionLatch
from .runtime.identity import ProtocolConflictError
from .runtime.intents import Intent, Snapshot
from .studio import get_studio

_LOGGER = logging.getLogger(__name__)
_RELEASE_POLL = timedelta(seconds=30)  # release mode connects for each poll, so polls are sparse
ENCRYPTION_LATCHES: HassKey[dict[str, EncryptionLatch]] = HassKey(f"{DOMAIN}_encryption")


def _poll(model: Model, hold: bool) -> timedelta | None:
    """A lamp reports few outside changes itself, so the poll is how HA sees them; a held poll keeps the link busy."""
    if not any(outcome.status.reads for outcome in outcomes(model)):
        return None
    return timedelta(seconds=model.pacing.hold_poll) if hold else _RELEASE_POLL


class GoveeCoordinator(DataUpdateCoordinator[None]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, model: Model) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=model.sku,
            always_update=True,
            update_interval=_poll(model, entry.options.get(CONF_CONNECTION_MODE) == CONNECTION_MODE_HOLD),
        )
        assert entry.unique_id is not None
        self.address = entry.unique_id
        self.model = model
        latch = hass.data.setdefault(ENCRYPTION_LATCHES, {}).setdefault(self.address, EncryptionLatch())
        self.device = Device(hass, self.address, model, latch=latch)
        self.effect_confirmation: tuple[int, int] | None = None
        self.device.identity.configure(entry.data)
        self.device.on_change = self._on_device_change
        self.device.on_lost = self._lost
        self.device.commands.saved = self._saved_default
        self._base: Model | None = None  # rules' outcome without installed light count; a change reloads the entry
        self._resolved: Model | None = None
        self._protocol_id: ProtocolId | None = None
        self.device.link.hold = entry.options.get(CONF_CONNECTION_MODE) == CONNECTION_MODE_HOLD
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
        try:
            await self.device.refresh()
            identity = self.device.identity
            if missing := identity.missing:
                raise self._update_failure("missing_identity", missing=" and ".join(missing))
            resolved, protocol_id = identity.current, identity.protocol_id
            base = self._rule_outcome(protocol_id)
        except ProtocolConflictError as err:
            raise self._update_failure("protocol_conflict", reason=str(err)) from err
        except (BleakError, TimeoutError, UpdateFailed) as err:
            # A failed check after setup is skipped: a command shows its own error.
            if self._resolved is None:
                raise self._setup_failure(err) from err
            _LOGGER.debug("%s: check skipped: %s", self.address, type(err).__name__)
            return
        if self._protocol_id is None:
            self._protocol_id = protocol_id  # a first advertisement after setup is not a change
        if self._resolved is None:
            self._base, self._resolved = base, resolved
        elif (base, protocol_id) != (self._base, self._protocol_id) and self.config_entry is not None:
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

    def _rule_outcome(self, protocol_id: ProtocolId | None) -> Model:
        identity = self.device.identity
        return resolve(
            self.model,
            identity.firmware,
            identity.hardware,
            protocol_id,
            advertised=identity.advertised or protocol_id is not None,
            wifi_firmware=identity.wifi_firmware,
            wifi_hardware=identity.wifi_hardware,
        )

    def _sync_resolved(self) -> None:
        """Keep `_resolved` current when only the installed light count changed, without dropping a held link."""
        identity = self.device.identity
        if self._resolved is None or identity.missing:
            return
        try:
            protocol_id = identity.protocol_id
            outcome = self._rule_outcome(protocol_id)
            if self._protocol_id is None and protocol_id in self.model.protocol_ids and outcome == self._base:
                self._protocol_id = protocol_id
            if (outcome, protocol_id) != (self._base, self._protocol_id):
                return
            resolved = identity.current
        except ProtocolConflictError:
            return
        if resolved != self._resolved:
            self._resolved = resolved
            self._saved = (-1, ())
            self._entries.clear()

    def _on_device_change(self) -> None:
        self._sync_resolved()
        self.async_update_listeners()

    def _saved_default(self, intent: Intent) -> Intent | None:
        if (defaults := get_defaults(self.hass)) is None or self.config_entry is None:
            return None
        return defaults.saved(self.config_entry.entry_id, self.device.identity.current, intent)

    @property
    def resolved(self) -> Model:
        """The model for this lamp's identity: rule changes reload the entry; light count updates live."""
        if self._resolved is None:
            raise RuntimeError("identity is read before the entry is set up")
        return self._resolved

    @property
    def parts(self) -> list[Part]:
        """Every part some identity has, each as this lamp numbers it where it has it: each is an entity."""
        every = {part.key: part for part in any_identity(self.model).parts}
        return list((every | {part.key: part for part in self.resolved.parts}).values())

    @property
    def effect_categories(self) -> frozenset[str]:
        """The categories chosen in the options that this lamp's identity takes."""
        return categories_from_options(self.resolved, self._options)

    @property
    def unlisted_protocol_id(self) -> bool:
        """A protocol ID the model does not list, run on the newest listed rules: our miss, so it is reported."""
        try:
            protocol_id = self.device.identity.protocol_id
        except ProtocolConflictError:
            return False
        return (
            protocol_id is not None
            and protocol_id not in self.model.protocol_ids
            and not self.model.runs_original_controller(protocol_id)
        )

    async def recovery_snapshot(self, *, verified_custom: Intent | None = None) -> Snapshot | None:
        """Capture replayable state; Studio supplies compiled content only after verifying its deployment."""
        try:
            snapshot = self.device.snapshot(verified_custom=verified_custom)
            if snapshot is None and verified_custom is None and self.resolved.restorable:
                await self.device.refresh(give_way=False)  # a snapshot needs every read
                snapshot = self.device.snapshot(verified_custom=verified_custom)
        except DeviceCommandError:
            raise
        except (BleakError, TimeoutError) as err:
            raise DeviceCommandError("Could not read the light's appearance") from err
        except ProtocolConflictError as err:
            raise DeviceCommandError("The light reported an incompatible or conflicting protocol identity") from err
        return snapshot

    async def submit(
        self,
        intent: Intent,
        owner: object = None,
        *,
        when: Callable[[], bool] | None = None,
        still_current: Callable[[], bool] | None = None,
        selector_when: Callable[[], bool] | None = None,
        submission: CompiledSubmission | None = None,
    ) -> bool:
        """Whether the lamp confirmed every value the request asked for."""
        try:
            return await self.device.submit(
                intent,
                owner,
                when=when,
                still_current=still_current,
                selector_when=selector_when,
                submission=submission,
            )
        except DeviceCommandError:
            raise
        except (BleakError, TimeoutError) as err:
            raise DeviceCommandError("Could not communicate with the light") from err
        except ProtocolConflictError as err:
            raise DeviceCommandError("The light reported an incompatible or conflicting protocol identity") from err
        finally:
            self._sync_resolved()
            self.async_update_listeners()

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        await self.device.release()

    @property
    def effect_context(self) -> tuple[int, int]:
        return self.device.link.generation, self.device.state.appearance_revision

    @property
    def available(self) -> bool:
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
        """A held link stays held: reconnect through the routine refresh, which also catches up on state."""
        if self.device.link.hold:
            self.hass.async_create_task(self.async_request_refresh(), "govee reconnect")

    @callback
    def _seen(self, info: bluetooth.BluetoothServiceInfoBleak, _change: bluetooth.BluetoothChange) -> None:
        self.device.advertisement(info.manufacturer_data, info.name)
        self._set_present(True)

    @callback
    def _gone(self, _info: bluetooth.BluetoothServiceInfoBleak) -> None:
        self._set_present(False)

    @callback
    def _set_present(self, present: bool) -> None:
        if present == self._present:
            return
        self._present = present
        _LOGGER.info("%s is %s", self.address, "seen again" if present else "not seen by any connectable scanner")
        self.async_update_listeners()
