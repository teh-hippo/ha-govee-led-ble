"""Live session state and eligibility for restoring the prior appearance."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE

from ..effects.compiler import compile_content, content_route, reported_signatures
from ..effects.content import SCENE_GROUPS_KIND, EffectError
from ..models.vocab import Model, Read, WhiteBalanceScale
from ..runtime import intents
from ..runtime.commands import CompiledSubmission, DeviceCommandError
from ..runtime.state import DeviceState
from ..runtime.status import SCENE_ASSIGNMENTS, FieldKey
from ..storage import Document
from .saved import ACTIVATION_MATCH, SavedEffects, SourceKind


@dataclass
class Session:
    """A Live preview owned by one WebSocket connection."""

    id: str
    owner: object
    entry_id: str | None = None
    snapshot: intents.Snapshot | None = None  # what Cancel puts back, taken before the first Live write
    first_submission: CompiledSubmission | None = None
    confirmed_signature: str | None = None
    restore_confirmation: bool = False
    sequence: int = 0
    revision: int = 0
    status: dict[str, Any] | None = None
    scene_id: int | None = None
    effect_id: int | None = None
    closed: bool = False  # cancelled or superseded: queued work that has not started never runs
    stopped_through: int = 0
    applying: bool = False
    unsubscribe_device: CALLBACK_TYPE | None = None
    appearance_revision: int | None = None
    settled: dict[FieldKey, object] = field(default_factory=dict)  # settings as our last write left them
    changed_outside: set[FieldKey] = field(default_factory=set)  # settings something else has changed since
    recovery_available: bool = False
    task: asyncio.Task[None] | None = None
    listeners: set[Callable[[dict[str, Any]], None]] = field(default_factory=set)
    expiry: CALLBACK_TYPE | None = None  # pending end of an unwatched session
    prior_retained_music: dict[tuple[str, str], dict[str, Any] | None] = field(default_factory=dict)
    last_music: intents.MusicIntent | None = None
    last_music_model: Model | None = None
    last_music_observation: int | None = None

    @property
    def written(self) -> bool:
        return self.first_submission is not None and self.first_submission.attempted

    def note_outside_changes(self, reported: Callable[[FieldKey], object]) -> None:
        self.changed_outside.update(key for key, value in self.settled.items() if reported(key) != value)

    def restorable_snapshot(self) -> intents.Snapshot | None:
        """The original without the settings something else changed: the newer change keeps them."""
        if self.snapshot is None:
            return None
        kept = {key: value for key, value in self.snapshot.settings.items() if key not in self.changed_outside}
        return replace(self.snapshot, settings=kept)

    def begin_write(self, submission: CompiledSubmission) -> None:
        if not self.written:
            self.first_submission = submission
        elif self.first_submission is not None:
            self.first_submission.check(submission.model)
        self.last_music = None
        self.last_music_model = None
        self.last_music_observation = None
        self.confirmed_signature = None


def observed_scene_assignments(state: DeviceState, mode: tuple[str, int | None]) -> object:
    if mode[0] != SCENE_GROUPS_KIND or not state.mode_current or state.field("mode").observed != mode:
        return None
    item = state.fields.get(SCENE_ASSIGNMENTS)
    return item.observed if item is not None and item.confirmed and not item.pending and not item.stale else None


def restores_settings(model: Model, intent: intents.Intent, snapshot: intents.Snapshot | None) -> bool:
    if snapshot is None:
        return False
    if not isinstance(intent, intents.VideoIntent):
        return True
    required: set[str] = set()
    if model.video and model.video.mode_brightness and intent.brightness is not None:
        required.add("video_brightness")
    for setting in intent.settings:
        match setting:
            case intents.WholeRelativeBrightness():
                required.add(Read.WHOLE_RELATIVE_BRIGHTNESS.value)
            case intents.HdrContrast():
                required.add(Read.HDR_CONTRAST.value)
            case intents.WhiteBalance() if (
                model.video and model.video.white_balance is WhiteBalanceScale.DIRECT_POSITION
            ):
                required.add(Read.WHITE_BALANCE.value)
    return required.issubset(snapshot.settings)


class SessionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Recovery:
    def __init__(self, saved: SavedEffects, cache: Document) -> None:
        self.saved = saved
        self.cache = cache

    async def capture(self, session: Session, entry: ConfigEntry, owner: object) -> None:
        coordinator = entry.runtime_data
        if coordinator.device.state.value("power") is not True:
            raise SessionError("preview_target_off", "Live runs only while the light is on")
        if isinstance(owner, Session) and owner is not session:
            raise SessionError("preview_target_unavailable", "another editor owns Live on this light")
        verified = self._verified_custom(entry)
        try:
            session.snapshot = (
                await coordinator.recovery_snapshot(verified_custom=verified)
                if verified is not None
                else await coordinator.recovery_snapshot()
            )
        except DeviceCommandError:
            session.snapshot = None
        session.restore_confirmation = coordinator.effect_confirmation == coordinator.effect_context

    def _verified_custom(self, entry: ConfigEntry) -> intents.Intent | None:
        coordinator = entry.runtime_data
        if coordinator.effect_confirmation != coordinator.effect_context:
            return None
        observed = self.cache.data["devices"].get(entry.entry_id) or {}
        active = observed.get("active_effect") or {}
        if active.get("source_kind") != SourceKind.SAVED_EFFECT or active.get("confidence") != ACTIVATION_MATCH:
            return None
        stored = self.saved.matching_item(active)
        if stored is None:
            return None
        model = coordinator.resolved
        route = content_route(model, stored["content"])
        if route is not None and route.destination_range is not None:
            return None
        try:
            compiled = compile_content(model, stored["content"], observed.get("diy_code"))
        except EffectError, ValueError:
            return None
        state = coordinator.device.state
        if (
            compiled.diy_code != observed.get("diy_code")
            or compiled.signature != active.get("observable_signature")
            or state.value("mode") != compiled.mode
            or (
                compiled.scene_assignments
                and compiled.signature
                not in reported_signatures(
                    model, compiled.mode, scene_assignments=observed_scene_assignments(state, compiled.mode)
                )
            )
        ):
            return None
        return compiled.intent

    @staticmethod
    def can_restore(session: Session, entry: ConfigEntry) -> bool:
        coordinator = entry.runtime_data
        device = coordinator.device
        return (
            session.written
            and session.snapshot is not None
            and session.first_submission is not None
            and session.first_submission.model == coordinator.resolved
            and device.commands.owner is session
            and device.state.value("power") is True
            and session.appearance_revision == device.state.appearance_revision
        )
