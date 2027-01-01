"""Serialise device commands, confirm writes and recover state after reconnecting."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable, Hashable, Iterable, Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, replace
from functools import partial

from bleak.exc import BleakError
from kaitaistruct import KaitaiStructError

from ..models.actions import Action
from ..models.appearance import AppearanceEdit, PlayLook, SettingEdit, SourceEdit
from ..models.lamp_presets import LampPreset, PresetEdit
from ..models.product import Product, Resolved
from ..models.status import EVERY_SECTION, REREAD_EVERYTHING, SCHEMA_READS
from ..models.video import Video
from ..models.vocab import (
    ACK,
    Clock,
    ConnectRead,
    Evidence,
    Read,
    ReadName,
    Register,
    Start,
    part_mask_bits,
)
from ..protocol.frame import guard
from ..protocol.transport import (
    BulkAssembly,
)
from . import intents, operations, policy, refusals, status
from .exchange import (
    MAX_CONSECUTIVE_MISSES,
    CalibrationUncertainError,
    DeviceCommandError,
    Exchange,
    LampOffError,
    RejectedError,
    UnansweredError,
)
from .identity import Identity
from .intents import Intent, Query
from .link import Link
from .state import REMOTE_WAITING, DeviceState, MusicSelection
from .status import Ack, FieldKey, Reply, ReplyKey
from .trace import exception_outcome

__all__ = [
    "MAX_CONSECUTIVE_MISSES",
    "CalibrationUncertainError",
    "Commands",
    "CompiledSubmission",
    "DeviceCommandError",
    "LampOffError",
    "RejectedError",
    "UnansweredError",
]

_LOGGER = logging.getLogger(__name__)
_CONFIRMATION_ATTEMPTS = 2


@dataclass(frozen=True)
class ExtraSections:
    """A section page that held more than the lamp's folder states, and how the pages are read since."""

    versions: str
    expected: int
    reading: int
    message: str


def _video_shown(fields: Mapping[FieldKey, object]) -> bool:
    mode = fields.get("mode")
    return isinstance(mode, tuple) and mode[0] == "video"


def _shown_video(video: Video, fields: Mapping[FieldKey, object]) -> object | None:
    mode = fields["mode"]
    assert isinstance(mode, tuple) and video.fresh
    if mode[1] not in {each.source for each in video.modes}:
        return None
    named = {str(key).removeprefix("video_"): value for key, value in fields.items()}
    return video.fresh.read(mode[1], named)


class _PollYieldError(Exception):
    """A queued request takes the next turn on the open link."""


@dataclass
class CompiledSubmission:
    """Bind precompiled content to its model and distinguish skipped from unconfirmed writes."""

    model: Resolved
    attempted: bool = False

    def check(self, current: Resolved) -> None:
        if self.model != current:
            raise ValueError("effect identity changed; retry")


APPEARANCE_EDITS = "appearance_edits"  # orders saved copies of an appearance the lamp cannot report


class Commands:
    """One operation at a time per device. The first request starts at once; queued requests for the
    same control are skipped when a newer one arrives before their turn, so the latest wins."""

    def __init__(self, model: Product, link: Link, identity: Identity, state: DeviceState, bulk: BulkAssembly) -> None:
        self.model, self.link, self.identity, self.state = model, link, identity, state
        self._exchange = Exchange(link, identity, bulk)
        self._lock = asyncio.Lock()
        self._latest: dict[Hashable, int] = {}
        self._recalled: dict[FieldKey, int] = {}
        self._last_video: tuple[tuple[object, ...], object | None] | None = None  # what fresh video last showed
        self._recovery: asyncio.Task[None] | None = None
        self._next_state_poll = self._next_segment_poll = 0.0
        self._full_refresh_requested = False
        self._power_refresh_requested = False
        self._output_reply: Reply | None = None
        self._session_sections: int | None = None
        self.extra_sections: ExtraSections | None = None
        self._previous_total: int | None = None
        self._after_connect_link: int | None = None
        # Who made the last state-changing request, sent or not; reads never change it. None: Home Assistant.
        self.owner: object = None
        self.saved: intents.Saved = intents.unsaved

    def observe(self, event: Ack | Reply) -> bool:
        if isinstance(event, Reply) and event.key == (status.REPORT, Read.REMOTE_PAIRING):
            self.end_remote_wait()
        if isinstance(event, Reply) and event.fields:
            for setting in self.identity.current.own.settings.values():
                if setting.recall and type(value := event.fields.get(setting.recall.field)) is int:
                    self._recalled[setting.recall.field] = value
            video = self.identity.current.video
            if video and video.fresh and _video_shown(event.fields):
                self._last_video = (self.identity.video_observation_key(), _shown_video(video, event.fields))
        return self._exchange.observe(event)

    def reset(self) -> None:
        """The subscription ended: complete every pending wait without a reply."""
        self._exchange.reset()
        self._finish_outputs(success=False)
        self._session_sections = None
        self.end_remote_wait()

    @property
    def read_sections(self) -> int | None:
        """How many sections to read, where the light count reply says so."""
        if (sections := self.model.connection.sections_to_read) == EVERY_SECTION:
            return None
        if self._output_reply:
            return self._output_reply.read_sections or sections.otherwise
        return sections.otherwise if self._session_sections is None else self._session_sections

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
        """Run an intent for its owner, who now owns the light's appearance unless it is a read; whether the lamp
        confirmed every value it asked for."""
        trace = self.link.trace
        token = trace.begin(self.link.generation, type(intent).__name__)
        try:
            confirmed = await self._submit(intent, owner, when, still_current, selector_when, submission)
        except BaseException as err:
            outcome = (
                "rejected"
                if isinstance(err, RejectedError)
                else "unconfirmed"
                if isinstance(err, UnansweredError)
                else exception_outcome(err)
            )
            trace.end(token, self.link.generation, outcome, err)
            raise
        trace.end(token, self.link.generation, "success" if confirmed else "unconfirmed")
        return confirmed

    async def _submit(
        self,
        intent: Intent,
        owner: object,
        when: Callable[[], bool] | None,
        still_current: Callable[[], bool] | None,
        selector_when: Callable[[], bool] | None,
        submission: CompiledSubmission | None,
    ) -> bool:
        if not isinstance(intent, Query) and owner is None:
            self.owner = None
        video = self.identity.current.video
        if isinstance(intent, intents.VideoIntent) and video is not None and video.fresh:
            return await self._submit_fresh_video(intent, owner, when, still_current, submission)
        mode, m = self.state.value("mode"), self.identity.current
        asked, intent = intent, intents.complete(intent, self.state.reported, self.saved, model=m)
        steps = [] if (deferred := policy.build_under_lock(m, intent)) else self._built(m, intent)
        values = operations.expected_state(m, intent, steps)
        key = operations.control(m, asked)
        token = self._latest[key] = self.state.next_generation()
        generations = {} if deferred or intents.recall(m, intent) else self._request(m, values, token)
        attempts = None
        try:
            async with self._lock:
                if self._latest.get(key) == token and (when is None or when()):
                    if not isinstance(intent, Query):
                        await self._claim(owner)
                    try:
                        self.link.trace.stage("session")
                        async with self._session() as new:
                            attempts = self._exchange.mutation_attempts
                            await self._command_identity(new, intent)
                            await self._check_scene_layout(m, intent)
                            await self._read_mode_first(m, asked)
                            if still_current is not None and not still_current():
                                return self._skip(generations)
                            m, deferred, choice = self._ready_model(m, intent, deferred, submission)
                            intent, deferred = self._refill(m, asked, intent, deferred)
                            intent, steps = self._ready_steps(m, intent, steps, new, deferred, selector_when)
                            fresh = operations.expected_state(m, intent, steps) if deferred or new else values
                            if deferred or fresh != values or intents.recall(m, intent):
                                values, generations = fresh, self._request(m, fresh, token, intent, generations)
                            try:
                                ok = await self._execute(m, intent, steps, generations, values, choice)
                            finally:
                                self._mark_attempted(submission, attempts)
                            await self._after_write(intent, mode, ok)
                        return self._outcome(ok, attempts)
                    except BaseException as err:
                        await self._failed_submission(intent, attempts, generations, err)
                        raise
                else:
                    self.state.withdraw(generations)
        except asyncio.CancelledError:
            if attempts is None:
                self.state.withdraw(generations)
            raise
        finally:
            self.state.finish(generations)
            self._forget(key, token)
        return False

    def _skip(self, generations: dict[FieldKey, int]) -> bool:
        self.state.withdraw(generations)
        return False

    def _outcome(self, ok: bool, attempts: int) -> bool:
        if not ok and attempts != self._exchange.mutation_attempts:
            self._full_refresh_requested = True  # the lamp may have applied it: read everything at the next poll
        return ok

    def _mark_attempted(self, submission: CompiledSubmission | None, attempts: int) -> None:
        if submission is not None:
            submission.attempted = attempts != self._exchange.mutation_attempts

    def _forget(self, key: Hashable, token: int) -> None:
        if self._latest.get(key) == token:
            del self._latest[key]

    async def _failed_submission(
        self, intent: Intent, attempts: int | None, generations: dict[FieldKey, int], error: BaseException
    ) -> None:
        configured = (isinstance(intent, intents.RunAction) and self._recounts(intent)) or (
            isinstance(intent, intents.SetRegister) and intent.register == Register.CONFIGURED_STRINGS
        )
        if configured or attempts in (None, self._exchange.mutation_attempts):
            self.state.withdraw(generations)
        else:
            self._full_refresh_requested = True  # the lamp may have applied it: read everything at the next poll
        if isinstance(intent, intents.MusicIntent) and isinstance(error, RejectedError):
            self.state.sent_music_pick = None
        if attempts is not None and (
            configured
            or (
                attempts != self._exchange.mutation_attempts
                and isinstance(error, asyncio.CancelledError)
                and isinstance(intent, intents.SetLightCount)
            )
        ):
            await self.link.release()  # the next geometry-dependent write must reread the count

    def _recounts(self, intent: intents.RunAction) -> bool:
        return (action := self.identity.current.action(intent.name)) is not None and action.recounts

    def _request(
        self,
        m: Resolved,
        values: Mapping[FieldKey, object],
        token: int,
        intent: Intent | None = None,
        replacing: Mapping[FieldKey, int] | None = None,
    ) -> dict[FieldKey, int]:
        if replacing:
            self.state.withdraw(replacing)
        guarded: set[FieldKey] = set(values) if intent and intents.recall(m, intent) else set()
        if m.commands.writers.part_mask or m.status.part_status.replies:
            guarded.update(key for key in values if isinstance(key, tuple) and key[0] == "part")
        return self.state.request(values, guarded=guarded or None, generation=token)

    def allow(self, *changes: Intent) -> None:
        """Raise for a change the lamp's present state refuses."""
        refusals.allow(self.identity.current, changes, self.state.value)

    def check(self, intent: Intent) -> None:
        """Build an intent as `submit` would, sending nothing: raises what it would refuse."""
        m = self.identity.current
        if isinstance(intent, intents.VideoIntent) and m.video is not None and m.video.fresh:
            self._beside_video(m, intent)
            return
        self._built(m, intents.complete(intent, self.state.reported, self.saved, model=m))

    def _beside_video(
        self, m: Resolved, intent: intents.VideoIntent
    ) -> tuple[list[operations.Operation], dict[FieldKey, object]]:
        steps = [
            item
            for setting in intents.check_video(m, intent)
            for item in self._built(m, intents.complete(setting, self.state.reported, self.saved, model=m))
        ]
        return steps, {key: value for op in steps for key, value in operations.requested_fields(m, op.intent).items()}

    async def _claim(self, owner: object) -> None:
        """Take the lamp for `owner`'s change, which ends any wait for a remote first."""
        self.owner = owner
        await self.leave_remote_pairing()

    async def _read_fresh_video(
        self, intent: intents.VideoIntent, submission: CompiledSubmission | None
    ) -> object | None:
        """The settings this edit may repeat; None when it must bring them all."""
        fields = await self.read([Query(Read.COLOUR_MODE)], once=True)
        m = self.identity.current
        fresh = intents.fresh_video(m)
        if _video_shown(fields):
            assert m.video is not None
            return _shown_video(m.video, fields)
        match fields.get("mode"):
            case ("static" | Start.SCENE | Start.DIY | "music", _):
                key, last = self._last_video or (None, None)
                return fresh.enter(
                    intents.video_source(m, intent.mode),
                    last,
                    same_lamp=key == self.identity.video_observation_key(),
                    draft=submission is not None,
                )
        raise ValueError("video needs a fresh complete video reply or a recognised non-video mode")

    async def _confirm_fresh_video(self, values: Mapping[FieldKey, object]) -> bool:
        fresh = await self.read([Query(Read.COLOUR_MODE)], once=True)
        return all(fresh.get(key) == value for key, value in values.items())

    def _rebuild_beside_video(
        self, m: Resolved, steps: list[operations.Operation], values: Mapping[FieldKey, object]
    ) -> list[operations.Operation]:
        rebuilt = self._build_steps(m, (op.intent for op in steps))
        if values != {key: value for op in rebuilt for key, value in operations.requested_fields(m, op.intent).items()}:
            raise ValueError("video setting identity changed while connecting; retry")
        return rebuilt

    async def _fresh_video_model(self, submission: CompiledSubmission | None) -> tuple[Resolved, int]:
        await self._read_identity()
        if self.identity.missing:
            raise ValueError("video identity is incomplete")
        m = self.identity.current
        if submission is not None:
            submission.check(m)
        return m, self.identity.choice_generation

    async def _submit_fresh_video(
        self,
        intent: intents.VideoIntent,
        owner: object,
        when: Callable[[], bool] | None,
        still_current: Callable[[], bool] | None,
        submission: CompiledSubmission | None,
    ) -> bool:
        m = self.identity.current
        requested_mode = intents.leaves(m, intent)
        if requested_mode is None:
            raise ValueError("video mode is not available")
        extra_steps, extra_values = self._beside_video(m, intent)
        token = self.state.next_generation()
        generations = self.state.request({"mode": requested_mode, **extra_values}, generation=token)
        attempted = False
        extras_started = False
        succeeded = False
        key = operations.fresh_video_control(intent)
        self._latest[key] = token
        try:
            async with self._lock:
                if self._latest.get(key) != token or (when is not None and not when()):
                    return False
                await self._claim(owner)
                async with self._session():
                    m, choice = await self._fresh_video_model(submission)
                    current = await self._read_fresh_video(intent, submission)
                    frames, shown = intents.edit_video(m, intent, current)
                    values: dict[FieldKey, object] = {"mode": requested_mode, **shown}
                    extra_steps = self._rebuild_beside_video(m, extra_steps, extra_values)
                    guard = when if still_current is None else still_current
                    if self._latest.get(key) != token or (guard is not None and not guard()):
                        return False
                    generations.update(
                        self.state.request(
                            {key: value for key, value in values.items() if key != "mode"}, generation=token
                        )
                    )
                    self.state.guard({key: generations[key] for key in values})
                    self.state.revise_appearance(values)
                    attempted = True
                    if submission is not None:
                        submission.attempted = True
                    with self._exchange.choosing(choice):
                        events = await self._exchange.send(frames, m.pacing.reply, upload=None)
                    if any(isinstance(event, Ack) and not event.ok for event in events):
                        self.state.withdraw(generations)
                        raise RejectedError(f"{m.sku} refused video")
                    if not await self._confirm_fresh_video(values):
                        return False
                    self.state.confirm({key: generations[key] for key in values})
                    extras_started = True
                    extra_generations = {key: generations[key] for key in extra_values}
                    succeeded = await self._execute(m, intent, extra_steps, extra_generations, extra_values, choice)
                    return succeeded
        finally:
            if attempted and not succeeded:
                self._full_refresh_requested = True  # the lamp may have applied it
            if not attempted:
                self.state.withdraw(generations)
            elif not extras_started:
                self.state.withdraw({key: generations[key] for key in extra_values})
            self.state.finish(generations)
            self._forget(key, token)

    def _ready_model(
        self, m: Resolved, intent: Intent, deferred: bool, submission: CompiledSubmission | None
    ) -> tuple[Resolved, bool, int]:
        """The rules to build with, whether the steps must be rebuilt, and the choice of rules they belong to."""
        current = self.identity.current
        if (
            isinstance(
                intent, intents.SegmentColour | intents.SegmentColourTemp | intents.SegmentBrightness | intents.PutBack
            )
            and not current.segments
        ):
            raise ValueError("installed lights do not form a complete section")
        if submission is not None:
            submission.check(current)
        return current, deferred or current != m, self.identity.choice_generation

    async def _read_mode_first(self, m: Resolved, asked: Intent) -> None:
        """A music pick asks what the lamp plays, if this link has not said yet."""
        if isinstance(asked, intents.MusicIntent) and not self.state.mode_read and Read.COLOUR_MODE in m.reads:
            await self.read(self._queries(m, Read.COLOUR_MODE), once=True)

    def _refill(self, m: Resolved, asked: Intent, intent: Intent, deferred: bool) -> tuple[Intent, bool]:
        """Fill a music pick's open choices again: a pick sent while this one waited may have changed them."""
        if not isinstance(asked, intents.MusicIntent):
            return intent, deferred
        filled = intents.complete(asked, self.state.reported, self.saved, model=m)
        return filled, deferred or filled != intent

    def _ready_steps(
        self,
        m: Resolved,
        intent: Intent,
        steps: list[operations.Operation],
        new: bool,
        deferred: bool,
        selector_when: Callable[[], bool] | None,
    ) -> tuple[Intent, list[operations.Operation]]:
        if (new or deferred) and isinstance(intent, intents.VideoIntent) and m.video is not None and m.video.fresh:
            raise ValueError("video identity changed while connecting; retry")
        if (
            isinstance(intent, intents.MusicIntent)
            and intent.sensitivity_only
            and (new or selector_when is None or not selector_when())
        ):
            intent = replace(intent, sensitivity_only=False)
            deferred = True
        if deferred:
            steps = self._built(m, intent)
        elif new:
            steps = self._build_steps(m, [op.intent for op in steps])
        return intent, steps

    def _built(self, m: Resolved, intent: Intent) -> list[operations.Operation]:
        self._check_source(m, intent)
        return self._build_steps(m, intents.steps(m, intent))

    def _check_source(self, m: Resolved, intent: Intent) -> None:
        refuses = m.status.part_status.refuses
        if not isinstance(intent, intents.PartPower) or refuses is None:
            return
        # Pending requests overlay the target, so count the lamp's flags instead.
        flags = [self.state.field(("part", part.enable)).observed for part in m.parts]
        if None not in flags and (reason := refuses([bool(flag) for flag in flags], intent.on)):
            raise ValueError(reason)

    def _build_steps(self, m: Resolved, every: Iterable[Intent]) -> list[operations.Operation]:
        built: list[operations.Operation] = []
        for requested in every:
            step = requested
            if isinstance(step, intents.MusicIntent) and isinstance(
                retained := self.state.reported("music_retained"), int
            ):
                step = replace(step, retained=retained)
            if isinstance(step, SourceEdit | SettingEdit | PlayLook):
                if m.appearance is None:
                    raise ValueError("independent edits require a stored appearance")
                built.append(operations.Operation(step, upload=None, confirm_start=False))
            elif isinstance(step, intents.SetRegister) and (setting := m.setting(step.register)) and setting.prepare:
                intents.check_register(m, step)
                built.append(operations.Operation(step, upload=None, confirm_start=False))
            elif isinstance(step, intents.PartPower) and m.commands.writers.part_mask is not None:
                part_mask_bits(m.parts)
                if Read.PARTS not in m.reads or Read.PARTS in m.status.bulk:
                    raise ValueError("combined part writes need a standalone part read")
                bit = 1 << intents.lamp_part(m, step.key).enable
                intents.frames(m, intents.PartPower(step.key, step.on, bit if step.on else 0))
                built.append(operations.Operation(step, upload=None, confirm_start=False))
            else:
                built.append(operations.Operation.from_frames(m, step, intents.frames(m, step, defer_edges=True)))
        return built

    async def _preset_inventory(self) -> tuple[LampPreset, ...]:
        model = self.identity.current
        replies: tuple[object, ...] = ()
        presets = model.device_presets
        assert presets is not None
        while query := presets.request(replies):
            (event,) = await self._exchange.send(
                guard(model.schema, [query], model.transfers), model.pacing.read, upload=None
            )
            if not isinstance(event, Reply) or Read.LAMP_PRESETS.value not in event.fields:
                raise UnansweredError("No complete lamp preset inventory")
            replies = (*replies, event.fields[Read.LAMP_PRESETS.value])
        try:
            records = presets.decode(model.schema, replies)
        except (KaitaiStructError, EOFError, ValueError) as err:
            raise UnansweredError("No complete lamp preset inventory") from err
        return records

    async def lamp_presets(self, edit: PresetEdit | None = None) -> list[Mapping[str, object]]:
        """Read the current order under the command lock, never from restored state."""
        if not self.identity.current.device_presets:
            raise ValueError("The lamp does not expose presets")
        async with self._lock, self._session() as new:
            if new:
                await self._read_identity()
            presets = self.identity.current.device_presets
            if not presets or self.identity.missing:
                raise ValueError("Lamp preset inventory unavailable")
            records = await self._preset_inventory()
            if edit is not None:
                await self.leave_remote_pairing()
                model = self.identity.current
                choice = self.identity.choice_generation
                expected, frames = edit.prepare(
                    presets,
                    records,
                    model.commands.whites,
                    model.static_colour.swatches if model.static_colour else None,
                    model.segments,
                    lambda key: intents.preset_scene(model, key, self.saved(intents.Scene(key))),
                )
                if frames:
                    with self._exchange.choosing(choice):
                        events = await self._exchange.send(
                            guard(model.schema, frames, model.transfers),
                            model.pacing.reply,
                            ack_each=True,
                            upload=presets.upload,
                        )
                    if not isinstance(events[-1], Ack) or not events[-1].ok:
                        raise UnansweredError("Lamp preset change not acknowledged")
                    records = await self._preset_inventory()
                    if [item.description for item in records] != [item.description for item in expected]:
                        raise UnansweredError("Lamp preset order not confirmed")
            return [item.description for item in records]

    async def refresh(self, *, give_way: bool = True) -> None:
        """The routine poll. A new connection reads everything, identity first, as the reference does: a firmware
        update reboots the lamp, which ends the link. An open one reads what is due, and everything once power changed
        outside the integration. Queued requests go ahead of the state reads unless the caller needs all of them."""
        _ = self.identity.current
        async with self._lock:
            if await self.link.connect() or self.identity.missing:
                await self._read_identity()
                if not await self._recover_unless_queued(bulk_read=True, poll=give_way):
                    self._schedule_recovery()
                    return
            else:
                try:
                    due = (
                        self._full_refresh_requested
                        or self._power_refresh_requested
                        or await self._rereads(poll=give_way)
                    )
                except _PollYieldError:
                    self._record_yield()
                    return
                if due and not await self._recover_unless_queued(poll=give_way):
                    return
        self.state.settle()

    async def _recover_unless_queued(self, *, bulk_read: bool = False, poll: bool) -> bool:
        """Read the state; False where a queued request cut the reads short, so they are still due."""
        complete = False
        try:
            await self._recover_state(bulk_read=bulk_read, poll=poll)
            complete = not self.identity.missing
        except _PollYieldError:
            self._full_refresh_requested = True
            self._record_yield()
            return False
        finally:
            self._finish_outputs(success=complete)
        return True

    def _finish_outputs(self, *, success: bool, calibration: bool = False) -> None:
        if not self._output_reply:
            return
        counted = self._output_reply.fields.get(Read.PHYSICAL_IC_COUNT.value)
        if success:
            self._session_sections = None if calibration else self.read_sections
        if not success or (not counted and self._previous_total is not None):
            self.identity.physical_ic_count = self._previous_total
        self._output_reply = None

    def _record_yield(self) -> None:
        self.link.trace.record(self.link.generation, "poll_yielded", reason="request_queued")

    async def _recover_state(self, *, bulk_read: bool = False, poll: bool = False) -> None:
        """Read the model's connect state in order after identity is known."""
        self.link.trace.stage("state_recovery")
        if self.identity.missing:
            self._full_refresh_requested = True
            return
        power_only = self._power_refresh_requested and not (bulk_read or self._full_refresh_requested)
        self._power_refresh_requested = False
        self._full_refresh_requested = False
        m = self.identity.current
        refresh = m.status.power_refresh
        if power_only and refresh != REREAD_EVERYTHING:
            pages = operations.segment_pages(m, range(1, m.segments + 1))
            queries = [
                Query(read, group, standalone=True)
                for read in refresh(self.state.field("power").observed is True)
                for group in (pages if read == Read.SEGMENTS else (0,))
            ]
            if queries:
                await self.read(queries, poll=poll, settle=True)
            return
        if self.identity.current.scene_groups_enabled:
            await self._read_scene_layout(poll=poll)
        for setting in m.product.connection.fresh_only:
            self.state.field(setting).stale = True
        fresh: dict[FieldKey, object] = {}
        if self.identity.current.status.bulk_connect and not bulk_read:
            fresh = await self.read([Query(Read.BULK_STATUS)], poll=poll)
        done: set[ReadName] = set()
        while (step := self._next_state_read(done)) is not None:
            done.add(step.read)
            fresh |= await self.read(self._queries(self.identity.current, step.read), poll=poll, settle=True)
        if self.identity.missing:
            self._full_refresh_requested = True
            return
        m = self.identity.current
        await self._recover_settings(m, done, fresh, poll=poll)
        await self._after_connect(m)
        now = time.monotonic()
        self._next_state_poll = now + m.pacing.state_poll
        self._next_segment_poll = now + m.pacing.segment_poll

    async def _recover_settings(
        self, m: Resolved, done: set[ReadName], fresh: dict[FieldKey, object], *, poll: bool
    ) -> None:
        """Settings change only by command: read them on a new link, and after power changed outside the integration."""
        combined = any(intents.combined_query(m, read) for read in done)
        mode = fresh.get("mode")
        unanswered: list[ReadName] = []
        for step in m.recovery_settings:
            read = step.read
            if (
                (m.status.bulk_connect and read in m.status.bulk_connect)
                or (combined and m.status.bulk_partial and read in m.bulk_domains)
                or (read == Read.GRADUAL and read in m.status.bulk and read in fresh)
                or (step.only_in is not None and not (isinstance(mode, tuple) and mode[0] == step.only_in))
            ):
                continue
            if not await self.read([Query(read)], poll=poll):
                unanswered.append(read)
        for read in unanswered:
            # The link stays up, so no reconnect will ask again: ask once more now.
            await self.read([Query(read)], poll=poll)

    async def _after_connect(self, m: Resolved) -> None:
        if not (frames := m.product.connection.after_connect) or self._after_connect_link == self.link.generation:
            return
        self._after_connect_link = self.link.generation
        await self._exchange.send(list(frames), m.pacing.reply, upload=None)

    async def _command_identity(self, new: bool, intent: Intent) -> None:
        if new:
            await self._read_identity()
        if (
            Read.PHYSICAL_IC_COUNT in self.model.connection.bulk_connect
            and self.identity.physical_ic_count is None
            and (policy.build_under_lock(self.identity.current, intent) or isinstance(intent, intents.Uploaded))
        ):
            await self.read([Query(Read.BULK_STATUS)], identity=True)
            if self.identity.physical_ic_count is None:
                raise UnansweredError("installed light count is unavailable")

    async def _read_identity(self) -> None:
        """The connect reads that say who the lamp is, in their order."""
        self.link.trace.stage("identity")
        identity = self.identity
        previous = identity.wifi_firmware, identity.wifi_hardware
        identity.wifi_firmware = identity.wifi_hardware = None
        complete = False
        try:
            for step in identity.identity_reads:
                if step.unless_known and getattr(identity, step.read) is not None:
                    continue
                queries = (
                    [Query(step.read)] if step.read in SCHEMA_READS else self._queries(identity.current, step.read)
                )
                if step.reply_interval is None:
                    await self.read(queries, once=step.optional)
                    if interval := self.identity.model.pacing.identity_interval:
                        await asyncio.sleep(interval)
                else:
                    for query in queries:
                        (frame,) = self._query_frames(query)
                        await self._exchange.wait_for_identity_reply(query.read, frame, step.reply_interval)
            # After the single reads, so it is asked for as many sections as the lamp says it has.
            if self.identity.model.connection.bulk_connect:
                counted = identity.count_replies
                await self.read([Query(Read.BULK_STATUS)], identity=True)
                if Read.PHYSICAL_IC_COUNT in self.model.connection.bulk_connect and identity.count_replies == counted:
                    identity.physical_ic_count = None
            complete = True
        except asyncio.CancelledError:
            await self.link.release()
            raise
        finally:
            if not complete:  # a read that dies keeps the last known identity; the next link asks again
                identity.wifi_firmware = identity.wifi_firmware or previous[0]
                identity.wifi_hardware = identity.wifi_hardware or previous[1]

    def _next_state_read(self, done: set[ReadName]) -> ConnectRead | None:
        return next(
            (
                step
                for step in self.identity.current.status.connect
                if step.read not in done and step.read != Read.SCENE_GROUPS
            ),
            None,
        )

    def _clear_scene_layout(self) -> None:
        self.identity.scene_groups = ()
        self.state.fields.pop(Read.SCENE_GROUPS.value, None)

    async def _read_scene_layout(self, *, poll: bool = False) -> bool:
        fresh = await self.read([Query(Read.SCENE_GROUPS)], once=True, poll=poll)
        if Read.SCENE_GROUPS.value not in fresh:
            self._clear_scene_layout()
            return False
        return True

    async def _check_scene_layout(self, planned: Resolved, intent: Intent) -> None:
        if not policy.uses_scene_groups(intent):
            return
        if not self.identity.current.scene_groups_enabled:
            raise ValueError("this identity does not support scene groups")
        if not await self._read_scene_layout():
            raise ValueError("scene groups require a fresh layout")
        if planned.scene_groups and self.identity.current.scene_groups != planned.scene_groups:
            raise ValueError("scene group layout changed; compile again")

    def power_changed_outside(self) -> None:
        """Schedule the model's external power recovery at the next poll."""
        refresh = self.identity.current.status.power_refresh
        self._power_refresh_requested = refresh == REREAD_EVERYTHING or bool(
            refresh(self.state.field("power").observed is True)
        )

    def _due(self) -> list[Query]:
        """What the model polls whose clock has come round: power on every poll by default; brightness and mode, then
        the segment pages, when their clocks do."""
        m = self.identity.current
        now, pacing = time.monotonic(), m.pacing
        due = {Clock.EVERY_POLL}
        if now >= self._next_state_poll:
            self._next_state_poll = now + pacing.state_poll
            due.add(Clock.STATE)
        if now >= self._next_segment_poll:
            self._next_segment_poll = now + pacing.segment_poll
            due.add(Clock.SEGMENTS)
        return [query for step in m.status.polled if step.clock in due for query in self._queries(m, step.read)]

    def _query_frames(self, query: Query) -> list[bytes]:
        if query.read in SCHEMA_READS:
            return [intents.schema_query(self.model.schema, query.read)]
        return intents.frames(self.identity.current, query)

    def _queries(self, m: Resolved, read: ReadName) -> list[Query]:
        if read == Read.SEGMENTS and Read.SEGMENTS not in m.status.bulk:
            count = self.read_sections or m.segments
            return [Query(Read.SEGMENTS, group) for group in operations.segment_pages(m, range(1, count + 1))]
        return [Query(read)]

    async def _rereads(self, *, poll: bool) -> bool:
        """Read the queries; whether they show an event after which the model reads everything again: power other
        than last observed."""
        before = self.state.field("power").observed
        deadlines = self._next_state_poll, self._next_segment_poll
        try:
            fresh = await self.read(self._due(), poll=poll, settle=True)
        except _PollYieldError:
            self._next_state_poll, self._next_segment_poll = deadlines
            if self._power_changed(before, self.state.field("power").observed):
                self.power_changed_outside()
            raise
        if self._power_changed(before, fresh.get("power")):
            self.power_changed_outside()
        return self._power_refresh_requested

    @staticmethod
    def _power_changed(before: object, after: object) -> bool:
        """Whether fresh replies show power changed outside the integration, where the model reads everything again."""
        return before is not None and after is not None and after != before

    def cancel(self) -> None:
        if self._recovery is not None:
            self._recovery.cancel()

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[bool]:
        """A new link recovers state after the command, outside the caller, so the service call returns once the
        command lands; the caller reads identity first."""
        new = await self.link.connect()
        try:
            yield new
        finally:
            if new:  # even after a failure: the link stays up, so no reconnect will read the state
                self._schedule_recovery()

    def _schedule_recovery(self) -> None:
        if self._recovery is None or self._recovery.done():
            # Let queued commands take the lock before recovery.
            self._recovery = self.link.hass.async_create_task(
                self._recover_after(), "govee state recovery", eager_start=False
            )

    async def _recover_after(self) -> None:
        """Queued behind the lock, so waiting commands go first, again after each that cuts the reads short; a link
        closed meanwhile is not reopened for it."""
        try:
            while True:
                async with self._lock:
                    if not self.link.connected:
                        return  # Reconnecting will refresh state.
                    if await self._recover_unless_queued(bulk_read=True, poll=True):
                        return
                # A request cancelled as the reads woke is still queued: let it leave, or this loop never suspends.
                await asyncio.sleep(0)
        except (BleakError, TimeoutError) as err:
            self.link.trace.failure(self.link.generation, "state_recovery_failed", exception_outcome(err), err)

    async def _execute(
        self,
        m: Resolved,
        intent: Intent,
        steps: list[operations.Operation],
        generations: dict[FieldKey, int],
        values: Mapping[FieldKey, object],
        choice: int,
    ) -> bool:
        """Run the steps built from `m`, sending nothing once the lamp's advertisements choose other rules."""
        with self._exchange.choosing(choice):
            return await self._run_steps(m, intent, steps, generations, values)

    async def _run_steps(
        self,
        m: Resolved,
        intent: Intent,
        steps: list[operations.Operation],
        generations: dict[FieldKey, int],
        values: Mapping[FieldKey, object],
    ) -> bool:
        self._check_source(m, intent)
        self.state.revise_appearance(values)
        covered: set[FieldKey] = set()
        confirmed = True
        try:
            for op in steps:
                step = op.intent
                if isinstance(step, SourceEdit | SettingEdit | PlayLook):
                    await self._edit_appearance(m, step)
                    continue
                # Don't confirm a value that a later step replaces.
                keys = [key for key, value in operations.requested_fields(m, step).items() if values[key] == value]
                owned = {k: generations[k] for k in keys}
                covered.update(keys)
                if isinstance(step, intents.RunAction):
                    await self._run_action(m, step, op)
                    continue
                if isinstance(step, intents.RemotePairing):
                    await self._remote_pairing(m, step, op)
                    continue
                if isinstance(step, intents.SceneGroups | intents.SetSceneGroupLayout) and self.identity.current != m:
                    raise ValueError("scene group layout changed before assignment")
                confirmed = await self._execute_layout_step(m, op, owned, {k: values[k] for k in keys}) and confirmed
        except BaseException:
            self.state.withdraw({k: generations[k] for k in values.keys() - covered})
            raise
        if rest := values.keys() - covered:
            evidence = intents.evidence(m, intent)
            confirmed = (
                await self._confirm(m, evidence, {k: generations[k] for k in rest}, {k: values[k] for k in rest})
                and confirmed
            )
        return confirmed

    async def _execute_layout_step(
        self, m: Resolved, op: operations.Operation, generations: dict[FieldKey, int], values: Mapping[FieldKey, object]
    ) -> bool:
        changes_layout = m.scene_groups_enabled and policy.changes_scene_layout(op.intent)
        if changes_layout:
            self._clear_scene_layout()
        confirmed = False
        try:
            run = self._put_back if isinstance(op.intent, intents.PutBack) else self._execute_step
            confirmed = await run(m, op, generations, values)
        except RejectedError, UnansweredError:
            if isinstance(op.intent, intents.SegmentColour):
                await self._show_kept_sections(m, op.intent, values)
            raise
        finally:
            if isinstance(op.intent, intents.SetSceneGroupLayout) and not confirmed and self.link.connected:
                await self._read_scene_layout()  # what the lamp kept, whether or not it saved
        if changes_layout and self.link.connected:
            await self._read_scene_layout()
        return confirmed

    async def _edit_appearance(self, m: Resolved, intent: AppearanceEdit) -> None:
        appearance = m.appearance
        assert appearance is not None
        kept, required = appearance.remembered, appearance.editable
        queries = [Query(read) for read in appearance.reads]
        fresh = await self.read(queries, once=True)
        current = self.state.reported(Read.APPEARANCE.value)
        if not kept:
            look = Query(Read.APPEARANCE)
            queries.append(look)
            if fresh.get("mode") == appearance.mode or current is None:
                current = (await self.read([look], once=True)).get(Read.APPEARANCE.value)
        if not isinstance(current, bytes) or not required.items() <= fresh.items() or self.identity.current is not m:
            raise UnansweredError("a live appearance is required for editing")
        changed = appearance.edit(current, intent)
        frames = guard(m.schema, appearance.activate(changed), m.transfers)
        if isinstance(intent, PlayLook):
            queries += await self._play_look(m, intent, frames)
        else:
            await self._send_step(m, operations.Operation.from_frames(m, intent, frames), ack_each=True)
        if kept:
            edits = self.state.remembered.get(APPEARANCE_EDITS)
            self.state.remembered.update(appearance.observe(changed))
            self.state.remembered[APPEARANCE_EDITS] = (edits if isinstance(edits, int) else 0) + 1
        observed = await self.read(queries, once=True)
        shown = changed if kept else observed.get(Read.APPEARANCE.value)
        playing = {**required, "mode": appearance.mode}
        if not playing.items() <= observed.items() or shown != changed:
            raise UnansweredError("the lamp did not confirm the edit")

    async def _play_look(self, m: Resolved, intent: PlayLook, frames: list[bytes]) -> list[Query]:
        """Play the stored look after the overall brightness asked for or held, and say what to read besides."""
        appearance = m.appearance
        assert appearance is not None
        asked = self.state.steady_brightness if intent.brightness is None else m.commands.brightness(intent.brightness)
        first = [] if asked is None else guard(m.schema, [m.commands.writers.brightness(asked)], m.transfers)
        op = operations.Operation.from_frames(m, intent, [*first, *frames])
        played = await self._exchange.play(
            list(op.frames), appearance.look_gap, m.pacing.reply, keys=op.keys, upload=op.upload, geometry=m.geometry
        )
        if played.refused:
            raise RejectedError(f"{m.sku} refused part of the look")
        return [Query(Read.BRIGHTNESS)] if first else []

    async def _run_action(self, m: Resolved, intent: intents.RunAction, op: operations.Operation) -> None:
        action = m.action(intent.name)
        assert action is not None
        if action.rearranges:
            self.state.invalidate_appearance()
        queries = [query for read in action.then if read in m.reads for query in self._queries(m, read)]
        done = False
        try:
            if action.completion is None:
                await self._acknowledged(m, action.words, op)
            else:
                await self._finished(m, action, op)
            done = True
        finally:
            if action.rearranges and not done and self.link.connected:
                with suppress(BleakError, TimeoutError):
                    await self.read(queries, once=True)
        await self.read(queries, once=action.rearranges)
        if action.recounts:
            await self._refresh_configured_segments(True)

    async def read_remote(self) -> None:
        """Ask once whether a remote is paired. A closed link is neither waited for nor reopened."""
        if not self.link.connected:
            return
        async with self._lock:
            if self.link.connected:
                await self.read([Query(Read.REMOTE_PAIRING)], once=True)

    async def _remote_pairing(self, m: Resolved, intent: intents.RemotePairing, op: operations.Operation) -> None:
        """Ask the lamp to pair its own remote, or to forget it. The caller waits for the lamp to report the result."""
        remote = m.remote
        assert remote is not None
        if self.state.value(Read.POWER) is not True:
            raise LampOffError(f"{m.sku} must be on for its remote to change")
        self.state.observe({REMOTE_WAITING: intent.pair})
        try:
            await self._acknowledged(m, "pair a remote" if intent.pair else "forget the remote", op)
        except BaseException:
            await self.leave_remote_pairing()  # the lamp may be waiting
            raise

    def end_remote_wait(self) -> bool:
        """Whether the lamp was being waited on about its remote, which it no longer is."""
        if self.state.value(REMOTE_WAITING) is None:
            return False
        self.state.observe({REMOTE_WAITING: None})
        return True

    async def leave_remote_pairing(self) -> None:
        """End a wait nobody completed, and tell the lamp while the link is there, without waiting for an answer."""
        if not self.end_remote_wait() or not self.link.connected:
            return
        with suppress(Exception):  # what the user asked for next still goes out
            remote = self.identity.current.remote
            assert remote is not None
            await self._exchange.write(remote.leave())

    async def _acknowledged(self, m: Resolved, words: str, op: operations.Operation) -> None:
        if op.confirm_start:
            await self._send_step(m, op, ack_each=True)
            return
        (ack,) = await self._exchange.send(list(op.frames), m.pacing.reply, keys=op.keys, upload=op.upload)
        if not isinstance(ack, Ack):
            raise UnansweredError("the change may have happened but was not acknowledged")
        if not ack.ok:
            raise RejectedError(f"the lamp refused to {words}")

    async def _execute_step(
        self,
        m: Resolved,
        op: operations.Operation,
        generations: dict[FieldKey, int],
        values: Mapping[FieldKey, object],
    ) -> bool:
        intent, frames = op.intent, list(op.frames)
        if (
            isinstance(intent, intents.SetRegister)
            and intent.register == Register.CONFIGURED_STRINGS
            and Read.PHYSICAL_IC_COUNT in m.reads
        ):
            return await self._install_strings(m, intent, frames, generations)
        calibrating = isinstance(intent, intents.SetLightCount)
        if combined := (
            (isinstance(intent, intents.PartPower) and m.commands.writers.part_mask is not None)
            or (isinstance(intent, intents.SetRegister) and m.register_read(intent.register) == Read.PARTS)
            or isinstance(intent, intents.SceneGroups | intents.SetSceneGroupLayout)
        ):
            self.state.guard(generations)
        attempts = self._exchange.mutation_attempts
        try:
            frames, expected = await self._prepare_step(m, intent, frames, values)
            if isinstance(intent, intents.EdgeBrightness):
                self.state.complete(generations, expected)
            op = op if tuple(frames) == op.frames else operations.Operation.from_frames(m, intent, frames)
            indexed = m.status.part_status.individual and isinstance(intent, intents.PartPower | intents.Power)
            events = await self._send_step(
                m,
                op,
                ack_each=calibrating or isinstance(intent, intents.SegmentColour),
                before_write=partial(self._start_evidence, m, intent, generations),
                on_ack=(lambda: self._indexed_switch(m, intent, generations, values)) if indexed else None,
            )
        except RejectedError as err:
            # Frame 0 (`start`) refused means calibration mode was never entered.
            if calibrating and self._exchange.mutation_attempts > attempts + 1 and self.link.connected:
                await self._cancel_light_count(m)
            self.state.withdraw(generations)
            raise err
        except UnansweredError:
            if calibrating and self._exchange.mutation_attempts > attempts and self.link.connected:
                await self._cancel_light_count(m)
            if self._exchange.last_command <= attempts or not any(
                self.state.requires_fresh_position(key) for key in generations
            ):
                self.state.withdraw(generations)
            raise
        except BaseException:
            if self._exchange.last_command <= attempts:
                self.state.withdraw(generations)
            if calibrating and self._exchange.mutation_attempts > attempts and self.link.connected:
                await self._cancel_light_count(m)
                self.state.withdraw(generations)
            raise
        acks = [event for event in events if isinstance(event, Ack)]
        if any(not ack.ok for ack in acks):
            self.state.withdraw(generations)
            raise RejectedError(f"{m.sku} refused {type(intent).__name__}")
        if combined:
            self.state.require(generations, expected)
        if acknowledged := bool(acks) and len(acks) == sum(key is not None for key in op.keys):
            self._record_music(intent)  # unacknowledged, only the lamp's reply says what it took
        if acknowledged and not indexed:
            self._delivered(intent, values, expected)
        if (evidence := intents.evidence(m, intent)) == ACK:
            if acknowledged:
                self.state.confirm(generations)
            return acknowledged
        confirmed = await self._confirm(m, evidence, generations, expected)
        if evidence == Read.CONFIGURED_STRINGS:
            await self._refresh_configured_segments(confirmed)
        if calibrating and not confirmed and self.link.connected:
            await self._cancel_light_count(m)
        return confirmed

    async def _put_back(
        self,
        m: Resolved,
        op: operations.Operation,
        generations: dict[FieldKey, int],
        values: Mapping[FieldKey, object],
    ) -> bool:
        """Play a look without waiting between its messages, then read back what it left.  A refusal fails the action
        once the lamp has been read."""
        assert m.put_back is not None
        attempts = self._exchange.mutation_attempts
        self.state.start_evidence(generations)
        try:
            played = await self._exchange.play(
                list(op.frames), m.put_back.gap, m.pacing.reply, keys=op.keys, upload=op.upload, geometry=m.geometry
            )
        except BaseException:
            if self._exchange.mutation_attempts == attempts:
                self.state.withdraw(generations)
            raise
        self.state.forget_levels(values)
        if played.answered and not played.refused:
            self.state.delivered(values)
        confirmed = True
        by_evidence: dict[Evidence | None, list[FieldKey]] = {}
        for key in values:
            by_evidence.setdefault(intents.look_evidence(m, key), []).append(key)
        for evidence, keys in by_evidence.items():
            owned = {key: generations[key] for key in keys}
            if evidence is None or evidence == ACK:
                if played.answered and not played.refused:
                    self.state.confirm(owned)
                else:
                    confirmed = False
            else:
                confirmed = await self._confirm(m, evidence, owned, {key: values[key] for key in keys}) and confirmed
        if played.refused:
            self.state.withdraw(generations)
            raise RejectedError(f"{m.sku} refused part of the look")
        return confirmed

    async def _show_kept_sections(self, m: Resolved, intent: Intent, values: Mapping[FieldKey, object]) -> None:
        """Read what the lamp kept of a paint that stopped part way, as a paint is confirmed, where the link is still
        there."""
        if not self.link.connected:
            return
        with suppress(BleakError, TimeoutError, UnansweredError):
            await self.read(operations.confirmation_queries(m, intents.evidence(m, intent), values), once=True)

    async def _install_strings(
        self,
        model: Resolved,
        intent: intents.SetRegister,
        frames: list[bytes],
        generations: dict[FieldKey, int],
    ) -> bool:
        if (
            self.state.field(intent.register).observed == intent.value
            # A string count worked out from an adjusted light count is a guess, so it is still written.
            and self.state.field(Read.PHYSICAL_IC_COUNT.value).observed == self.identity.physical_ic_count
        ):
            self.state.confirm(generations)
            return True
        (ack,) = await self._exchange.send(frames, model.pacing.reply, upload=None)
        if not isinstance(ack, Ack):
            raise UnansweredError("the lamp did not acknowledge the installation change")
        if not ack.ok:
            raise RejectedError("the lamp refused the installation change")
        strings = model.geometry.configured_strings
        assert strings is not None
        count = intent.value * strings.per_string
        self.identity.update({Read.PHYSICAL_IC_COUNT.value: str(count)})
        self.state.observe({Read.PHYSICAL_IC_COUNT.value: count, intent.register: intent.value})
        self.state.confirm(generations)
        await self._refresh_configured_segments(True)
        return True

    async def _finished(self, model: Resolved, action: Action, op: operations.Operation) -> None:
        key = (status.REPORT, action.name)
        self.link.trace.stage("action_completion")
        async with self._exchange.waiting(key, model.pacing.reply) as completed:
            try:
                (ack,) = await self._exchange.send(list(op.frames), model.pacing.reply, upload=op.upload)
                if isinstance(ack, Ack) and not ack.ok:
                    completed.set_result(None)  # a refused action owes no completion
                    raise RejectedError(f"the lamp refused to {action.words}")
                assert action.completion is not None
                async with asyncio.timeout(action.completion.within):
                    if await completed is not None:
                        return
                raise TimeoutError("subscription ended before the action finished")
            except (BleakError, TimeoutError) as err:
                raise CalibrationUncertainError(f"whether the lamp finished {action.words} is unknown") from err

    def _start_evidence(self, m: Resolved, intent: Intent, generations: Mapping[FieldKey, int]) -> None:
        self.state.start_evidence(generations)
        if isinstance(intent, intents.Brightness) and intents.evidence(m, intent) == ACK:
            self.state.acknowledged_brightness = intent.percent
        if isinstance(intent, intents.MusicIntent) and intents.evidence(m, intent) == ACK:
            mode = intents.leaves(m, intent)
            assert m.music is not None and mode is not None
            self.state.accepted_music = MusicSelection(
                mode, m.music.effective_sensitivity(intent.sensitivity), intent.colour
            )

    def _record_music(self, intent: Intent) -> None:
        if isinstance(intent, intents.MusicIntent):
            self.state.music_sent(
                intent.mode,
                sensitivity=intent.sensitivity,
                calm=intent.calm,
                colour=intent.colour,
                auto_colour=intent.auto_colour,
                target=intent.colour_target,
            )

    def _indexed_switch(
        self, m: Resolved, intent: Intent, generations: Mapping[FieldKey, int], values: Mapping[FieldKey, object]
    ) -> None:
        """Apply the ACK in wire order, before a following report can supersede it."""

        def confirmed(key: FieldKey) -> object:
            return self.state.value(key) if self.state.field(key).confirmed else None

        if isinstance(intent, intents.PartPower):
            self.state.confirm(generations, supersede_observation=True)
        implied = operations.indexed_power(m, intent, confirmed)
        available = {key: value for key, value in implied.items() if self.state.field(key).confirmed}
        switches = self.state.request(available)
        self.state.confirm(switches)
        self.state.finish(switches)
        self.state.delivered({**values, **implied})

    async def _after_write(self, intent: Intent, mode: object, ok: bool) -> None:
        """Record the effect a confirmed static write leaves, then read what the write may also have changed."""
        current = self.identity.current
        if ok and (left := operations.left_effect(current, intent, mode)):
            implied = self.state.request(left)
            self.state.confirm(implied)
            self.state.finish(implied)
        if also := intents.also_changed(current, intent):
            await self.read([query for read in also for query in self._queries(current, read)])

    def _delivered(
        self, intent: Intent, values: Mapping[FieldKey, object], expected: Mapping[FieldKey, object]
    ) -> None:
        self.state.delivered(values)
        if (recall := intents.recall(self.identity.current, intent)) and type(
            value := expected.get(recall.field)
        ) is int:
            self._recalled[recall.field] = value

    async def _refresh_configured_segments(self, confirmed: bool) -> None:
        if not confirmed:
            raise UnansweredError("the lamp did not confirm the configured strings")
        await self.read(self._queries(self.identity.current, Read.SEGMENTS), once=True)

    async def _prepare_step(
        self, m: Resolved, intent: Intent, frames: list[bytes], values: Mapping[FieldKey, object]
    ) -> tuple[list[bytes], Mapping[FieldKey, object]]:
        if isinstance(intent, intents.SetRegister) and (setting := m.setting(intent.register)) and setting.prepare:
            assert setting.asks is not None
            fresh = await self.read([Query(setting.asks)], once=True)
            try:
                prepared = setting.prepare(intent.value, fresh)
            except ValueError as err:
                raise RejectedError(str(err)) from err
            if prepared is None:
                raise UnansweredError(f"the lamp did not report what {setting.name.replace('_', ' ')} depends on")
            return guard(m.schema, prepared.frames, m.transfers), {**values, **prepared.shows}
        if isinstance(intent, intents.EdgeBrightness) and not frames:
            (query,) = intents.frames(m, Query(Read.RELATIVE_BRIGHTNESS))
            reply, retained = await self._read_retained_edges(m, query)
            count, reported = reply.fields["edge_count"], reply.fields[Read.RELATIVE_BRIGHTNESS.value]
            assert isinstance(count, int) and isinstance(reported, tuple)
            return intent.frames(m, reported, retained, count), {
                **values,
                Read.RELATIVE_BRIGHTNESS.value: intent.over(reported),
                "retained_edge_pair": retained,
                "edge_count": count,
            }
        if (
            isinstance(intent, intents.SetOwn)
            and (recall := intents.recall(m, intent))
            and recall.omitted not in intent.values
        ):
            last = self._recalled.get(recall.field, self.state.remembered.get(recall.field))
            known: dict[str, object] = {recall.field: last if type(last) is int else recall.default}
            return intents.frames(m, replace(intent, values={**intent.values, **known})), {
                **values,
                recall.field: known[recall.field],
            }
        if not isinstance(intent, intents.PartPower) or m.commands.writers.part_mask is None:
            return frames, values
        fresh = await self.read([Query(Read.PARTS)], once=True)
        keys = [("part", part.enable) for part in m.parts]
        if any(type(fresh.get(key)) is not bool for key in keys):
            raise UnansweredError("part state is unavailable or has an unknown mask")
        expected: dict[FieldKey, object] = {key: fresh[key] for key in keys}
        expected.update(values)
        mask = sum(1 << key[1] for key in keys if expected[key])
        return intents.frames(m, intents.PartPower(intent.key, intent.on, mask)), expected

    async def _send_step(
        self,
        m: Resolved,
        op: operations.Operation,
        *,
        ack_each: bool,
        on_ack: Callable[[], None] | None = None,
        before_write: Callable[[], None] | None = None,
    ) -> list[Ack | Reply | None]:
        intent, frames = op.intent, list(op.frames)
        if isinstance(intent, intents.MusicIntent):
            self.state.music_sending(intent.mode, intent.sensitivity)
        if op.confirm_start:
            generation = self.link.generation
            events = await self._exchange.send(
                frames[:-1],
                m.pacing.reply,
                keys=op.keys[:-1],
                ack_each=ack_each,
                upload=op.upload,
            )

            def before_activation() -> None:
                if self.link.generation != generation or self.identity.current is not m:
                    raise UnansweredError("identity changed before activation")
                if before_write is not None:
                    before_write()

            activation = await self._exchange.send(
                frames[-1:],
                m.pacing.reply,
                keys=op.keys[-1:],
                ack_each=True,
                activation=True,
                upload=op.upload,
                before_write=before_activation,
            )
            if not isinstance(activation[0], Ack):
                raise UnansweredError("the lamp did not acknowledge activation")
            return [*events, *activation]
        if on_ack is None and intents.evidence(m, intent) == ACK:
            on_ack, before_write = before_write, None
        setting = m.setting(intent.register) if isinstance(intent, intents.SetRegister) else None
        guarded = not ack_each or isinstance(intent, intents.SegmentColour)
        guard_layout = guarded and (len(frames) > 1 or policy.build_under_lock(m, intent))
        events = await self._exchange.send(
            frames,
            m.pacing.reply,
            keys=op.keys,
            ack_each=ack_each or (setting is not None and setting.ack_each),
            on_ack=on_ack,
            before_write=before_write,
            upload=op.upload,
            geometry=m.geometry if guard_layout else None,
        )
        if guard_layout and self.identity.current.geometry != m.geometry:
            raise UnansweredError("installed geometry changed before confirmation")
        return events

    async def _confirm(
        self,
        m: Resolved,
        evidence: Evidence | None,
        generations: dict[FieldKey, int],
        values: Mapping[FieldKey, object],
    ) -> bool:
        """Read what confirms a write. A mismatch earns one re-read, never acceptance; without a matching fresh reply
        the value stays requested."""
        if evidence is None or evidence == ACK or not values:
            return True
        self.link.trace.stage("confirm")
        queries = operations.confirmation_queries(m, evidence, values)
        replied = False
        confirmed = False
        try:
            for _attempt in range(_CONFIRMATION_ATTEMPTS):
                fresh = await self.read(queries)
                if not fresh and all(query.read in m.asked_once for query in queries):
                    break
                replied = replied or not fresh.keys().isdisjoint(values)
                if all(key in fresh and self.state.matches(key, value, fresh[key]) for key, value in values.items()):
                    self.state.confirm(generations)
                    confirmed = not self.state.requires_fresh_position(evidence) or self.state.confirmed(generations)
                    return confirmed
        except UnansweredError:
            return False  # the write was sent; the value stays requested until the next connection reads it
        finally:
            if evidence == Read.PHYSICAL_IC_COUNT:
                self._finish_outputs(success=confirmed, calibration=True)
        if replied:
            self.link.trace.failure(
                self.link.generation, "confirmation_failed", "unconfirmed", reason="readback_mismatch"
            )
        return False

    def _yield_poll(self) -> None:
        if self._latest and self.link.connected:
            raise _PollYieldError

    async def read(
        self,
        queries: list[Query],
        *,
        once: bool = False,
        identity: bool = False,
        poll: bool = False,
        settle: bool = False,
    ) -> dict[FieldKey, object]:
        """Send queries and return the fields their replies carried. An unanswered query is sent again until it is
        answered; too many misses in a row end the link, so setup or the next poll retries.
        Sent `once`, or where the model may leave it unanswered, a query is asked only once.
        Only a state read may `settle` how many sections a page holds: a command keeps the pages it was built for."""
        # Versions and the protocol ID are asked the same way on every lamp, so they need no chosen rules.
        sends = [(query, frame) for query in queries for frame in self._query_frames(query)]
        fresh: dict[FieldKey, object] = {}
        extra: bytes | None = None
        for query, frame in sends:
            before_write: Callable[[], None] | None = self._yield_poll if poll else None
            wait = (self.model if self.identity.missing else self.identity.current).pacing.read
            keys: tuple[ReplyKey | None, ...] | None = None
            if query.read in SCHEMA_READS:
                optional = (step.read for step in self.identity.identity_reads if step.optional)
                ask_once, required, keys = once or query.read in optional, frozenset[FieldKey](), ((query.read, 0),)
            else:
                model = self.identity.current
                ask_once = once or query.read in model.asked_once
                if query.read is model.edge_evidence:
                    try:
                        reply, _pair = await self._read_retained_edges(model, frame, before_write=before_write)
                    except UnansweredError:
                        continue  # the pair is a setting, so it may go unanswered
                    fresh.update(reply.fields)
                    continue
                required = operations.required_fields(model, query.read)
            if identity:
                required = frozenset({Read.FIRMWARE.value, Read.HARDWARE.value})
            previous_total = self.identity.physical_ic_count
            while True:
                (event,) = await self._exchange.send(
                    [frame],
                    wait,
                    keys=keys,
                    required=required,
                    before_write=before_write,
                    upload=None,
                )
                if event is not None or ask_once:
                    break
                if poll:
                    self._yield_poll()
                await self._exchange.missed_read(query.read)
            if isinstance(event, Reply):
                if event.read_sections is not None:
                    if self._output_reply is None:
                        self._previous_total = previous_total
                    self._output_reply = event
                extra = extra or event.extra_section
                fresh.update(event.fields)
            elif (
                query.read is Read.REMOTE_PAIRING
                and self.link.connected
                and self.state.value(query.read) is None
                and (remote := self.identity.current.remote)
            ):
                self.state.observe({query.read: remote.unanswered})
        if settle and extra is not None and self._reads_more_sections(extra, fresh):
            fresh |= await self.read(self._queries(self.identity.current, Read.SEGMENTS), poll=poll)
        return fresh

    def _reads_more_sections(self, frame: bytes, fresh: Mapping[FieldKey, object]) -> bool:
        """Settle a page that held more sections than stated, once every page is in; True where it changed the size."""
        m, identity = self.identity.current, self.identity
        versions = f"protocol {identity.protocol_id}, hardware {identity.hardware}, firmware {identity.firmware}"
        if any(("level", n) not in fresh for n in range(1, m.segments + 1)):
            return False
        if self.extra_sections is not None and self.extra_sections.versions == versions:
            return False  # settled already
        expected, more = m.status.page_size, m.status.segment_group_grows_to
        grows = more is not None and status.left_empty_by(m, more, fresh)
        if grows:
            identity.saw_more_sections()
        reading = identity.current.status.page_size
        self.extra_sections = ExtraSections(versions, expected, reading, frame.hex())
        _LOGGER.warning(
            "%s (%s) sent more than %d sections in a message. %s reading %d. Please report this. Message: %s",
            m.sku,
            versions,
            expected,
            "Now" if grows else "Still",
            reading,
            frame.hex(),
        )
        return grows

    async def _read_retained_edges(
        self, m: Resolved, query: bytes, *, before_write: Callable[[], None] | None = None
    ) -> tuple[Reply, bytes]:
        (reply,) = await self._exchange.send([query], m.pacing.read, upload=None, before_write=before_write)
        if isinstance(reply, Reply) and isinstance(pair := reply.fields.get("retained_edge_pair"), bytes):
            return reply, pair
        raise UnansweredError("relative brightness needs a fresh complete edge reply")

    async def _cancel_light_count(self, m: Resolved) -> None:
        if (cancel := intents.cancel_light_count(m)) is None:
            return
        with suppress(BleakError, TimeoutError, RejectedError, UnansweredError):
            await self._exchange.send([cancel], m.pacing.reply, upload=None)
