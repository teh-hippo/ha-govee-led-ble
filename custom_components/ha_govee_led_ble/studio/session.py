"""Live preview session state."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from homeassistant.core import CALLBACK_TYPE

from ..effects.content import SCENE_GROUPS_KIND
from ..models.product import Resolved
from ..runtime import intents
from ..runtime.commands import CompiledSubmission
from ..runtime.state import DeviceState
from ..runtime.status import SCENE_ASSIGNMENTS


@dataclass
class Session:
    """A Live preview owned by one WebSocket connection."""

    id: str
    owner: object
    entry_id: str | None = None
    first_submission: CompiledSubmission | None = None
    latest_submission: CompiledSubmission | None = None
    confirmed_signature: str | None = None
    sequence: int = 0
    revision: int = 0
    status: dict[str, Any] | None = None
    scene_id: int | None = None
    effect_id: int | None = None
    closed: bool = False  # released or superseded: queued work that has not started never runs
    stopped_through: int = 0
    appearance_revision: int | None = None
    task: asyncio.Task[None] | None = None
    listeners: set[Callable[[dict[str, Any]], None]] = field(default_factory=set)
    expiry: CALLBACK_TYPE | None = None  # pending end of an unwatched session
    last_music: intents.MusicIntent | None = None
    last_music_model: Resolved | None = None
    last_music_observation: int | None = None

    @property
    def written(self) -> bool:
        return self.first_submission is not None and self.first_submission.attempted

    def check_target(self, entry_id: str) -> None:
        if self.entry_id not in (None, entry_id):
            raise SessionError("preview_target_unavailable", "a Live session drives one light")

    def can_preview(self, owner: object, state: DeviceState) -> bool:
        if self.written:
            return owner is self and self.appearance_revision == state.appearance_revision
        if state.value("power") is not True:
            raise SessionError("preview_target_off", "Live runs only while the light is on")
        if isinstance(owner, Session) and owner is not self:
            raise SessionError("preview_target_unavailable", "another editor owns Live on this light")
        return True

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


class SessionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
