"""Live preview execution, ownership and session lifecycle."""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import replace
from itertools import count
from time import time_ns
from typing import Any, Literal

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HassJob, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

from ..command_errors import command_error_key
from ..const import DOMAIN
from ..effects.compiler import Compiled
from ..models.editing import EffectError
from ..models.product import Resolved
from ..models.vocab import Capability
from ..runtime import intents
from ..runtime.commands import CompiledSubmission, DeviceCommandError
from ..runtime.refusals import BlockedError
from ..storage import Document, StorageError
from .playback import pending
from .saved import ACTIVATION_MATCH, SavedEffects, loaded_entry
from .session import Session, SessionError

UNCONFIRMED = "device_state_unconfirmed"  # the lamp did not confirm what was written

# Zero denotes defaults.  Seed in microseconds so revisions survive cache resets and fit a JavaScript integer.
_MUSIC_REVISIONS = count(time_ns() // 1000)


def _music_update(session: Session, model: Resolved, revision: int, intent: intents.Intent) -> intents.Intent:
    previous = session.last_music
    if (
        isinstance(intent, intents.MusicIntent)
        and previous is not None
        and session.last_music_model is model
        and session.last_music_observation == revision
        and model.music is not None
        and model.music.can_update_sensitivity(intent.mode)
        and intent.sensitivity != previous.sensitivity
        and replace(intent, sensitivity=previous.sensitivity) == previous
    ):
        return replace(intent, sensitivity_only=True)
    return intent


# A Live session nobody watches for this long releases ownership without a write.
LIVE_IDLE_SECONDS = 300.0
CHANGED_OUTSIDE = "changed_outside"  # why Live ended: something else changed the light
_COMMAND_MESSAGES = {
    "calibration_uncertain": "White balance calibration may have started, but completion was not reported.",
    "device_command_rejected": "The light refused the requested operation.",
    "device_command_unanswered": "The light did not provide the reply needed to complete the operation.",
    "device_command_timed_out": "The Bluetooth operation timed out.",
    "device_communication_failed": "Bluetooth communication with the light failed.",
    "device_command_failed": "The device command failed.",
}


def operation_error(err: DeviceCommandError | ValueError | SessionError | StorageError) -> tuple[str, str]:
    """Public code and message for Apply and Live failures."""
    if isinstance(err, SessionError):
        return err.code, str(err)
    if isinstance(err, BlockedError):
        return "invalid_format", str(err)
    if isinstance(err, StorageError):
        return "storage_failed", "Effect Studio could not save the playback state."
    if isinstance(err, DeviceCommandError):
        key = command_error_key(err)
        return key, _COMMAND_MESSAGES[key]
    return "invalid_format", "The requested effect or settings are invalid or unsupported."


class Live:
    def __init__(
        self, hass: HomeAssistant, saved: SavedEffects, changed: Callable[[str], None], cache: Document
    ) -> None:
        self.hass = hass
        self.saved = saved
        self.cache = cache
        self._changed = changed
        self.sessions: dict[str, Session] = {}
        self.applying: set[str] = set()
        self.retained_music: dict[tuple[str, str], dict[str, Any]] = {}

    def session(self, session_id: str, owner: object) -> Session:
        if (session := self.sessions.get(session_id)) is None:
            session = self.sessions[session_id] = Session(session_id, owner)
            self._expire_when_idle(session)
        if session.owner is not owner:
            raise SessionError("preview_session_unauthorized", "the Live session belongs to another connection")
        return session

    def listen(self, session: Session, listener: Callable[[dict[str, Any]], None]) -> Callable[[], None]:
        """Follow a session's status while the editor connection remains subscribed."""
        session.listeners.add(listener)
        if session.expiry is not None:
            session.expiry()
            session.expiry = None

        def stop() -> None:
            session.listeners.discard(listener)
            if not session.listeners:
                if session.closed:
                    self._expire_when_idle(session)
                else:
                    session.stopped_through = session.sequence
                    self.hass.async_create_task(self.release(session), f"{DOMAIN} release unwatched Live session")

        return stop

    def _expire_when_idle(self, session: Session) -> None:
        @callback
        def expire(_now: object) -> None:
            session.expiry = None
            if not session.listeners and self.sessions.get(session.id) is session:
                if session.closed:
                    self.sessions.pop(session.id, None)
                else:
                    self.hass.async_create_task(self.release(session), f"{DOMAIN} end idle Live session")

        if session.expiry is not None:
            session.expiry()
        session.expiry = async_call_later(self.hass, LIVE_IDLE_SECONDS, HassJob(expire, cancel_on_shutdown=True))

    async def preview(
        self,
        session: Session,
        entry: ConfigEntry,
        sequence: int,
        content: dict[str, Any],
        scene: tuple[int, int] | None = None,
        diy_code: int | None = None,
    ) -> None:
        """Queue a Live write; a newer sequence replaces one that has not started."""
        if session.closed or entry.entry_id in self.applying:
            raise SessionError("preview_session_not_found", "the Live session is not accepting changes")
        session.check_target(entry.entry_id)
        if sequence <= session.stopped_through:
            return
        if sequence <= session.sequence:
            raise SessionError("invalid_format", "Live sequence must increase")
        model = entry.runtime_data.resolved
        submission = CompiledSubmission(model)
        if diy_code is None:
            diy_code = await self.saved.destination(entry, content)
            session.check_target(entry.entry_id)
            if (
                session.closed
                or entry.entry_id in self.applying
                or sequence <= max(session.sequence, session.stopped_through)
            ):
                return
            submission.check(entry.runtime_data.resolved)
        compiled = self.saved.compile(model, content, diy_code, draft=True)
        pin = self.saved.pin(entry, content, diy_code)
        scene_identity: tuple[int | None, int | None] = (None, None) if scene is None else scene
        session.entry_id, session.sequence = entry.entry_id, sequence
        session.latest_submission = submission
        session.scene_id, session.effect_id = scene_identity
        previous, session.task = session.task, None
        self._status(
            session,
            "queued",
            compiled.kind,
            sequence=sequence,
            scene=scene_identity,
        )
        session.task = self.hass.async_create_background_task(
            self._preview(session, entry, sequence, scene_identity, compiled, submission, previous, pin),
            f"{DOMAIN} live preview",
        )

    async def _preview(
        self,
        session: Session,
        entry: ConfigEntry,
        sequence: int,
        scene: tuple[int | None, int | None],
        compiled: Compiled,
        submission: CompiledSubmission,
        previous: asyncio.Task[None] | None,
        pin: tuple[str, int] | None,
    ) -> None:
        if previous is not None:
            await asyncio.gather(previous, return_exceptions=True)  # one Live write at a time, in order

        def queued() -> bool:
            return not session.closed and session.stopped_through < sequence == session.sequence

        if not queued():
            return
        coordinator = entry.runtime_data
        device = coordinator.device
        owner = device.commands.owner
        try:
            if not session.can_preview(owner, device.state):
                self._end(session, CHANGED_OUTSIDE)
                return
            submission.check(model := coordinator.resolved)
            self._status(
                session,
                "writing",
                compiled.kind,
                sequence=sequence,
                scene=scene,
            )
            starting_revision = device.state.appearance_revision

            def active() -> bool:
                return not session.closed and session.stopped_through < sequence and device.state.value("power") is True

            def current() -> bool:
                return (
                    active()
                    and device.commands.owner is owner
                    and device.state.appearance_revision == starting_revision
                )

            def still_current() -> bool:
                return active() and device.commands.owner is session

            intent = (
                compiled.intent
                if isinstance(compiled.intent, intents.VideoIntent) and model.video is not None and model.video.fresh
                else intents.complete(compiled.intent, device.state.reported, device.commands.saved, model=model)
            )
            revision = device.observation_revision
            outgoing = _music_update(session, model, revision, intent)
            previous_signature = session.confirmed_signature
            session.begin_write(submission)
            session.appearance_revision = None
            try:
                with self.saved.library.upload(pin):
                    async with pending(self.cache, entry, submission, pin[1] if pin else None) as outcome:
                        if not queued():
                            return
                        confirmed = await coordinator.submit(
                            outgoing,
                            owner=session,
                            when=current,
                            still_current=still_current,
                            selector_when=lambda: device.observation_revision == revision and still_current(),
                            submission=submission,
                        )
                        outcome["phase"] = "confirmed" if confirmed else "uncertain"
            finally:
                session.appearance_revision = device.state.appearance_revision
                if (
                    not submission.attempted
                    and previous_signature is not None
                    and device.commands.owner is session
                    and session.appearance_revision == starting_revision
                ):
                    session.confirmed_signature = previous_signature
                    self._changed(entry.entry_id)
                if not session.written and device.commands.owner is session:
                    device.commands.owner = None
            if confirmed and not session.closed and device.commands.owner is session:
                session.confirmed_signature = compiled.signature
                self._changed(entry.entry_id)
            if (
                confirmed
                and isinstance(intent, intents.MusicIntent)
                and model.music is not None
                and model.music.can_update_sensitivity(intent.mode)
                and model.music.has_preset(intent.mode)
                and coordinator.resolved is model
                and device.commands.owner is session
            ):
                session.last_music, session.last_music_model = intent, model
                session.last_music_observation = device.observation_revision
        except (DeviceCommandError, EffectError, ValueError, SessionError, StorageError) as err:
            self._status(
                session,
                "failed",
                compiled.kind,
                *operation_error(err),
                disposition="may_have_started" if submission.attempted else "not_started",
                sequence=sequence,
                scene=scene,
            )
            return
        if confirmed:
            completed = intents.complete(
                compiled.intent,
                coordinator.device.state.reported,
                coordinator.device.commands.saved,
                model=coordinator.resolved,
            )
            if self.retain_music(entry, completed) is not None:
                self._changed(entry.entry_id)
        self._status(
            session,
            "confirmed" if confirmed else "unconfirmed",
            compiled.kind,
            None if confirmed else UNCONFIRMED,
            disposition="completed" if submission.attempted else "not_started",
            sequence=sequence,
            scene=scene,
        )

    def _end(self, session: Session, reason: str) -> None:
        """Release from within the session's own preview, which release waits for."""
        self.hass.async_create_task(self.release(session, reason), f"{DOMAIN} end Live session")

    async def supersede(self, entry_id: str, reason: str) -> None:
        """A foreground action takes ownership."""
        await asyncio.gather(
            *(self.release(s, reason) for s in tuple(self.sessions.values()) if s.entry_id == entry_id)
        )

    async def stop(self, session: Session, sequence: int) -> None:
        """Drain active work and invalidate preview requests sent before Live was switched off."""
        session.stopped_through = max(session.stopped_through, session.sequence, sequence)
        if session.task is not None:
            await asyncio.gather(session.task, return_exceptions=True)
        if not session.closed and session.status is not None and session.sequence <= session.stopped_through:
            self._status(
                session,
                "stopped",
                session.status["content_kind"],
                sequence=session.sequence,
                scene=(session.scene_id, session.effect_id),
            )

    async def release(self, session: Session, reason: str = "editor_closed") -> None:
        if session.closed:
            return
        await self._close(session)
        self._release_owner(session)
        if session.status is not None:
            self._status(
                session,
                "cancelled",
                session.status["content_kind"],
                reason,
                sequence=session.sequence,
                scene=(session.scene_id, session.effect_id),
            )

    def _release_owner(self, session: Session) -> None:
        entry = loaded_entry(self.hass, session.entry_id) if session.entry_id else None
        if entry is not None and entry.runtime_data.device.commands.owner is session:
            entry.runtime_data.device.commands.owner = None
            self._changed(entry.entry_id)

    async def _close(self, session: Session) -> None:
        """No more Live work for the session: its queued writes never run and its active one finishes."""
        session.closed = True
        if session.expiry is not None:
            session.expiry()
            session.expiry = None
        if session.task is not None:
            await asyncio.gather(session.task, return_exceptions=True)
        if not session.listeners:
            self._expire_when_idle(session)

    def _status(
        self,
        session: Session,
        phase: Literal["queued", "writing", "confirmed", "unconfirmed", "failed", "stopped", "cancelled"],
        kind: str,
        error: str | None = None,
        message: str | None = None,
        *,
        sequence: int,
        scene: tuple[int | None, int | None],
        disposition: Literal["not_started", "may_have_started", "completed"] = "not_started",
    ) -> None:
        session.revision += 1
        if phase in ("stopped", "cancelled") and session.status is not None:
            disposition = session.status["write_disposition"]
            # A cancelled task can exit during submission without publishing a final status.
            if disposition == "not_started" and session.latest_submission and session.latest_submission.attempted:
                disposition = "may_have_started"
        status: dict[str, Any] = {
            "session_id": session.id,
            "config_entry_id": session.entry_id,
            "revision": session.revision,
            "sequence": sequence,
            "phase": phase,
            "content_kind": kind,
            "confidence": ACTIVATION_MATCH if phase == "confirmed" else "unknown",
            "error_code": error,
            "error_message": message,
            "write_disposition": disposition,
            "scene_id": scene[0],
            "effect_id": scene[1],
        }
        if sequence == session.sequence:
            session.status = status
        for listener in tuple(session.listeners):
            listener(status)

    def active_music_edit(self, entry: ConfigEntry) -> dict[str, Any] | None:
        """Only the active preset on this controller can be edited in place."""
        coordinator = entry.runtime_data
        model = coordinator.resolved
        if Capability.MUSIC not in model.capabilities or model.music is None:
            return None
        mode = coordinator.device.state.value("mode")
        for option in model.music.modes:
            if (
                mode == ("music", option.code)
                and option.preset is not None
                and (retained := self.retained_music.get((entry.entry_id, option.slug))) is not None
                and retained["context"] == coordinator.effect_context
                and retained["model"] is model
            ):
                return self.retained_music_edit(option.slug, retained)
        return None

    def retain_music(
        self,
        entry: ConfigEntry,
        intent: intents.Intent,
    ) -> dict[str, Any] | None:
        if not isinstance(intent, intents.MusicIntent):
            return None
        model = entry.runtime_data.resolved
        if Capability.MUSIC not in model.capabilities or model.music is None or not model.music.has_preset(intent.mode):
            return None
        key = (entry.entry_id, intent.mode)
        retained = {
            "context": entry.runtime_data.effect_context,
            "model": model,
            "revision": next(_MUSIC_REVISIONS),
            "parameters": dict(intent.parameters),
            "calm": intent.calm,
            "palette": intent.palette,
            "part_palettes": dict(intent.part_palettes),
            "colour": intent.colour,
            "sensitivity": intent.sensitivity,
        }
        self.retained_music[key] = retained
        return self.retained_music_edit(intent.mode, retained)

    @staticmethod
    def retained_music_edit(slug: str, retained: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "mode": slug,
            "revision": retained["revision"],
            "parameters": retained["parameters"],
            "calm": retained["calm"],
        }
