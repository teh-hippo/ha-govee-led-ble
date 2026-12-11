"""Effect Studio backend: saved effects, device payloads, Apply and Live over the runtime.

Apply and Live submit runtime intents through the coordinator. A Live write owns the light's appearance until
anything else changes it, which is when Live is over.
"""

import asyncio
import copy
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any
from uuid import uuid4

from bleak.exc import BleakError
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import UnsupportedStorageVersionError
from homeassistant.helpers.event import async_call_later
from homeassistant.util.hass_dict import HassKey

from ..const import CONF_SHOW_EXPERIMENTAL_FEEDBACK, DOMAIN, EFFECT_CATEGORIES, EFFECT_OFF
from ..defaults import Defaults, catalogue_template, get_defaults
from ..effect_names import entries, normalise, reserved_template_names
from ..effects.compiler import Compiled, compile_content, content_route, reported_signatures
from ..effects.content import STATIC_RGB_KIND, EffectError, Item, canonical_hash, check_document
from ..models.vocab import Model
from ..runtime import intents
from ..runtime.commands import RejectedError
from ..storage import Document, StorageError
from . import projection as model_studio
from .store import DEVICE_CACHE, LIBRARY, STORES, USER_STATE, Library

_LOGGER = logging.getLogger(__name__)
DATA_KEY: HassKey[Studio] = HassKey(f"{DOMAIN}_studio")
EDITOR_EXTENSION_KEY = f"{DOMAIN}.editor"
DEVICE_FAILURES = (BleakError, TimeoutError, RejectedError)
UNCONFIRMED = "device_state_unconfirmed"  # the lamp did not confirm what was written
_MODE_FIELDS = 2
_RGB_CHANNELS = 3


def now() -> str:
    return datetime.now(UTC).isoformat()


def get_studio(hass: HomeAssistant) -> Studio | None:
    return hass.data.get(DATA_KEY)


def loaded_entry(hass: HomeAssistant, entry_id: str) -> ConfigEntry | None:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        return None
    return entry


@dataclass
class Session:
    """A Live preview owned by one WebSocket connection."""

    id: str
    owner: object
    entry_id: str | None = None
    snapshot: intents.Snapshot | None = None  # what Cancel puts back, taken before the first Live write
    written: bool = False  # a Live write was made, sent or refused
    sequence: int = 0
    revision: int = 0
    status: dict[str, Any] | None = None
    default_action: str | None = None  # the latest Live write also saves ("set") or forgets ("reset") a default
    scene_id: int | None = None
    effect_id: int | None = None
    closed: bool = False  # cancelled or superseded: queued work that has not started never runs
    task: asyncio.Task[None] | None = None
    listeners: set[Callable[[dict[str, Any]], None]] = field(default_factory=set)
    expiry: CALLBACK_TYPE | None = None  # pending end of an unwatched session
    prior_retained_music: dict[tuple[str, str], dict[str, Any] | None] = field(default_factory=dict)


# A Live session nobody watches for this long (a closed tab) ends and restores the light.
LIVE_IDLE_SECONDS = 300.0
_NAVIGATION_MAX_BYTES = 16_384
_USER_STATE_SAVE_DELAY = 5  # seconds; navigation changes with every click


class Studio:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.docs = {key: Document(hass, key, spec) for key, spec in STORES.items()}
        self.library = Library(self.docs[LIBRARY])
        self.sessions: dict[str, Session] = {}
        self.device_listeners: set[Callable[[str], None]] = set()
        self.retained_music: dict[tuple[str, str], dict[str, Any]] = {}
        self.retained_music_locks: dict[tuple[str, str], asyncio.Lock] = {}
        # Per entry: the library generation, the identity's model and each saved item's compatibility.
        self._compatible: dict[str, tuple[int, Model, dict[str, dict[str, Any]]]] = {}

    async def load(self) -> None:
        for document in self.docs.values():
            await document.load()
        self.library.validate()

    def summary(self, item: Item) -> dict[str, Any]:
        summary: dict[str, Any] = {
            "id": item.id,
            "version": item.version,
            "updated_at": item.updated_at,
            "name": item.name,
            "kind": item.kind,
            "content_hash": item.content_hash,
            "origin": item.origin,
        }
        template = item.content.get("template")
        if isinstance(template, dict):
            summary["template"] = template
        return summary

    def library_payload(self) -> dict[str, Any]:
        return {"generation": self.library.generation, "items": [self.summary(i) for i in self.library.items()]}

    def name_status(self, name: str, excluding: str | None = None) -> tuple[str, Item | None]:
        key = normalise(name)
        if key in _reserved_names(self.hass):
            return "reserved", None
        matches = [item for item in self.library.items() if normalise(item.name) == key]
        conflict = next((item for item in matches if item.id != excluding), None)
        if conflict is not None:
            return "saved", conflict
        return ("same_item" if matches else "available"), None

    def _check_name(self, name: str, excluding: str | None = None, previous: str | None = None) -> None:
        kind, _item = self.name_status(name, excluding)
        if kind == "reserved" and (previous is None or normalise(previous) != normalise(name)):
            raise SavedNameError("reserved_name", f"{name!r} is reserved for a built-in effect")
        if kind == "saved":
            raise SavedNameError("name_conflict", f"another saved effect is named {name!r}")

    async def create(self, name: str, content: dict[str, Any], labels: list[int] | None) -> Item:
        self._check_name(name)
        item = Item.new(name, content)
        item = Item(**{**item.__dict__, "extensions": _labels(item, {}, labels)})
        await self.library.put(item, new=True)
        return item

    async def update(
        self, item_id: str, name: str, content: dict[str, Any], version: int, updated_at: str, labels: list[int] | None
    ) -> Item:
        current = self.library.expect(item_id, version, updated_at)
        self._check_name(name, item_id, current.name)
        draft = Item.new(name, content)
        item = Item(
            id=current.id,
            version=current.version + 1,
            updated_at=_after(current.updated_at),
            name=name,
            content=draft.content,
            origin=current.origin,
            target_hint=current.target_hint,
            extensions=_labels(draft, current.extensions, labels),
        )
        await self.library.put(item, new=False)
        return item

    async def delete(self, item_id: str, version: int, updated_at: str) -> None:
        self.library.expect(item_id, version, updated_at)
        await self.library.delete(item_id)

    def compatibility(self, entry: ConfigEntry, item: Item) -> dict[str, Any]:
        """Whether this lamp's identity runs the item: it compiles, and the lamp's rules build every frame."""
        coordinator = entry.runtime_data
        try:
            route = content_route(coordinator.resolved, item.content)
            diy_code = route.destination_range[0] if route is not None and route.destination_range is not None else None
            coordinator.device.check(compile_content(coordinator.resolved, item.content, diy_code).intent)
        except (EffectError, KeyError, TypeError, ValueError) as err:
            return {"state": "incompatible", "reasons": [str(err)], "version": item.version}
        return {"state": "compatible", "reasons": [], "version": item.version}

    def compatibilities(self, entry: ConfigEntry) -> dict[str, dict[str, Any]]:
        """Every saved item's compatibility with this lamp, compiled once per library generation and identity."""
        model, generation = entry.runtime_data.resolved, self.library.generation
        cached = self._compatible.get(entry.entry_id)
        if cached is None or cached[0] != generation or cached[1] is not model:
            items = {item.id: self.compatibility(entry, item) for item in self.library.items()}
            cached = self._compatible[entry.entry_id] = (generation, model, items)
        return cached[2]

    def compatible_items(self, entry: ConfigEntry) -> list[Item]:
        """Saved items this entry's model can run."""
        compatible = self.compatibilities(entry)
        return [item for item in self.library.items() if compatible[item.id]["state"] == "compatible"]

    def selectable_items(self, entry: ConfigEntry) -> list[Item]:
        return [
            item
            for item in self.compatible_items(entry)
            if (route := content_route(entry.runtime_data.resolved, item.content)) is None
            or route.destination_range is None
        ]

    def device_state_payload(self, entry: ConfigEntry, can_control: bool) -> dict[str, Any]:
        model = entry.runtime_data.resolved
        retained_music_edit = None
        mode = entry.runtime_data.device.state.value("mode")
        if isinstance(mode, tuple) and len(mode) == _MODE_FIELDS and mode[0] == "music" and model.music is not None:
            music = next((item for item in model.music.modes if item.code == mode[1]), None)
            if music is not None and (retained := self.retained_music.get((entry.entry_id, music.slug))) is not None:
                retained_music_edit = self._retained_music_edit(music.slug, retained)
        return {
            "config_entry_id": entry.entry_id,
            "can_control": can_control,
            "segment_count": model.commands.segments,
            "light_count": model.lights,
            "active_state": _public_active_state(self.docs[DEVICE_CACHE].data["devices"].get(entry.entry_id)),
            "effect_compatibilities": self.compatibilities(entry),
            "retained_music_edit": retained_music_edit,
        }

    def device_payload(self, entry: ConfigEntry, light: str | None, can_control: bool) -> dict[str, Any]:
        coordinator = entry.runtime_data
        model = coordinator.resolved
        catalogue = model_studio.catalogue(model)
        identity = coordinator.device.identity
        return {
            "config_entry_id": entry.entry_id,
            "display_name": entry.title,
            "model": model.sku,
            "segment_count": model.commands.segments,
            "light_entity_id": light,
            "confirmation_issue": model.confirmation_issue,
            "support_quality": "experimental" if coordinator.experimental else "supported",
            "effect_categories": [c for c in EFFECT_CATEGORIES if c in coordinator.effect_categories],
            "show_experimental_feedback": entry.options.get(CONF_SHOW_EXPERIMENTAL_FEEDBACK, True),
            "hw_version": identity.hardware,
            "fw_version": identity.firmware,
            "wifi_fw_version": identity.wifi_firmware,
            "wifi_hw_version": identity.wifi_hardware,
            "can_control": can_control,
            "live_restore": coordinator.resolved.restorable,
            "catalogue": catalogue,
            **self.device_state_payload(entry, can_control),
        }

    def applied(self, entry: ConfigEntry, mode: tuple[str, int | None]) -> str | None:
        """The saved item last applied to the light, while the lamp reports what it left running and it is unedited."""
        device = self.docs[DEVICE_CACHE].data["devices"].get(entry.entry_id) or {}
        active = device.get("active_effect") or {}
        if active.get("confidence") != "activation_match":
            return None
        if active.get("source_kind") != "saved_effect":
            return None
        if mode[0] != "static" and "static_rgb" in active:
            return None
        if active.get("observable_signature") not in reported_signatures(entry.runtime_data.resolved, mode):
            return None
        expected = active.get("static_rgb")
        if isinstance(expected, list):
            state = entry.runtime_data.device.state
            fields = [state.fields.get(("colour", n)) for n in range(1, len(expected) + 1)]
            observed = [item.observed if item is not None else None for item in fields]
            if all(isinstance(colour, tuple) and len(colour) == _RGB_CHANNELS for colour in observed) and any(
                colour is not None and tuple(colour) != observed[index] for index, colour in enumerate(expected)
            ):
                return None
        stored = self.library.document.data["items"].get(active.get("item_id")) or {}  # no parsing on state writes
        applied = active.get("content_hash")
        return active.get("item_id") if applied is not None and stored.get("content_hash") == applied else None

    def saved_item(self, entry: ConfigEntry, name: str | None, item_id: str | None) -> Item | None:
        """A saved item by its id, or by its name among those this light runs."""
        if name is not None:
            named = [i for i in self.compatible_items(entry) if normalise(i.name) == normalise(name)]
            return named[0] if len(named) == 1 else None
        return next((i for i in self.library.items() if i.id == str(item_id).lower()), None)

    async def forget_applied(self, entry_id: str) -> None:
        """The light chose another effect: the item Studio applied no longer names what runs, even by the same code."""
        cache = self.docs[DEVICE_CACHE]
        if not (cache.data["devices"].get(entry_id) or {}).get("active_effect"):
            return
        await cache.update(
            lambda d: {**d, "devices": {**d["devices"], entry_id: {**d["devices"][entry_id], "active_effect": None}}}
        )
        self._changed(entry_id)

    def _changed(self, entry_id: str) -> None:
        for listener in tuple(self.device_listeners):
            listener(entry_id)

    async def apply(
        self,
        entry: ConfigEntry,
        content: dict[str, Any],
        source: dict[str, Any],
        *,
        diy_code: int | None = None,
        operation_id: str | None = None,
    ) -> dict[str, Any]:
        """Compile, take ownership from any Live session, deliver, then read back activation."""
        coordinator = entry.runtime_data
        compiled = compile_content(coordinator.resolved, content, diy_code)
        await self.supersede(entry.entry_id, "committed_apply")
        confirmed = await coordinator.submit(compiled.intent)
        record = {
            "operation_id": operation_id or str(uuid4()),
            "config_entry_id": entry.entry_id,
            "diy_code": compiled.diy_code,
            "content_kind": compiled.kind,
            "phase": "confirmed" if confirmed else "uncertain",
            "updated_at": now(),
            "target_mode": "custom" if compiled.diy_code is not None else compiled.mode[0],
            "target_effect": None,
            "evidence_codes": [],
            **source,
            "error_code": None if confirmed else UNCONFIRMED,
            "progress_current": 1,
            "progress_total": 1,
            "verification_confidence": "activation_match" if confirmed else "unknown",
            "observable_signature": compiled.signature,
        }
        if confirmed:
            completed = intents.complete(
                compiled.intent, coordinator.device.state.reported, coordinator.device.commands.saved
            )
            self._retain_music(entry, completed)
        await self._observe(entry, compiled, record, confirmed)
        return record

    async def _observe(self, entry: ConfigEntry, compiled: Compiled, record: dict[str, Any], confirmed: bool) -> None:
        confidence = "activation_match" if confirmed else "unknown"
        active_effect: dict[str, Any] = {
            "source_kind": record["source_kind"],
            "content_hash": record["source_content_hash"],
            "observable_signature": compiled.signature,
            "confidence": confidence,
            "item_id": record["item_id"],
            "item_version": record["item_version"],
        }
        if compiled.kind == STATIC_RGB_KIND and isinstance(compiled.intent, intents.SegmentColour):
            expected: list[list[int] | None] = [None] * entry.runtime_data.resolved.commands.segments
            for segments, colour in compiled.intent.groups:
                for segment in segments:
                    expected[segment - 1] = list(colour)
            active_effect["static_rgb"] = expected
        observed = {
            "mode": record["target_mode"],
            "diy_code": record["diy_code"],
            "active_effect": active_effect,
        }
        await self.docs[DEVICE_CACHE].update(lambda d: {**d, "devices": {**d["devices"], entry.entry_id: observed}})
        self._changed(entry.entry_id)

    def session(self, session_id: str, owner: object) -> Session:
        if (session := self.sessions.get(session_id)) is None:
            session = self.sessions[session_id] = Session(session_id, owner)
            self._expire_when_idle(session)
        if session.owner is not owner:
            raise SessionError("preview_session_unauthorized", "the Live session belongs to another connection")
        return session

    def listen(self, session: Session, listener: Callable[[dict[str, Any]], None]) -> Callable[[], None]:
        """Follow a session's status; when the last listener leaves, the idle countdown starts."""
        session.listeners.add(listener)
        if session.expiry is not None:
            session.expiry()
            session.expiry = None

        def stop() -> None:
            session.listeners.discard(listener)
            if not session.listeners and not session.closed:
                self._expire_when_idle(session)

        return stop

    def _expire_when_idle(self, session: Session) -> None:
        @callback
        def expire(_now: object) -> None:
            session.expiry = None
            if not session.listeners and self.sessions.get(session.id) is session:
                self.hass.async_create_task(self.cancel(session), f"{DOMAIN} end idle Live session")

        if session.expiry is not None:
            session.expiry()
        session.expiry = async_call_later(self.hass, LIVE_IDLE_SECONDS, expire)

    async def preview(
        self,
        session: Session,
        entry: ConfigEntry,
        sequence: int,
        content: dict[str, Any],
        default: tuple[Defaults, str, str] | None = None,
        scene: tuple[int, int] | None = None,
        saving: Callable[[], Awaitable[bool | None]] | None = None,
        diy_code: int | None = None,
    ) -> None:
        """Queue a Live write; a newer sequence replaces one that has not started. `default`: the defaults, template
        and time to save the content as the lamp's own version of that template once the lamp took it."""
        if session.entry_id not in (None, entry.entry_id):
            raise SessionError("preview_target_unavailable", "a Live session drives one light")
        if sequence <= session.sequence:
            raise SessionError("invalid_format", "Live sequence must increase")
        model = entry.runtime_data.resolved
        compiled = compile_content(model, content, diy_code)
        has_scene = scene is not None
        scene_identity: tuple[int | None, int | None] = (None, None) if scene is None else scene
        default_action = None
        if default is not None:
            defaults, template_id, updated_at = default
            same = canonical_hash(content) == canonical_hash(catalogue_template(model, template_id))
            default_action = "reset" if same else "set"
            saving = partial(defaults.set_template, entry.entry_id, model, template_id, content, updated_at)
        if saving is not None and has_scene:
            default_action = "set"
        session.entry_id, session.sequence = entry.entry_id, sequence
        session.scene_id, session.effect_id = scene_identity
        session.default_action = default_action
        previous, session.task = session.task, None
        self._status(
            session,
            "queued",
            compiled.kind,
            sequence=sequence,
            scene=scene_identity,
            default_action=default_action,
        )
        session.task = self.hass.async_create_background_task(
            self._preview(session, entry, sequence, scene_identity, default_action, compiled, previous, saving),
            f"{DOMAIN} live preview",
        )

    async def _preview(
        self,
        session: Session,
        entry: ConfigEntry,
        sequence: int,
        scene: tuple[int | None, int | None],
        default_action: str | None,
        compiled: Compiled,
        previous: asyncio.Task[None] | None,
        saving: Callable[[], Awaitable[bool | None]] | None = None,
    ) -> None:
        if previous is not None:
            await asyncio.gather(previous, return_exceptions=True)  # one Live write at a time, in order
        if session.closed or session.sequence != sequence:
            return
        coordinator = entry.runtime_data
        device = coordinator.device
        try:
            if not session.written:
                if device.state.value("power") is not True:  # the reference sends no effect to a light that is off
                    raise SessionError("preview_target_off", "Live runs only while the light is on")
                session.snapshot = device.snapshot()  # None: Live only, this lamp cannot be put back
                if session.snapshot is None and coordinator.resolved.restorable:  # read its static appearance first
                    await device.refresh()
                    if session.closed or session.sequence != sequence:
                        return
                    session.snapshot = device.snapshot()
                    if session.snapshot is None:
                        raise SessionError("recovery_not_ready", "the light's static appearance is not known yet")
            elif device.commands.owner is not session:
                return  # something else changed the light since our last write: Live is over
            self._status(
                session,
                "writing",
                compiled.kind,
                sequence=sequence,
                scene=scene,
                default_action=default_action,
            )
            first_write = not session.written
            session.written = True  # a failed write is still ours to put back

            def current() -> bool:
                return (
                    not session.closed
                    and device.state.value("power") is True
                    and (first_write or device.commands.owner is session)
                )

            confirmed = await coordinator.submit(compiled.intent, owner=session, when=current)
        except (*DEVICE_FAILURES, EffectError, ValueError, SessionError) as err:
            self._status(
                session,
                "failed",
                compiled.kind,
                _error_code(err),
                str(err),
                sequence=sequence,
                scene=scene,
                default_action=default_action,
            )
            return
        if confirmed and saving is not None and not session.closed and session.sequence == sequence:
            try:
                kept = await saving()
                if kept is not None:
                    default_action = "set" if kept else "reset"
                    if not session.closed and session.sequence == sequence:
                        session.default_action = default_action
            except (StorageError, OSError, EffectError) as err:
                self._status(
                    session,
                    "failed",
                    compiled.kind,
                    "storage_failed",
                    f"the light changed, but {err}",
                    sequence=sequence,
                    scene=scene,
                    default_action=default_action,
                )
                return
        if confirmed:
            completed = intents.complete(
                compiled.intent, coordinator.device.state.reported, coordinator.device.commands.saved
            )
            if self._retain_music(entry, completed, session=session) is not None:
                self._changed(entry.entry_id)
        self._status(
            session,
            "confirmed" if confirmed else "unconfirmed",
            compiled.kind,
            sequence=sequence,
            scene=scene,
            default_action=default_action,
        )

    async def cancel(self, session: Session) -> dict[str, Any]:
        """Stop future Live work, wait for the active write, then restore the original appearance."""
        await self._close(session)
        outcome: dict[str, Any] = {"config_entry_id": session.entry_id, "error_code": None, "error_message": None}
        entry = loaded_entry(self.hass, session.entry_id) if session.entry_id else None
        if entry is None or not session.written:
            return {**outcome, "outcome": "not_written"}
        if session.snapshot is None:
            return {**outcome, "outcome": "live_only"}  # the effect stays: this lamp cannot be put back
        coordinator = entry.runtime_data
        if coordinator.device.commands.owner is not session:
            return {**outcome, "outcome": "superseded"}
        try:
            confirmed = await coordinator.submit(
                intents.PutBack(session.snapshot),
                owner=session,
                when=lambda: coordinator.device.commands.owner is session,
            )
        except (*DEVICE_FAILURES, ValueError) as err:
            return {**outcome, "outcome": "failed", "error_code": _error_code(err), "error_message": str(err)}
        if coordinator.device.commands.owner is not session:
            return {**outcome, "outcome": "superseded"}
        if not confirmed:
            message = "the light did not confirm its previous appearance"
            return {**outcome, "outcome": "failed", "error_code": UNCONFIRMED, "error_message": message}
        self._status(
            session,
            "cancelled",
            session.status["content_kind"] if session.status else "unknown",
            sequence=session.sequence,
            scene=(session.scene_id, session.effect_id),
            default_action=session.default_action,
        )
        self._restore_retained_music(session)
        # Not exact: the effect it ran before cannot be started again, so its static appearance is back instead.
        return {**outcome, "outcome": "restored" if session.snapshot.exact else "restored_static"}

    async def supersede(self, entry_id: str, reason: str) -> None:
        """A committed Apply takes ownership: Live sessions on the light stop without restoring."""
        for session in [s for s in self.sessions.values() if s.entry_id == entry_id]:
            await self._close(session)
            kind = session.status["content_kind"] if session.status else "unknown"
            self._status(
                session,
                "cancelled",
                kind,
                reason,
                sequence=session.sequence,
                scene=(session.scene_id, session.effect_id),
                default_action=session.default_action,
            )

    async def _close(self, session: Session) -> None:
        """No more Live work for the session: its queued writes never run and its active one finishes."""
        self.sessions.pop(session.id, None)
        session.closed = True
        if session.expiry is not None:
            session.expiry()
            session.expiry = None
        if session.task is not None:
            await asyncio.gather(session.task, return_exceptions=True)

    def _status(
        self,
        session: Session,
        phase: str,
        kind: str,
        error: str | None = None,
        message: str | None = None,
        *,
        sequence: int,
        scene: tuple[int | None, int | None],
        default_action: str | None,
    ) -> None:
        session.revision += 1
        session.status = {
            "session_id": session.id,
            "config_entry_id": session.entry_id,
            "revision": session.revision,
            "sequence": sequence,
            "phase": phase,
            "content_kind": kind,
            "confidence": "activation_match" if phase == "confirmed" else "unknown",
            "error_code": error,
            "error_message": message,
            "write_disposition": "completed" if phase in ("confirmed", "unconfirmed") else "not_started",
            "persist_default": default_action is not None,
            "scene_id": scene[0],
            "effect_id": scene[1],
            "default_action": default_action,
        }
        for listener in tuple(session.listeners):
            listener(session.status)

    def _retain_music(
        self,
        entry: ConfigEntry,
        intent: intents.Intent,
        *,
        revision: int | None = None,
        session: Session | None = None,
    ) -> dict[str, Any] | None:
        if not isinstance(intent, intents.MusicIntent):
            return None
        model = entry.runtime_data.resolved
        mode = (
            None
            if model.music is None
            else next((mode for mode in model.music.modes if mode.slug == intent.mode), None)
        )
        if mode is None:
            return None
        if mode.preset is None:
            return None
        key = (entry.entry_id, mode.slug)
        current = self.retained_music.get(key)
        if session is not None:
            session.prior_retained_music.setdefault(key, copy.deepcopy(current))
        retained = {
            "revision": revision if revision is not None else 0 if current is None else int(current["revision"]) + 1,
            "parameters": dict(intent.parameters),
            "calm": intent.calm,
            "palette": intent.palette,
            "colour": intent.colour,
            "sensitivity": intent.sensitivity,
        }
        self.retained_music[key] = retained
        return self._retained_music_edit(mode.slug, retained)

    def _restore_retained_music(self, session: Session) -> None:
        if not session.prior_retained_music:
            return
        for key, prior in session.prior_retained_music.items():
            if prior is None:
                self.retained_music.pop(key, None)
                continue
            current = self.retained_music.get(key)
            revision = max(int(current["revision"]) if current is not None else -1, int(prior["revision"])) + 1
            self.retained_music[key] = {**prior, "revision": revision}
        if session.entry_id is not None:
            self._changed(session.entry_id)

    @staticmethod
    def _retained_music_edit(slug: str, retained: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "mode": slug,
            "revision": retained["revision"],
            "parameters": retained["parameters"],
            "calm": retained["calm"],
        }

    def user_state(self, user_id: str) -> dict[str, Any]:
        state = self.docs[USER_STATE].data["users"].get(user_id)
        if not isinstance(state, dict):
            return {"owner_id": user_id, "recent_colours": [], "selected_config_entry_id": None, "navigation": {}}
        return state

    def set_user_state(self, user_id: str, selected: str | None, navigation: dict[str, Any]) -> dict[str, Any]:
        check_document(navigation, "navigation", _NAVIGATION_MAX_BYTES)
        state = {**self.user_state(user_id), "selected_config_entry_id": selected, "navigation": navigation}
        document = self.docs[USER_STATE]
        document.data = {**document.data, "users": {**document.data["users"], user_id: state}}
        document.store.async_delay_save(lambda: document.data, _USER_STATE_SAVE_DELAY)
        return state

    async def forget_entry(self, entry_id: str) -> None:
        """A removed config entry takes its per-device records with it."""
        self._compatible.pop(entry_id, None)
        self.retained_music = {key: value for key, value in self.retained_music.items() if key[0] != entry_id}
        self.retained_music_locks = {
            key: value for key, value in self.retained_music_locks.items() if key[0] != entry_id
        }
        if entry_id in self.docs[DEVICE_CACHE].data["devices"]:
            await self.docs[DEVICE_CACHE].update(
                lambda d: {**d, "devices": {k: v for k, v in d["devices"].items() if k != entry_id}}
            )


class SessionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class SavedNameError(EffectError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


_PUBLIC = (
    *("operation_id", "config_entry_id", "diy_code", "content_kind", "target_mode", "target_effect", "phase"),
    *("updated_at", "item_id", "item_version", "source_kind", "selector_label", "source_origin_kind"),
    *("source_origin_id", "source_content_hash", "error_code", "progress_current", "progress_total"),
    *("verification_confidence", "evidence_codes"),
)
_ACTIVE_HINT_KEYS = ("source_kind", "content_hash", "observable_signature", "confidence", "item_id", "item_version")


def _public_active_state(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, Mapping):
        return None
    hint = raw.get("active_effect")
    public_hint = {key: hint[key] for key in _ACTIVE_HINT_KEYS if key in hint} if isinstance(hint, Mapping) else None
    out: dict[str, Any] = {"active_effect": public_hint}
    if "mode" in raw:
        out["mode"] = raw["mode"]
    if "diy_code" in raw:
        out["diy_code"] = raw["diy_code"]
    return out


def public_record(record: dict[str, Any]) -> dict[str, Any]:
    return {key: record.get(key) for key in _PUBLIC}


def source(item: Any, kind: str) -> dict[str, Any]:
    """Deployment attribution: a saved item, or a detached snapshot of authored content."""
    saved = kind == "saved_effect"
    return {
        "source_kind": kind,
        "selector_label": item.name,
        "source_origin_kind": item.origin["kind"],
        "source_origin_id": item.origin["source_id"],
        "source_content_hash": item.content_hash,
        "item_id": item.id if saved else None,
        "item_version": item.version if saved else None,
    }


def _reserved_names(hass: HomeAssistant) -> frozenset[str]:
    names = {normalise(EFFECT_OFF), normalise("Custom")}
    models = (
        entry.runtime_data.resolved
        for entry in hass.config_entries.async_entries(DOMAIN)
        if loaded_entry(hass, entry.entry_id) is not None
    )
    for model in models:
        names |= reserved_template_names(model)
        for entry in entries(model, frozenset(EFFECT_CATEGORIES), prefix=False):
            names |= entry.aliases
    return frozenset(names)


def _labels(item: Item, existing: dict[str, Any], labels: list[int] | None) -> dict[str, Any]:
    extensions = {k: v for k, v in existing.items() if k != EDITOR_EXTENSION_KEY}
    if labels is None:
        return extensions
    layers = item.content.get("layers")
    if not isinstance(layers, list) or len(labels) != len(layers) or len(set(labels)) != len(labels):
        raise EffectError("layer labels must be unique and match the layer count")
    return {**extensions, EDITOR_EXTENSION_KEY: {"layer_labels": labels}}


def _after(previous: str) -> str:
    current = datetime.fromisoformat(previous)
    stamp = datetime.now(UTC)
    return (stamp if stamp > current else current + timedelta(microseconds=1)).isoformat()


def _error_code(err: BaseException) -> str:
    if isinstance(err, SessionError):
        return err.code
    if isinstance(err, EffectError | ValueError):
        return "invalid_format"
    return "device_command_failed"


async def async_setup_studio(hass: HomeAssistant) -> Studio | None:
    """Load Studio storage; if it cannot be read, Studio stays off and the lights keep working."""
    studio = Studio(hass)
    try:
        await studio.load()
    except (StorageError, OSError, UnsupportedStorageVersionError) as err:
        _LOGGER.exception("Effect Studio storage is unavailable (%s); lights keep working", type(err).__name__)
        return None
    hass.data[DATA_KEY] = studio
    return studio


@callback
def entry_removed(hass: HomeAssistant, entry_id: str) -> None:
    """A removed lamp, or one that became another model, takes its Studio records and saved defaults with it."""
    if (studio := get_studio(hass)) is not None:
        hass.async_create_task(studio.forget_entry(entry_id))
    if (defaults := get_defaults(hass)) is not None:
        hass.async_create_task(defaults.forget_entry(entry_id))
