"""Effect Studio backend: saved effects, device payloads, Apply and Live over the runtime.

Apply and Live submit runtime intents through the coordinator. A Live write owns the light's appearance until
anything else changes it, which is when Live is over.
"""

import asyncio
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
from ..effect_names import entries, normalise
from ..effects.compiler import COMPILER_VERSION, Compiled, compile_content, facts, reported_signatures
from ..effects.content import GENERIC_DIY_KINDS, EffectError, Item, canonical_hash, check_document
from ..models import catalogue
from ..models.registry import MODELS
from ..models.vocab import EffectKind, Model, VideoSetting, outcomes
from ..runtime import intents
from ..runtime.commands import RejectedError
from ..storage import Document, StorageError
from .store import DEPLOYMENTS, DEVICE_CACHE, LIBRARY, STORES, USER_STATE, WORKSPACES, Deployments, Library

_LOGGER = logging.getLogger(__name__)
DATA_KEY: HassKey[Studio] = HassKey(f"{DOMAIN}_studio")
EDITOR_EXTENSION_KEY = f"{DOMAIN}.editor"
DEVICE_FIELDS = (
    *("catalogue", "custom_effects", "physical_ic_capacity", "physical_ic_count", "profiles", "readback"),
    "static_composition",
)
DEVICE_FAILURES = (BleakError, TimeoutError, RejectedError)
UNCONFIRMED = "device_state_unconfirmed"  # the lamp did not confirm what was written
# Studio's kinds of uploaded effect, by the name its support flags use and its workflows end with.
_UPLOADED = {
    "painted": EffectKind.PAINTED,
    "single": EffectKind.PALETTE,
    "multi": EffectKind.PALETTE_COMBINED,
    "palette_diy": EffectKind.PALETTE,
    "advanced": EffectKind.LAYERED,
}


def _uploaded(kind: str) -> EffectKind | None:
    return _UPLOADED.get(kind) or _UPLOADED.get(kind.rpartition("_")[2])


# Scene workflows that upload a scene's body, so need a lamp that takes scene uploads.
_SCENE_UPLOADS = frozenset({"scene_palette", "scene_layered"})


def _offered(data: Mapping[str, Any], model: Model) -> dict[str, Any]:
    """Studio's model facts narrowed to the uploads and scenes this lamp's identity takes; authoring facts stay
    whole."""
    taken = model.effects.keys()
    scenes = model.scenes is not None
    scene_uploads = model.scenes is not None and model.scenes.selector_codes is None

    def narrowed(flags: Mapping[str, str]) -> dict[str, str]:
        return {
            kind: "unsupported" if (uploaded := _uploaded(kind)) is not None and uploaded not in taken else support
            for kind, support in flags.items()
        }

    def offered(kind: str) -> bool:
        if kind in _SCENE_UPLOADS:
            return scene_uploads
        if kind == "scene_builtin":
            return scenes
        return _uploaded(kind) in (None, *taken)

    catalogue = data["catalogue"]
    return {
        **data,
        "custom_effects": narrowed(data["custom_effects"]),
        "catalogue": {
            **catalogue,
            "supports": narrowed(catalogue["supports"]),
            "apply": narrowed(catalogue["apply"]),
            "workflows": [flow for flow in catalogue["workflows"] if offered(flow["content_kind"])],
        },
    }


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
    closed: bool = False  # cancelled or superseded: queued work that has not started never runs
    task: asyncio.Task[None] | None = None
    listeners: set[Callable[[dict[str, Any]], None]] = field(default_factory=set)
    expiry: CALLBACK_TYPE | None = None  # pending end of an unwatched session


# A Live session nobody watches for this long (a closed tab) ends and restores the light.
LIVE_IDLE_SECONDS = 300.0
_NAVIGATION_MAX_BYTES = 16_384
_USER_STATE_SAVE_DELAY = 5  # seconds; navigation changes with every click


class Studio:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.docs = {key: Document(hass, key, spec) for key, spec in STORES.items()}
        self.library = Library(self.docs[LIBRARY])
        self.deployments = Deployments(self.docs[DEPLOYMENTS])
        self.sessions: dict[str, Session] = {}
        self.device_listeners: set[Callable[[str], None]] = set()
        # Per entry: the library generation, the identity's model and each saved item's compatibility.
        self._compatible: dict[str, tuple[int, Model, dict[str, dict[str, Any]]]] = {}

    async def load(self) -> None:
        for document in self.docs.values():
            await document.load()
        self.library.validate()
        await self.deployments.settle_interrupted()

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
        content = item.content
        template = content.get("template")
        model = content.get("model")
        if isinstance(template, dict) and item.kind.startswith("scene_"):
            model = template.get("sku")
        elif model is None and item.target_hint is not None:
            model = item.target_hint.get("model")
        elif model is None and item.kind in GENERIC_DIY_KINDS:  # generic DIY content belongs to its authoring model
            model = next((sku for sku, m in MODELS.items() if _runs(m, item.kind)), None)
        if model in MODELS:
            summary["model"] = model
        if item.kind == "native_effect":
            summary["native_workflow"] = content.get("workflow")
        if isinstance(template, dict) and (item.kind.startswith("scene_") or item.kind == "native_effect"):
            summary["template"] = template
        return summary

    def library_payload(self) -> dict[str, Any]:
        return {"generation": self.library.generation, "items": [self.summary(i) for i in self.library.items()]}

    def name_status(self, name: str, excluding: str | None = None) -> tuple[str, Item | None]:
        key = normalise(name)
        if key in _reserved_names():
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
            coordinator.device.check(compile_content(coordinator.resolved, item.content).intent)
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

    def device_payload(
        self, entry: ConfigEntry, light: str | None, can_read: bool, can_control: bool
    ) -> dict[str, Any]:
        coordinator = entry.runtime_data
        model = coordinator.resolved
        data = _offered(facts(model), model)
        identity = coordinator.device.identity
        payload = {name: data[name] for name in DEVICE_FIELDS}
        payload.update(
            config_entry_id=entry.entry_id,
            display_name=entry.title,
            model=model.sku,
            segment_count=model.commands.segments,
            light_entity_id=light,
            confirmation_issue=model.confirmation_issue,
            support_quality="experimental" if coordinator.experimental else "supported",
            effect_categories=[c for c in EFFECT_CATEGORIES if c in coordinator.effect_categories],
            music_settings=data["catalogue"]["music_settings"],
            show_experimental_feedback=entry.options.get(CONF_SHOW_EXPERIMENTAL_FEEDBACK, True),
            hw_version=identity.hardware,
            fw_version=identity.firmware,
            subordinate_20_version=None,
            subordinate_21_version=None,
            can_read=can_read,
            can_control=can_control,
            live_restore=coordinator.resolved.restorable,  # turning Live off can put this lamp back
            active_state=self.docs[DEVICE_CACHE].data["devices"].get(entry.entry_id),
            effect_compatibilities=self.compatibilities(entry),
            compatibility_revision=str(self.library.generation),
            preview_health=self.health(entry.entry_id),
        )
        if model.video is not None:
            taken = coordinator.resolved.video_settings
            payload["video_control_states"] = {
                setting.value: "supported" if setting in taken else "unsupported" for setting in VideoSetting
            }
        return payload

    def health(self, entry_id: str) -> dict[str, Any]:
        return {
            "config_entry_id": entry_id,
            "revision": 0,
            "phase": "healthy",
            "incident_id": None,
            "error_code": None,
            "error_message": None,
            "write_disposition": "completed",
            "checked_at": now(),
        }

    def applied(self, entry: ConfigEntry, mode: tuple[str, int | None]) -> str | None:
        """The saved item last applied to the light, while the lamp reports what it left running and it is unedited."""
        device = self.docs[DEVICE_CACHE].data["devices"].get(entry.entry_id) or {}
        active = device.get("active_effect") or {}
        if active.get("source_kind") != "saved_effect":
            return None
        if active.get("observable_signature") not in reported_signatures(entry.runtime_data.resolved, mode):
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
        record = {
            "operation_id": operation_id or str(uuid4()),
            "config_entry_id": entry.entry_id,
            "diy_code": compiled.diy_code,
            "content_kind": compiled.kind,
            "phase": "uploading",
            "compiler_version": COMPILER_VERSION,
            "artifact_sha256": None,
            "updated_at": now(),
            "target_mode": "custom" if compiled.diy_code is not None else compiled.mode[0],
            "target_effect": None,
            "evidence_codes": [],
            **source,
            "error_code": None,
            "progress_current": 0,
            "progress_total": 1,
            "verification_confidence": "unknown",
            "prior_state": None,
            "target_model": coordinator.model.sku,
            "observable_signature": compiled.signature,
        }
        await self.deployments.write(record)
        try:
            confirmed = await coordinator.submit(compiled.intent)
        except (*DEVICE_FAILURES, EffectError, ValueError) as err:
            record = {**record, "phase": "failed", "error_code": _error_code(err), "updated_at": now()}
            await self.deployments.write(record)
            raise
        record = {
            **record,
            "phase": "confirmed" if confirmed else "uncertain",
            "error_code": None if confirmed else UNCONFIRMED,
            "verification_confidence": "activation_match" if confirmed else "unknown",
            "progress_current": 1,
            "updated_at": now(),
        }
        await self.deployments.write(record)
        await self._observe(entry, compiled, record, confirmed)
        return record

    async def _observe(self, entry: ConfigEntry, compiled: Compiled, record: dict[str, Any], confirmed: bool) -> None:
        confidence = "activation_match" if confirmed else "unknown"
        observed = {
            "config_entry_id": entry.entry_id,
            "mode": record["target_mode"],
            "observed_at": record["updated_at"],
            "confidence": confidence,
            "diy_code": record["diy_code"],
            "effect": None,
            "native_mode": None,
            "matched_operation_id": record["operation_id"] if confirmed else None,
            "active_effect": {
                "source_kind": record["source_kind"],
                "selector_label": record["selector_label"],
                "content_hash": record["source_content_hash"],
                "origin": {"kind": record["source_origin_kind"], "source_id": record["source_origin_id"]},
                "observable_signature": compiled.signature,
                "confidence": confidence,
                "item_id": record["item_id"],
                "item_version": record["item_version"],
            },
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
            if not session.listeners:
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
    ) -> None:
        """Queue a Live write; a newer sequence replaces one that has not started. `default`: the defaults, template
        and time to save the content as the lamp's own version of that template once the lamp took it."""
        if session.entry_id not in (None, entry.entry_id):
            raise SessionError("preview_target_unavailable", "a Live session drives one light")
        if sequence <= session.sequence:
            raise SessionError("invalid_format", "Live sequence must increase")
        model = entry.runtime_data.resolved
        compiled = compile_content(model, content)
        session.entry_id, session.sequence = entry.entry_id, sequence
        session.default_action, saving = None, None
        if default is not None:
            defaults, template_id, updated_at = default
            same = canonical_hash(content) == canonical_hash(catalogue_template(model, template_id))
            session.default_action = "reset" if same else "set"
            saving = partial(defaults.set_template, entry.entry_id, model, template_id, content, updated_at)
        previous, session.task = session.task, None
        self._status(session, "queued", compiled.kind)
        session.task = self.hass.async_create_background_task(
            self._preview(session, entry, sequence, compiled, previous, saving), f"{DOMAIN} live preview"
        )

    async def _preview(
        self,
        session: Session,
        entry: ConfigEntry,
        sequence: int,
        compiled: Compiled,
        previous: asyncio.Task[None] | None,
        saving: Callable[[], Awaitable[bool]] | None = None,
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
                    session.snapshot = device.snapshot()
                    if session.snapshot is None:
                        raise SessionError("recovery_not_ready", "the light's static appearance is not known yet")
            elif device.commands.owner is not session:
                return  # something else changed the light since our last write: Live is over
            self._status(session, "writing", compiled.kind)
            session.written = True  # a failed write is still ours to put back
            confirmed = await coordinator.submit(compiled.intent, owner=session)
        except (*DEVICE_FAILURES, EffectError, ValueError, SessionError) as err:
            self._status(session, "failed", compiled.kind, _error_code(err), str(err))
            return
        if saving is not None:
            try:
                await saving()
            except (StorageError, OSError, EffectError) as err:
                self._status(session, "failed", compiled.kind, "storage_failed", f"the light changed, but {err}")
                return
        self._status(session, "confirmed" if confirmed else "unconfirmed", compiled.kind)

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
            confirmed = await coordinator.submit(intents.PutBack(session.snapshot))
        except (*DEVICE_FAILURES, ValueError) as err:
            return {**outcome, "outcome": "failed", "error_code": _error_code(err), "error_message": str(err)}
        if not confirmed:
            message = "the light did not confirm its previous appearance"
            return {**outcome, "outcome": "failed", "error_code": UNCONFIRMED, "error_message": message}
        self._status(session, "cancelled", session.status["content_kind"] if session.status else "unknown")
        # Not exact: the effect it ran before cannot be started again, so its static appearance is back instead.
        return {**outcome, "outcome": "restored" if session.snapshot.exact else "restored_static"}

    async def supersede(self, entry_id: str, reason: str) -> None:
        """A committed Apply takes ownership: Live sessions on the light stop without restoring."""
        for session in [s for s in self.sessions.values() if s.entry_id == entry_id]:
            await self._close(session)
            kind = session.status["content_kind"] if session.status else "unknown"
            self._status(session, "cancelled", kind, reason)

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
        self, session: Session, phase: str, kind: str, error: str | None = None, message: str | None = None
    ) -> None:
        session.revision += 1
        session.status = {
            "session_id": session.id,
            "config_entry_id": session.entry_id,
            "revision": session.revision,
            "sequence": session.sequence,
            "phase": phase,
            "content_kind": kind,
            "confidence": "activation_match" if phase == "confirmed" else "unknown",
            "error_code": error,
            "error_message": message,
            "write_disposition": "completed" if phase in ("confirmed", "unconfirmed") else "not_started",
            "persist_default": session.default_action is not None,
            "scene_id": None,
            "effect_id": None,
            "default_action": session.default_action,
        }
        for listener in tuple(session.listeners):
            listener(session.status)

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
        for key in (DEVICE_CACHE, WORKSPACES):
            if entry_id in self.docs[key].data["devices"]:
                await self.docs[key].update(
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


def _runs(model: Any, kind: str) -> bool:
    data = catalogue.studio(model.folder)
    return data is not None and any(flow["content_kind"] == kind for flow in data["catalogue"]["workflows"])


def _reserved_names() -> frozenset[str]:
    names = {normalise(EFFECT_OFF), normalise("Custom")}
    for model in (resolved for declared in MODELS.values() for resolved in outcomes(declared)):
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
