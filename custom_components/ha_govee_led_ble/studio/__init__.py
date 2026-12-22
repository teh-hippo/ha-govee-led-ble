"""Effect Studio backend: saved effects, device payloads, Apply and Live over the runtime.

Apply and Live submit runtime intents through the coordinator. A Live write owns the light's appearance until
anything else changes it, which is when Live is over.
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import UnsupportedStorageVersionError
from homeassistant.util.hass_dict import HassKey

from ..const import DOMAIN
from ..defaults import get_defaults
from ..effects.compiler import automatic_code
from ..effects.content import STATIC_RGB_KIND, check_document
from ..runtime import intents
from ..runtime.commands import CompiledSubmission
from ..storage import Document, StorageError
from .device import DeviceView
from .device import public_record as public_record
from .device import source as source
from .live import LIVE_IDLE_SECONDS as LIVE_IDLE_SECONDS
from .live import UNCONFIRMED as UNCONFIRMED
from .live import Live
from .live import operation_error as operation_error
from .recovery import Recovery
from .recovery import Session as Session
from .recovery import SessionError as SessionError
from .saved import ACTIVATION_MATCH, SavedEffects, SourceKind
from .saved import EDITOR_EXTENSION_KEY as EDITOR_EXTENSION_KEY
from .saved import SavedNameError as SavedNameError
from .saved import loaded_entry as loaded_entry
from .store import DEVICE_CACHE, LIBRARY, STORES, USER_STATE, Library

_LOGGER = logging.getLogger(__name__)
DATA_KEY: HassKey[Studio] = HassKey(f"{DOMAIN}_studio")


def now() -> str:
    return datetime.now(UTC).isoformat()


def get_studio(hass: HomeAssistant) -> Studio | None:
    return hass.data.get(DATA_KEY)


_NAVIGATION_MAX_BYTES = 16_384
_USER_STATE_SAVE_DELAY = 5  # seconds; navigation changes with every click


class Studio:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.docs = {key: Document(hass, key, spec) for key, spec in STORES.items()}
        self.library = Library(self.docs[LIBRARY])
        self.device_listeners: set[Callable[[str], None]] = set()
        self.retained_music_locks: dict[tuple[str, str], asyncio.Lock] = {}
        self.saved = SavedEffects(hass, self.library)
        cache = self.docs[DEVICE_CACHE]
        self.live = Live(hass, Recovery(self.saved, cache), self.device_changed)
        self.view = DeviceView(self.saved, cache, self.live)

    async def load(self) -> None:
        for document in self.docs.values():
            await document.load()
        self.library.validate()

    def device_changed(self, entry_id: str) -> None:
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
        submission = CompiledSubmission(coordinator.resolved)
        if diy_code is None:
            diy_code = automatic_code(submission.model, content, source.get("item_id") or entry.entry_id)
        design_versions = self.saved.design_versions(content)
        compiled = self.saved.compile(
            submission.model, content, diy_code, draft=source.get("source_kind") == SourceKind.SNAPSHOT
        )
        if entry.entry_id in self.live.applying:
            raise SessionError("preview_target_unavailable", "an Apply is already running on this light")
        self.live.applying.add(entry.entry_id)
        sessions = [s for s in self.live.sessions.values() if s.entry_id == entry.entry_id]
        for session in sessions:
            session.applying = True
        try:
            await asyncio.gather(*(self.live.stop(session, session.sequence) for session in sessions))
            submission.check(coordinator.resolved)
            commands = coordinator.device.commands
            previous = commands.owner
            owner = object()
            try:
                confirmed = await coordinator.submit(
                    compiled.intent,
                    owner=owner,
                    when=lambda: commands.owner is previous,
                    still_current=lambda: commands.owner is owner,
                    submission=submission,
                )
            finally:
                if commands.owner is owner:
                    commands.owner = None if submission.attempted else previous
                if submission.attempted:
                    await self.live.supersede(entry.entry_id, "committed_apply")
            if confirmed and not submission.attempted:
                await self.live.supersede(entry.entry_id, "committed_apply")
        finally:
            self.live.applying.discard(entry.entry_id)
            for session in sessions:
                session.applying = False
                self.live.recovery_changed(session)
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
            "verification_confidence": ACTIVATION_MATCH if confirmed else "unknown",
            "observable_signature": compiled.signature,
        }
        if not submission.attempted:
            return record
        if confirmed:
            completed = intents.complete(
                compiled.intent,
                coordinator.device.state.reported,
                coordinator.device.commands.saved,
                model=submission.model,
            )
            self.live.retain_music(entry, completed)
        active_effect: dict[str, Any] = {
            "source_kind": record["source_kind"],
            "content_hash": record["source_content_hash"],
            "observable_signature": compiled.signature,
            "confidence": record["verification_confidence"],
            "item_id": record["item_id"],
            "item_version": record["item_version"],
        }
        if design_versions:
            active_effect["design_versions"] = design_versions
        if compiled.kind == STATIC_RGB_KIND and isinstance(compiled.intent, intents.SegmentColour):
            expected: list[list[Any] | None] = [None] * submission.model.segments
            for segments, colour in compiled.intent.groups:
                for segment in segments:
                    expected[segment - 1] = [list(c) if isinstance(c, tuple) else c for c in colour]
            active_effect["static_rgb"] = expected
        observed = {
            "mode": record["target_mode"],
            "diy_code": record["diy_code"],
            "active_effect": active_effect,
        }
        context = coordinator.effect_context if confirmed else None
        await self.docs[DEVICE_CACHE].update(lambda d: {**d, "devices": {**d["devices"], entry.entry_id: observed}})
        coordinator.effect_confirmation = context
        self.device_changed(entry.entry_id)
        return record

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
        self.saved.forget_entry(entry_id)
        for key in tuple(self.live.retained_music):
            if key[0] == entry_id:
                del self.live.retained_music[key]
        self.retained_music_locks = {
            key: value for key, value in self.retained_music_locks.items() if key[0] != entry_id
        }
        await self.docs[DEVICE_CACHE].update(
            lambda d: {**d, "devices": {k: v for k, v in d["devices"].items() if k != entry_id}}
        )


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
