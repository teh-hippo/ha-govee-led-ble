"""Live preview execution, ownership and session lifecycle."""

import asyncio
import copy
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any, Literal

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HassJob, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

from ..command_errors import command_error_key
from ..const import DOMAIN
from ..effects.compiler import Compiled, automatic_code
from ..effects.content import EffectError
from ..models.vocab import Model
from ..runtime import intents
from ..runtime.commands import CompiledSubmission, DeviceCommandError
from .recovery import Recovery, Session, SessionError, restores_settings
from .saved import ACTIVATION_MATCH, loaded_entry

UNCONFIRMED = "device_state_unconfirmed"  # the lamp did not confirm what was written


def _music_update(session: Session, model: Model, revision: int, intent: intents.Intent) -> intents.Intent:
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


def operation_error(err: DeviceCommandError | ValueError | SessionError) -> tuple[str, str]:
    """Public code and message for Apply, Live, and restoration failures."""
    if isinstance(err, SessionError):
        return err.code, str(err)
    if isinstance(err, DeviceCommandError):
        key = command_error_key(err)
        return key, _COMMAND_MESSAGES[key]
    return "invalid_format", "The requested effect or settings are invalid or unsupported."


class Live:
    def __init__(self, hass: HomeAssistant, recovery: Recovery, changed: Callable[[str], None]) -> None:
        self.hass = hass
        self.recovery = recovery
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
        if session.entry_id not in (None, entry.entry_id):
            raise SessionError("preview_target_unavailable", "a Live session drives one light")
        if sequence <= session.stopped_through:
            return
        if sequence <= session.sequence:
            raise SessionError("invalid_format", "Live sequence must increase")
        model = entry.runtime_data.resolved
        submission = CompiledSubmission(model)
        if diy_code is None:
            diy_code = automatic_code(model, content, entry.entry_id)
        compiled = self.recovery.saved.compile(model, content, diy_code, draft=True)
        scene_identity: tuple[int | None, int | None] = (None, None) if scene is None else scene
        session.entry_id, session.sequence = entry.entry_id, sequence
        session.scene_id, session.effect_id = scene_identity
        if session.unsubscribe_device is None:
            session.unsubscribe_device = entry.runtime_data.async_add_listener(lambda: self.recovery_changed(session))
        previous, session.task = session.task, None
        self._status(
            session,
            "queued",
            compiled.kind,
            sequence=sequence,
            scene=scene_identity,
        )
        session.task = self.hass.async_create_background_task(
            self._preview(session, entry, sequence, scene_identity, compiled, submission, previous),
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
            if not session.written:
                await self.recovery.capture(session, entry, owner)
                if not queued() or device.commands.owner is not owner:
                    return
            elif owner is not session or session.appearance_revision != device.state.appearance_revision:
                self._end(session, CHANGED_OUTSIDE)
                return
            submission.check(model := coordinator.resolved)
            snapshot = session.snapshot if restores_settings(model, compiled.intent, session.snapshot) else None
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
                if isinstance(compiled.intent, intents.VideoIntent)
                and model.video is not None
                and model.video.fresh_mode
                else intents.complete(compiled.intent, device.state.reported, device.commands.saved, model=model)
            )
            revision = device.observation_revision
            outgoing = _music_update(session, model, revision, intent)
            session.note_outside_changes(device.state.reported)
            session.begin_write(submission)
            session.appearance_revision = None
            try:
                confirmed = await coordinator.submit(
                    outgoing,
                    owner=session,
                    when=current,
                    still_current=still_current,
                    selector_when=lambda: device.observation_revision == revision and still_current(),
                    submission=submission,
                )
            finally:
                if submission.attempted:
                    session.snapshot = snapshot
                session.appearance_revision = device.state.appearance_revision
                session.settled = intents.settings(model, device.state.reported)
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
                and any(mode.slug == intent.mode and mode.preset is not None for mode in model.music.modes)
                and coordinator.resolved is model
                and device.commands.owner is session
            ):
                session.last_music = intent
                session.last_music_model = model
                session.last_music_observation = device.observation_revision
        except (DeviceCommandError, EffectError, ValueError, SessionError) as err:
            self._status(
                session,
                "failed",
                compiled.kind,
                *operation_error(err),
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
            if self.retain_music(entry, completed, session=session) is not None:
                self._changed(entry.entry_id)
        self._status(
            session,
            "confirmed" if confirmed else "unconfirmed",
            compiled.kind,
            None if confirmed else UNCONFIRMED,
            sequence=sequence,
            scene=scene,
        )

    async def cancel(self, session: Session) -> dict[str, Any]:
        """Stop future Live work, wait for the active write, then restore the original appearance."""
        if session.closed or session.applying:
            raise SessionError("preview_target_unavailable", "an Apply is running on this light")
        await self._close(session)
        outcome: dict[str, Any] = {"config_entry_id": session.entry_id, "error_code": None, "error_message": None}
        entry = loaded_entry(self.hass, session.entry_id) if session.entry_id else None
        if entry is None or session.first_submission is None or not session.first_submission.attempted:
            return {**outcome, "outcome": "not_written"}
        coordinator = entry.runtime_data
        if coordinator.device.commands.owner is not session:
            return {**outcome, "outcome": "superseded"}
        session.note_outside_changes(coordinator.device.state.reported)
        snapshot = session.restorable_snapshot()
        if snapshot is None or not self.recovery.can_restore(session, entry):
            self._release_owner(session)
            return {**outcome, "outcome": "not_restorable"}
        try:
            restoration = CompiledSubmission(session.first_submission.model)
            confirmed = await coordinator.submit(
                intents.PutBack(snapshot),
                submission=restoration,
                owner=session,
                when=lambda: self.recovery.can_restore(session, entry),
                still_current=lambda: self.recovery.can_restore(session, entry),
            )
            if coordinator.device.commands.owner is not session or (
                not restoration.attempted and not self.recovery.can_restore(session, entry)
            ):
                return {**outcome, "outcome": "superseded"}
            if not confirmed:
                message = "the light did not confirm its previous appearance"
                return {**outcome, "outcome": "failed", "error_code": UNCONFIRMED, "error_message": message}
            if session.restore_confirmation:
                coordinator.effect_confirmation = coordinator.effect_context
            self._restore_retained_music(session)
            return {**outcome, "outcome": "restored"}
        except (DeviceCommandError, ValueError) as err:
            code, message = operation_error(err)
            return {**outcome, "outcome": "failed", "error_code": code, "error_message": message}
        finally:
            self._release_owner(session)

    def _end(self, session: Session, reason: str) -> None:
        """Release from within the session's own preview, which release waits for."""
        self.recovery_changed(session)
        self.hass.async_create_task(self.release(session, reason), f"{DOMAIN} end Live session")

    async def supersede(self, entry_id: str, reason: str) -> None:
        """A foreground action takes ownership without restoring."""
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

    def recovery_changed(self, session: Session) -> None:
        if session.closed or session.applying or session.appearance_revision is None or session.status is None:
            return
        entry = loaded_entry(self.hass, session.entry_id) if session.entry_id else None
        eligible = entry is not None and self.recovery.can_restore(session, entry)
        if not eligible:
            session.snapshot = None
        if eligible != session.recovery_available:
            session.recovery_available = eligible
            session.revision += 1
            session.status = {**session.status, "revision": session.revision, "can_cancel": eligible}
            for listener in tuple(session.listeners):
                listener(session.status)

    async def _close(self, session: Session) -> None:
        """No more Live work for the session: its queued writes never run and its active one finishes."""
        session.closed = True
        if session.expiry is not None:
            session.expiry()
            session.expiry = None
        if session.task is not None:
            await asyncio.gather(session.task, return_exceptions=True)
        if session.unsubscribe_device is not None:
            session.unsubscribe_device()
            session.unsubscribe_device = None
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
    ) -> None:
        entry = loaded_entry(self.hass, session.entry_id) if session.entry_id else None
        if sequence == session.sequence and session.appearance_revision is not None:
            session.recovery_available = (
                not session.closed and entry is not None and self.recovery.can_restore(session, entry)
            )
        session.revision += 1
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
            "write_disposition": "completed" if phase in ("confirmed", "unconfirmed") else "not_started",
            "can_cancel": session.recovery_available and not session.closed,
            "scene_id": scene[0],
            "effect_id": scene[1],
        }
        if sequence == session.sequence:
            session.status = status
        for listener in tuple(session.listeners):
            listener(status)

    def retain_music(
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
        return self.retained_music_edit(mode.slug, retained)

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
    def retained_music_edit(slug: str, retained: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "mode": slug,
            "revision": retained["revision"],
            "parameters": retained["parameters"],
            "calm": retained["calm"],
        }
