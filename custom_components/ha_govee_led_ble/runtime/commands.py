"""Serialise device commands, confirm writes and recover state after reconnecting."""

import asyncio
import time
from collections.abc import AsyncIterator, Callable, Hashable, Iterable, Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, replace
from functools import partial

from bleak.exc import BleakError

from ..models.lamp_presets import LampPreset, PresetEdit
from ..models.product import Product, Resolved
from ..models.status import InlineMusic
from ..models.vocab import (
    ACK,
    Clock,
    ConnectRead,
    Control,
    Evidence,
    InlineVideoState,
    LowBlueLightSpec,
    PartDialect,
    Read,
    Register,
    Reread,
    Start,
    VideoLayout,
    part_mask_bits,
)
from ..protocol.frame import guard
from ..protocol.transport import (
    BulkAssembly,
)
from ..protocol.writers import projector
from ..protocol.writers.standard_commands import CaptureRegion
from . import intents, operations, policy, status
from .exchange import (
    MAX_CONSECUTIVE_MISSES,
    CalibrationUncertainError,
    DeviceCommandError,
    Exchange,
    RejectedError,
    UnansweredError,
    answered,
)
from .identity import Identity
from .intents import Intent, Query
from .link import Link
from .state import DeviceState, MusicSelection
from .status import Ack, FieldKey, Reply
from .trace import exception_outcome

__all__ = [
    "MAX_CONSECUTIVE_MISSES",
    "CalibrationUncertainError",
    "Commands",
    "CompiledSubmission",
    "DeviceCommandError",
    "RejectedError",
    "UnansweredError",
]

_CONFIRMATION_ATTEMPTS = 2


def _reported_picture(model: Resolved, fields: Mapping[FieldKey, object]) -> intents.PictureSettings | None:
    video = model.video
    mode = fields.get("mode")
    if video is None or not isinstance(mode, tuple) or mode[1] not in {item.source for item in video.modes}:
        return None
    capture = fields.get(f"video_{video.picture_field}")
    raw = fields.get("video_capture_raw")
    if video.layout is VideoLayout.PICTURE_CAPTURE_CLAMPED and isinstance(raw, int):
        capture = raw >= CaptureRegion.all
    return intents.picture_video_settings(
        capture, *(fields.get(f"video_{name}") for name in intents.PICTURE_PARAMETERS)
    )


class _PollYieldError(Exception):
    """A queued request takes the next turn on the held link."""


_CALIBRATION_COMPLETION_TIMEOUT = 30.0


@dataclass
class CompiledSubmission:
    """Bind precompiled content to its model and distinguish skipped from unconfirmed writes."""

    model: Resolved
    attempted: bool = False

    def check(self, current: Resolved) -> None:
        if self.model != current:
            raise ValueError("effect identity changed; retry")


class Commands:
    """One operation at a time per device. The first request starts at once; queued requests for the
    same control are skipped when a newer one arrives before their turn, so the latest wins."""

    def __init__(self, model: Product, link: Link, identity: Identity, state: DeviceState, bulk: BulkAssembly) -> None:
        self.model, self.link, self.identity, self.state = model, link, identity, state
        self._exchange = Exchange(link, identity, bulk)
        self._lock = asyncio.Lock()
        self._latest: dict[Hashable, int] = {}
        self._low_blue_level: int | None = None
        self._inline_video_identity: tuple[object, ...] | None = None
        self._picture_cache: tuple[tuple[object, ...], intents.PictureSettings] | None = None
        self._recovery: asyncio.Task[None] | None = None
        self._next_state_poll = self._next_segment_poll = 0.0
        self._full_refresh_requested = False
        self._power_refresh_requested = False
        self._output_counts: tuple[int, int] | None = None
        self._output_reply: Reply | None = None
        self._session_sections: int | None = None
        self._previous_total: int | None = None
        # Who made the last state-changing request, sent or not; reads never change it. None: Home Assistant.
        self.owner: object = None
        self.saved: intents.Saved = intents.unsaved

    def observe(self, event: Ack | Reply) -> bool:
        if isinstance(event, Reply):
            if type(level := event.fields.get("low_blue_light_level")) is int:
                self._low_blue_level = level
            if isinstance(observed := event.fields.get("video_inline"), InlineVideoState) and event.fields.get(
                "mode"
            ) == ("video", observed.source):
                self._inline_video_identity = self.identity.video_observation_key()
            if "video_capture_raw" in event.fields:
                model = self.identity.current
                video = model.video
                if video and video.retain_picture:
                    picture = _reported_picture(model, event.fields)
                    self._picture_cache = (self.identity.video_observation_key(), picture) if picture else None
        return self._exchange.observe(event)

    def reset(self) -> None:
        """The subscription ended: complete every pending wait without a reply."""
        self.state.fields.pop(Read.PROJECTOR_APPEARANCE.value, None)
        self._exchange.reset()
        self._finish_outputs(success=False)
        self._session_sections = None

    @property
    def read_sections(self) -> int | None:
        if defaults := self.model.connection.output_section_defaults:
            if self._output_reply:
                if self._output_reply.read_sections:
                    return self._output_reply.read_sections
            elif self._session_sections is not None:
                return self._session_sections
            return defaults[0] if self._output_counts is None else defaults[1]
        return None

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
        if (
            isinstance(intent, intents.VideoIntent)
            and self.identity.current.video is not None
            and self.identity.current.video.fresh_mode
        ):
            return await self._submit_inline_video(intent, owner, when, still_current, submission)
        mode, m = self.state.value("mode"), self.identity.current
        intent = intents.complete(intent, self.state.reported, self.saved, model=m)
        steps = [] if (deferred := policy.build_under_lock(m, intent)) else self._built(m, intent)
        values = operations.expected_state(m, intent, steps)
        key = operations.control(m, intent)
        token = self._latest[key] = self.state.next_generation()
        generations = {} if deferred or isinstance(intent, intents.SetLowBlueLight) else self._request(m, values, token)
        attempts = None
        try:
            async with self._lock:
                if self._latest.get(key) == token and (when is None or when()):
                    if not isinstance(intent, Query):
                        self.owner = owner
                    try:
                        self.link.trace.stage("session")
                        async with self._session() as new:
                            attempts = self._exchange.mutation_attempts
                            await self._command_identity(new, intent)
                            await self._check_scene_layout(m, intent)
                            if still_current is not None and not still_current():
                                return self._skip(generations)
                            m, deferred = self._ready_model(m, intent, deferred, submission)
                            intent, steps = self._ready_steps(m, intent, steps, new, deferred, selector_when)
                            fresh = operations.expected_state(m, intent, steps) if deferred or new else values
                            if deferred or fresh != values or isinstance(intent, intents.SetLowBlueLight):
                                values, generations = fresh, self._request(m, fresh, token, replacing=generations)
                            try:
                                ok = await self._execute(m, intent, steps, generations, values)
                            finally:
                                self._mark_attempted(submission, attempts)
                            current = self.identity.current
                            if also := intents.also_changed(current, intent, mode):
                                await self.read([query for read in also for query in self._queries(current, read)])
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
        configured = isinstance(intent, intents.RefreshInstallation) or (
            isinstance(intent, intents.SetRegister) and intent.register is Register.CONFIGURED_STRINGS
        )
        if configured or attempts in (None, self._exchange.mutation_attempts):
            self.state.withdraw(generations)
        else:
            self._full_refresh_requested = True  # the lamp may have applied it: read everything at the next poll
        if attempts is not None and (
            configured
            or (
                attempts != self._exchange.mutation_attempts
                and isinstance(error, asyncio.CancelledError)
                and isinstance(intent, intents.SetLightCount)
            )
        ):
            await self.link.release()  # the next geometry-dependent write must reread the count

    def _request(
        self,
        m: Resolved,
        values: Mapping[FieldKey, object],
        token: int,
        *,
        replacing: Mapping[FieldKey, int] | None = None,
    ) -> dict[FieldKey, int]:
        if replacing:
            self.state.withdraw(replacing)
        guarded: set[FieldKey] = {key for key in values if key in {"low_blue_light_enabled", "low_blue_light_level"}}
        if m.commands.writers.part_mask or m.status.part_dialect is not None:
            guarded.update(key for key in values if isinstance(key, tuple) and key[0] == "part")
        return self.state.request(values, guarded=guarded or None, generation=token)

    def check(self, intent: Intent) -> None:
        """Build an intent as `submit` would, sending nothing: raises what it would refuse."""
        m = self.identity.current
        if isinstance(intent, intents.VideoIntent) and m.video is not None and m.video.fresh_mode:
            self._inline_steps(m, intent)
            return
        self._built(m, intents.complete(intent, self.state.reported, self.saved, model=m))

    def _inline_steps(
        self, m: Resolved, intent: intents.VideoIntent
    ) -> tuple[list[operations.Operation], dict[FieldKey, object]]:
        steps = [
            item
            for setting in intents.check_video(m, intent)
            for item in self._built(m, intents.complete(setting, self.state.reported, self.saved, model=m))
        ]
        return steps, {key: value for op in steps for key, value in operations.requested_fields(m, op.intent).items()}

    async def _read_inline_video(
        self, intent: intents.VideoIntent, submission: CompiledSubmission | None
    ) -> InlineVideoState | intents.PictureSettings | None:
        fresh = await self.read([Query(Read.COLOUR_MODE)], once=True)
        observed = fresh.get("video_inline")
        mode = fresh.get("mode")
        if isinstance(observed, InlineVideoState) and mode == ("video", observed.source):
            return observed
        m = self.identity.current
        if (
            m.video is not None
            and not m.video.inline_zones
            and m.video.fresh_mode
            and isinstance(mode, tuple)
            and mode[0] == "video"
        ):
            return _reported_picture(m, fresh)
        match mode:
            case ("static" | Start.SCENE | Start.DIY | "music", _):
                if intent != intents.VideoIntent(intent.mode):
                    return None
                if m.video is not None and m.video.inline_zones:
                    if submission is not None:
                        return None
                    if self._inline_video_identity is not None:
                        previous = self.state.field("video_inline").observed
                        if self._inline_video_identity != self.identity.video_observation_key() or not isinstance(
                            previous, InlineVideoState
                        ):
                            raise ValueError("inline video needs a fresh complete video reply after an identity change")
                        return previous
                if self._picture_cache is not None:
                    key, picture = self._picture_cache
                    if key == self.identity.video_observation_key():
                        return picture
                    self._picture_cache = None
                return intents.initial_video(m, intent)
        raise ValueError("video needs a fresh complete video reply or a recognised non-video mode")

    async def _confirm_inline_video(self, values: Mapping[FieldKey, object]) -> bool:
        fresh = await self.read([Query(Read.COLOUR_MODE)], once=True)
        return all(fresh.get(key) == value for key, value in values.items())

    def _video_target(
        self, m: Resolved, intent: intents.VideoIntent, observed: InlineVideoState | intents.PictureSettings | None
    ) -> tuple[list[bytes], dict[FieldKey, object]]:
        if m.video is not None and m.video.inline_zones:
            if isinstance(observed, intents.PictureSettings):
                raise ValueError("video layout changed while connecting; retry")
            target, frames, _remaining = intents.inline_video(m, intent, observed)
            return frames, {"mode": ("video", target.source), "video_inline": target}
        if isinstance(observed, InlineVideoState):
            raise ValueError("video layout changed while connecting; retry")
        picture, frames, _remaining = intents.picture_capture_video(m, intent, observed)
        assert m.video is not None
        return frames, {
            "mode": ("video", intents.video_source(m, intent.mode)),
            f"video_{m.video.picture_field}": picture.capture,
            **{f"video_{name}": getattr(picture, name) for name in intents.PICTURE_PARAMETERS},
        }

    def _rebuild_inline_steps(
        self, m: Resolved, steps: list[operations.Operation], values: Mapping[FieldKey, object]
    ) -> list[operations.Operation]:
        rebuilt = self._build_steps(m, (op.intent for op in steps))
        if values != {key: value for op in rebuilt for key, value in operations.requested_fields(m, op.intent).items()}:
            raise ValueError("video setting identity changed while connecting; retry")
        return rebuilt

    async def _inline_model(self, submission: CompiledSubmission | None) -> Resolved:
        await self._read_identity()
        if self.identity.missing:
            raise ValueError("inline video identity is incomplete")
        m = self.identity.current
        if submission is not None:
            submission.check(m)
        return m

    async def _submit_inline_video(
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
            raise ValueError("inline video mode is not available")
        extra_steps, extra_values = self._inline_steps(m, intent)
        token = self.state.next_generation()
        generations = self.state.request({"mode": requested_mode, **extra_values}, generation=token)
        attempted = False
        extras_started = False
        succeeded = False
        key = operations.inline_control(intent)
        self._latest[key] = token
        try:
            async with self._lock:
                if self._latest.get(key) != token or (when is not None and not when()):
                    return False
                self.owner = owner
                async with self.link.session():
                    m = await self._inline_model(submission)
                    observed = await self._read_inline_video(intent, submission)
                    frames, values = self._video_target(m, intent, observed)
                    if requested_mode != values["mode"]:
                        raise ValueError("video mode changed while connecting; retry")
                    extra_steps = self._rebuild_inline_steps(m, extra_steps, extra_values)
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
                    events = await self._exchange.send(frames, m.pacing.reply)
                    if any(isinstance(event, Ack) and not event.ok for event in events):
                        self.state.withdraw(generations)
                        raise RejectedError(f"{m.sku} refused video")
                    if not await self._confirm_inline_video(values):
                        return False
                    self.state.confirm({key: generations[key] for key in values})
                    extras_started = True
                    extra_generations = {key: generations[key] for key in extra_values}
                    succeeded = await self._execute(m, intent, extra_steps, extra_generations, extra_values)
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
    ) -> tuple[Resolved, bool]:
        if (
            (self.model.identity.require_named_protocol_id or self.model.identity.queries_protocol)
            and not isinstance(intent, Query)
            and (missing := self.identity.missing)
        ):
            raise ValueError(f"incomplete command identity: {', '.join(missing)}")
        current = self.identity.current
        if isinstance(
            intent, intents.SegmentColour | intents.SegmentColourTemp | intents.SegmentBrightness | intents.PutBack
        ) and self._no_complete_sections(current):
            raise ValueError("installed lights do not form a complete section")
        if submission is not None:
            submission.check(current)
        return current, deferred or current != m

    def _ready_steps(
        self,
        m: Resolved,
        intent: Intent,
        steps: list[operations.Operation],
        new: bool,
        deferred: bool,
        selector_when: Callable[[], bool] | None,
    ) -> tuple[Intent, list[operations.Operation]]:
        if (new or deferred) and isinstance(intent, intents.VideoIntent) and m.video is not None and m.video.fresh_mode:
            raise ValueError("inline video identity changed while connecting; retry")
        if (
            isinstance(intent, intents.MusicIntent)
            and intent.sensitivity_only
            and (new or selector_when is None or not selector_when())
        ):
            intent = replace(intent, sensitivity_only=False)
            deferred = True
        if deferred or (
            new and isinstance(intent, intents.PutBack) and m.status.part_dialect is PartDialect.INDEXED_PALETTE
        ):
            steps = self._built(m, intent)
        elif new:
            steps = self._build_steps(m, [op.intent for op in steps])
        return intent, steps

    def _built(self, m: Resolved, intent: Intent) -> list[operations.Operation]:
        self._check_source(m, intent)
        return self._build_steps(m, intents.steps(m, intent))

    def _check_source(self, m: Resolved, intent: Intent) -> None:
        if not isinstance(intent, intents.PartPower) or m.status.part_dialect is not PartDialect.SOURCE:
            return
        # Pending requests overlay the target, so count the lamp's flags instead.
        flags = [self.state.field(("part", part.enable)).observed for part in m.parts]
        if None in flags:
            return
        if not intent.on and flags.count(True) == 1:
            raise ValueError("Cannot turn off the last light source")
        if intent.on and flags.count(False) == 1 and not m.status.exchange_ends:
            raise ValueError("Cannot turn on a third light source")

    def _build_steps(self, m: Resolved, every: Iterable[Intent]) -> list[operations.Operation]:
        built: list[operations.Operation] = []
        for requested in every:
            step = requested
            if isinstance(step, intents.MusicIntent) and isinstance(
                retained := self.state.reported("music_retained"), int
            ):
                step = replace(step, retained=retained)
            if isinstance(step, projector.SourceEdit):
                if not m.edits_projection:
                    raise ValueError("independent edits require projector readback")
                built.append(operations.Operation(step))
            elif isinstance(step, intents.SetRegister) and step.register is Register.LOCAL_SOUND_PLAYBACK:
                intents.frames(m, replace(step, track=1))
                built.append(operations.Operation(step))
            elif isinstance(step, intents.PartPower) and m.commands.writers.part_mask is not None:
                part_mask_bits(m.parts)
                if Read.PARTS not in m.reads or Read.PARTS in m.status.bulk:
                    raise ValueError("combined part writes need a standalone part read")
                bit = 1 << intents.lamp_part(m, step.key).enable
                intents.frames(m, intents.PartPower(step.key, step.on, bit if step.on else 0))
                built.append(operations.Operation(step))
            else:
                built.append(operations.Operation.from_frames(m, step, intents.frames(m, step, defer_edges=True)))
        return built

    async def _preset_inventory(self) -> tuple[LampPreset, ...]:
        fresh = await self.read([Query(Read.LAMP_PRESETS)], once=True)
        records = fresh.get(Read.LAMP_PRESETS.value)
        if not isinstance(records, tuple):
            raise UnansweredError("No complete lamp preset inventory")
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
                model = self.identity.current
                expected, frames = edit.prepare(presets, records, model.commands.kelvin, model.segments, model.scenes)
                if frames:
                    events = await self._exchange.send(guard(model.schema, frames), model.pacing.reply, ack_each=True)
                    if not isinstance(events[-1], Ack) or not events[-1].ok:
                        raise UnansweredError("Lamp preset change not acknowledged")
                    records = await self._preset_inventory()
                    if [item.description for item in records] != [item.description for item in expected]:
                        raise UnansweredError("Lamp preset order not confirmed")
            return [item.description for item in records]

    async def refresh(self, *, give_way: bool = True) -> None:
        """The routine poll. A new connection reads everything, identity first, as the reference does: a firmware
        update reboots the lamp, which ends the link. A held one reads what is due, and everything once power changed
        outside the integration. Queued requests go ahead of the state reads unless the caller needs all of them."""
        if self.model.identity.require_listed_protocol_id and not self.identity.needs_protocol_query:
            _ = self.identity.protocol_id
        async with self._lock, self.link.session() as new:
            if new:
                await self._read_identity()
                if not await self._recover_unless_queued(bulk_read=True, poll=give_way):
                    self._schedule_recovery()
                    return
            elif not self.identity.missing:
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
        if not self._output_reply or not (pair := self._output_reply.output_counts):
            return
        if success:
            # Calibration ignores the transient section counts and only supplies a pair for two outputs.
            self._session_sections = None if calibration else self.read_sections
            if pair[0] and (not calibration or pair[1]):
                self._output_counts = pair
        if not success or (not sum(pair) and self._previous_total is not None):
            self.identity.physical_ic_count = self._previous_total
        self._output_reply = None

    def _record_yield(self) -> None:
        self.link.trace.record(self.link.generation, "poll_yielded", reason="request_queued")

    async def _recover_state(self, *, bulk_read: bool = False, poll: bool = False) -> None:
        """Read the model's connect state in order after identity is known."""
        self.link.trace.stage("state_recovery")
        if self.identity.missing:
            return
        power_only = self._power_refresh_requested and not (bulk_read or self._full_refresh_requested)
        self._power_refresh_requested = False
        self._full_refresh_requested = False
        m = self.identity.current
        refresh = m.product.connection.power_refresh
        if power_only and refresh != "full":
            if refresh == "mode_on" and self.state.field("power").observed is not True:
                return
            queries = [Query(Read.COLOUR_MODE, standalone=True)]
            if refresh == "mode_brightness_pages":
                queries.append(Query(Read.BRIGHTNESS))
                queries.extend(self._queries(m, Read.SEGMENTS))
            elif refresh == "mode_and_pages":
                pages = operations.segment_pages(m, range(1, m.segments + 1))
                queries.extend(Query(Read.SEGMENTS, page, standalone=True) for page in pages)
            await self.read(queries, poll=poll)
            return
        if self.identity.current.scene_groups_enabled:
            await self._read_scene_layout(poll=poll)
        if self.identity.current.status.part_dialect is PartDialect.INDEXED_PALETTE:
            self.state.field(Read.GRADUAL.value).stale = True
        fresh: dict[FieldKey, object] = {}
        if self.identity.current.status.bulk_connect and not bulk_read:
            fresh = await self.read([Query(Read.BULK_STATUS)], poll=poll)
        done: set[Read] = set()
        while (step := self._next_state_read(done)) is not None:
            done.add(step.read)
            fresh |= await self.read(self._queries(self.identity.current, step.read), poll=poll)
        if self.identity.missing:
            return
        m = self.identity.current
        await self._recover_settings(m, done, fresh, poll=poll)
        now = time.monotonic()
        self._next_state_poll = now + m.pacing.state_poll
        self._next_segment_poll = now + m.pacing.segment_poll

    async def _recover_settings(
        self, m: Resolved, done: set[Read], fresh: dict[FieldKey, object], *, poll: bool
    ) -> None:
        """Settings change only by command: read them on a new link, and after power changed outside the integration."""
        combined = any(intents.combined_query(m, read) for read in done)
        mode = fresh.get("mode")
        unanswered: list[Read] = []
        for step in m.recovery_settings:
            read = step.read
            if (
                (m.status.bulk_connect and read.value in m.status.bulk_connect)
                or (
                    combined
                    and (m.status.bulk_partial or m.status.part_dialect is PartDialect.INDEXED_PALETTE)
                    and read in m.bulk_domains
                )
                or (read is Read.GRADUAL and read in m.status.bulk and read.value in fresh)
                or (read is Read.CAMERA_STATUS and not (isinstance(mode, tuple) and mode[0] == "video"))
            ):
                continue
            if not await self.read([Query(read)], poll=poll):
                unanswered.append(read)
        for read in unanswered:
            # A held link does not reconnect to ask again, so ask once more now.
            answer = await self.read([Query(read)], poll=poll) if self.link.hold else {}
            if read is Read.RELATIVE_BRIGHTNESS and m.supplementary_zones and not answer:
                item = self.state.field(read.value)
                item.observed, item.stale = None, True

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
        previous = identity.wifi_firmware, identity.wifi_hardware, identity.queried_protocol_id
        identity.wifi_firmware = identity.wifi_hardware = None
        identity.queried_protocol_id = None
        complete = False
        try:
            if self.identity.model.connection.bulk_connect:
                fresh = await self.read([Query(Read.BULK_STATUS)], identity=True)
                if Read.PHYSICAL_IC_COUNT in self.model.connection.bulk_connect and Read.PHYSICAL_IC_COUNT not in fresh:
                    identity.physical_ic_count = None
            for step in self.model.identity.reads:
                if step.read is Read.PROTOCOL_ID and not identity.needs_protocol_query:
                    continue
                queries = self._queries(self.identity.current, step.read)
                if step.reply_interval is None:
                    fallback = (
                        self.model.identity.configured_identity_keys
                        and step.read in (Read.FIRMWARE, Read.HARDWARE)
                        and getattr(self.identity, step.read.value) is not None
                    )
                    optional = step.read is Read.FIRMWARE and self.identity.firmware_optional
                    await self.read(queries, once=optional or bool(fallback))
                    if interval := self.identity.model.pacing.identity_interval:
                        await asyncio.sleep(interval)
                else:
                    for query in queries:
                        (frame,) = intents.frames(self.identity.current, query)
                        await self._exchange.wait_for_identity_reply(query.read, frame, step.reply_interval)
            # Some controllers miss the first request but respond once the hardware read has completed.
            if (
                self.model.identity.retry_unknown_optional_firmware
                and self.identity.firmware_optional
                and self.identity.firmware is None
            ):
                await self.read(self._queries(self.identity.current, Read.FIRMWARE), once=True)
            complete = True
        except asyncio.CancelledError:
            await self.link.release()
            raise
        finally:
            if not complete:  # a read that dies keeps the last known identity; the next link asks again
                identity.wifi_firmware = identity.wifi_firmware or previous[0]
                identity.wifi_hardware = identity.wifi_hardware or previous[1]
                identity.queried_protocol_id = identity.queried_protocol_id or previous[2]

    def _next_state_read(self, done: set[Read]) -> ConnectRead | None:
        return next(
            (
                step
                for step in self.identity.current.status.connect
                if step.read not in done and step.read is not Read.SCENE_GROUPS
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
        m = self.identity.current
        self._power_refresh_requested = Reread.POWER_CHANGED_OUTSIDE in m.status.reread_on and (
            m.product.connection.power_refresh != "mode_on" or self.state.field("power").observed is True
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

    def _no_complete_sections(self, m: Resolved) -> bool:
        if (minimum := m.status.minimum_page_lights) is None:
            return False
        reported = self.state.field(Read.PHYSICAL_IC_COUNT.value).observed
        return isinstance(reported, int) and reported < minimum

    def _queries(self, m: Resolved, read: Read) -> list[Query]:
        if read is Read.SEGMENTS and Read.SEGMENTS not in m.status.bulk:
            if self._no_complete_sections(m):
                return []
            count = self.read_sections or m.segments
            return [Query(Read.SEGMENTS, group) for group in operations.segment_pages(m, range(1, count + 1))]
        return [Query(read)]

    async def _rereads(self, *, poll: bool) -> bool:
        """Read the queries; whether they show an event after which the model reads everything again: power other
        than last observed."""
        before = self.state.field("power").observed
        deadlines = self._next_state_poll, self._next_segment_poll
        try:
            fresh = await self.read(self._due(), poll=poll)
        except _PollYieldError:
            self._next_state_poll, self._next_segment_poll = deadlines
            if self._power_changed(before, self.state.field("power").observed):
                self.power_changed_outside()
            raise
        if self._power_changed(before, fresh.get("power")):
            self.power_changed_outside()
        return self._power_refresh_requested

    def _power_changed(self, before: object, after: object) -> bool:
        """Whether fresh replies show power changed outside the integration, where the model reads everything again."""
        changed = before is not None and after is not None and after != before
        return changed and Reread.POWER_CHANGED_OUTSIDE in self.identity.current.status.reread_on

    def cancel(self) -> None:
        if self._recovery is not None:
            self._recovery.cancel()

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[bool]:
        """A new link recovers state after the command, outside the caller, so the service call returns once the
        command lands; the caller reads identity first."""
        async with self.link.session() as new:
            yield new
            if new:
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
                    async with self.link.session():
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
    ) -> bool:
        self._check_source(m, intent)
        self.state.revise_appearance(values)
        covered: set[FieldKey] = set()
        confirmed = True
        try:
            for op in steps:
                step = op.intent
                if isinstance(step, projector.SourceEdit):
                    await self._edit_projector(m, step)
                    continue
                if isinstance(step, intents.InitialiseProjector):
                    await self._initialise_projector(m, op)
                    continue
                # Don't confirm a value that a later step replaces.
                keys = [key for key, value in operations.requested_fields(m, step).items() if values[key] == value]
                owned = {k: generations[k] for k in keys}
                covered.update(keys)
                if isinstance(step, intents.CalibrateWhiteBalance):
                    await self._calibrate_white_balance(m, list(op.frames))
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
            confirmed = await self._execute_step(m, op, generations, values)
        finally:
            if isinstance(op.intent, intents.SetSceneGroupLayout) and not confirmed and self.link.connected:
                await self._read_scene_layout()  # what the lamp kept, whether or not it saved
        if changes_layout and self.link.connected:
            await self._read_scene_layout()
        return confirmed

    async def _edit_projector(self, m: Resolved, intent: projector.SourceEdit) -> None:
        queries = [Query(Read.POWER), Query(Read.COLOUR_MODE), Query(Read.PROJECTOR_APPEARANCE)]
        fresh = await self.read(queries, once=True)
        current = fresh.get(Read.PROJECTOR_APPEARANCE.value)
        required = {"power": True, "mode": ("appearance", None)}
        if not isinstance(current, bytes) or not required.items() <= fresh.items() or self.identity.current is not m:
            raise UnansweredError("a live projector appearance is required for editing")
        changed = projector.edit(current, intent)
        frames = guard(m.schema, projector.activate(changed), m.transfers)
        await self._send_step(m, operations.Operation.from_frames(m, intent, frames), ack_each=True)
        observed = await self.read(queries, once=True)
        if not required.items() <= observed.items() or observed.get(Read.PROJECTOR_APPEARANCE.value) != changed:
            raise UnansweredError("the projector did not confirm the source edit")

    async def _initialise_projector(self, m: Resolved, op: operations.Operation) -> None:
        self.state.invalidate_appearance()
        await self._send_step(m, op, ack_each=True)
        fresh = await self.read([Query(Read.POWER), Query(Read.BRIGHTNESS), Query(Read.COLOUR_MODE)], once=True)
        expected = {"power": True, "brightness": 100, "mode": ("appearance", None)}
        if not expected.items() <= fresh.items():
            raise UnansweredError("the projector did not confirm initialisation")
        if Read.PROJECTOR_APPEARANCE in m.reads:
            await self.read([Query(Read.PROJECTOR_APPEARANCE)], once=True)

    async def _execute_step(
        self,
        m: Resolved,
        op: operations.Operation,
        generations: dict[FieldKey, int],
        values: Mapping[FieldKey, object],
    ) -> bool:
        intent, frames = op.intent, list(op.frames)
        if isinstance(intent, intents.RefreshInstallation) or (
            isinstance(intent, intents.SetRegister)
            and intent.register is Register.CONFIGURED_STRINGS
            and Read.PHYSICAL_IC_COUNT in m.reads
        ):
            return await self._install_strings(m, intent, frames, generations)
        ack_each = isinstance(intent, intents.SetLightCount)
        if combined := (
            (isinstance(intent, intents.PartPower) and m.commands.writers.part_mask is not None)
            or (isinstance(intent, intents.SetRegister) and intent.register.read is Read.POWER)
            or isinstance(intent, intents.SceneGroups | intents.SetSceneGroupLayout)
        ):
            self.state.guard(generations)
        attempts = self._exchange.mutation_attempts
        try:
            frames, expected = await self._prepare_step(m, intent, frames, values)
            op = op if tuple(frames) == op.frames else operations.Operation.from_frames(m, intent, frames)
            indexed = m.status.part_dialect is PartDialect.INDEXED and isinstance(
                intent, intents.PartPower | intents.Power
            )
            events = await self._send_step(
                m,
                op,
                ack_each=ack_each,
                before_write=partial(self._start_evidence, m, intent, generations),
                on_ack=(lambda: self._indexed_switch(m, intent, generations, values)) if indexed else None,
            )
        except RejectedError as err:
            # Frame 0 (`start`) refused means calibration mode was never entered.
            if ack_each and self._exchange.mutation_attempts > attempts + 1 and self.link.connected:
                await self._cancel_light_count(m)
            self.state.withdraw(generations)
            raise err
        except UnansweredError:
            if ack_each and self._exchange.mutation_attempts > attempts and self.link.connected:
                await self._cancel_light_count(m)
            if self._exchange.last_command <= attempts or not any(
                self.state.requires_fresh_position(key) for key in generations
            ):
                self.state.withdraw(generations)
            raise
        except BaseException:
            if self._exchange.last_command <= attempts:
                self.state.withdraw(generations)
            if ack_each and self._exchange.mutation_attempts > attempts and self.link.connected:
                await self._cancel_light_count(m)
                self.state.withdraw(generations)
            raise
        acks = [event for event in events if isinstance(event, Ack)]
        if any(not ack.ok for ack in acks):
            self.state.withdraw(generations)
            raise RejectedError(f"{m.sku} refused {type(intent).__name__}")
        if combined:
            self.state.require(generations, expected)
        acknowledged = bool(acks) and len(acks) == sum(key is not None for key in op.keys)
        if isinstance(intent, intents.SwapParts) and not acknowledged:
            raise UnansweredError("the swap may have happened but was not acknowledged")
        if acknowledged and not indexed:
            self._delivered(intent, values, expected)
        if (evidence := intents.evidence(m, intent)) == ACK or (
            not acknowledged and evidence is Read.PARTS and m.status.part_dialect is PartDialect.DEVICE_INFO
        ):
            if acknowledged:
                self.state.confirm(generations)
            return acknowledged
        confirmed = await self._confirm(m, evidence, generations, expected)
        if evidence is Read.CONFIGURED_STRINGS:
            await self._refresh_configured_segments(confirmed)
        if ack_each and not confirmed and self.link.connected:
            await self._cancel_light_count(m)
        return confirmed

    async def _install_strings(
        self,
        model: Resolved,
        intent: intents.RefreshInstallation | intents.SetRegister,
        frames: list[bytes],
        generations: dict[FieldKey, int],
    ) -> bool:
        if (
            isinstance(intent, intents.SetRegister)
            and self.state.field(intent.register.value).observed == intent.value
            # A string count worked out from an adjusted light count is a guess, so it is still written.
            and self.state.field(Read.PHYSICAL_IC_COUNT.value).observed == self.identity.physical_ic_count
        ):
            self.state.confirm(generations)
            return True
        (ack,) = await self._exchange.send(frames, model.pacing.reply)
        if not isinstance(ack, Ack):
            raise UnansweredError("the lamp did not acknowledge the installation change")
        if not ack.ok:
            raise RejectedError("the lamp refused the installation change")
        if isinstance(intent, intents.RefreshInstallation):
            await self.read([Query(Read.PHYSICAL_IC_COUNT)])
        else:
            strings = model.geometry.configured_strings
            assert strings is not None
            count = intent.value * strings.per_string
            self.identity.update({Read.PHYSICAL_IC_COUNT.value: str(count)})
            self.state.observe({Read.PHYSICAL_IC_COUNT.value: count, intent.register.value: intent.value})
            self.state.confirm(generations)
        await self._refresh_configured_segments(True)
        return True

    async def _calibrate_white_balance(self, model: Resolved, frames: list[bytes]) -> None:
        key = status.CALIBRATION_COMPLETE
        self.link.trace.stage("calibration_completion")
        async with self._exchange.waiting(key, model.pacing.reply) as completed:
            try:
                (ack,) = await self._exchange.send(frames, model.pacing.reply)
                if isinstance(ack, Ack) and not ack.ok:
                    completed.set_result(None)  # a refused calibration owes no completion
                    raise RejectedError("the lamp refused white balance calibration")
                async with asyncio.timeout(_CALIBRATION_COMPLETION_TIMEOUT):
                    if await completed is not None:
                        return
                raise TimeoutError("subscription ended before calibration completed")
            except (BleakError, TimeoutError) as err:
                raise CalibrationUncertainError("white balance calibration completion is unknown") from err

    def _start_evidence(self, m: Resolved, intent: Intent, generations: Mapping[FieldKey, int]) -> None:
        self.state.start_evidence(generations)
        if isinstance(intent, intents.Brightness) and intents.evidence(m, intent) == ACK:
            self.state.acknowledged_brightness = intent.percent
        if (
            isinstance(intent, intents.MusicIntent)
            and m.status.inline_music is InlineMusic.DEVICE_STYLE
            and intents.evidence(m, intent) == ACK
        ):
            mode = intents.leaves(m, intent)
            assert m.music is not None and mode is not None
            self.state.accepted_music = MusicSelection(
                mode, m.music.effective_sensitivity(intent.sensitivity), intent.colour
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

    def _delivered(
        self, intent: Intent, values: Mapping[FieldKey, object], expected: Mapping[FieldKey, object]
    ) -> None:
        self.state.delivered(values)
        if isinstance(intent, intents.SetLowBlueLight) and type(level := expected.get("low_blue_light_level")) is int:
            self._low_blue_level = level

    async def _refresh_configured_segments(self, confirmed: bool) -> None:
        if not confirmed:
            raise UnansweredError("the lamp did not confirm the configured strings")
        await self.read(self._queries(self.identity.current, Read.SEGMENTS), once=True)

    async def _prepare_step(
        self, m: Resolved, intent: Intent, frames: list[bytes], values: Mapping[FieldKey, object]
    ) -> tuple[list[bytes], Mapping[FieldKey, object]]:
        if isinstance(intent, intents.SetRegister) and intent.register in {
            Register.LOCAL_SOUND,
            Register.LOCAL_SOUND_PLAYBACK,
        }:
            fresh = await self.read([Query(Read.POWER)], once=True)
            if intent.value:
                if "bluetooth_speaker" not in fresh:
                    raise UnansweredError("no current Bluetooth speaker status")
                if fresh["bluetooth_speaker"]:
                    raise RejectedError("Bluetooth speaker playback is active")
            if intent.register is Register.LOCAL_SOUND:
                return frames, values
            selected = fresh.get("local_sound")
            if type(selected) is not int or selected in (0, 0xFF):
                raise UnansweredError("no valid current projector track")
            playback = {**values, "local_sound": selected}
            if intent.value:
                playback["local_sound_enabled"] = 1
            return intents.frames(m, replace(intent, track=selected)), playback
        if isinstance(intent, intents.EdgeBrightness) and not frames:
            (query,) = intents.frames(m, Query(Read.RELATIVE_BRIGHTNESS))
            reply, retained = await self._read_retained_edges(m, query)
            count = reply.fields["edge_count"]
            assert isinstance(count, int)
            return intent.frames(m, retained, count), {**values, "retained_edge_pair": retained, "edge_count": count}
        if isinstance(intent, intents.SetLowBlueLight) and intent.level is None:
            spec = m.control_spec(Control.LOW_BLUE_LIGHT)
            assert isinstance(spec, LowBlueLightSpec)
            cached: object = self._low_blue_level
            if cached is None:
                cached = self.state.remembered.get("low_blue_light_level")
            level = cached if isinstance(cached, int) and not isinstance(cached, bool) else spec.default_level
            return [intents.low_blue_light_frame(m, intent.enabled, level)], {**values, "low_blue_light_level": level}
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
        if op.projector_activation:
            self.state.fields.pop(Read.PROJECTOR_APPEARANCE.value, None)
            generation = self.link.generation
            events = await self._exchange.send(
                frames[:-1], m.pacing.reply, keys=op.keys[:-1], ack_each=ack_each, upload_reply=op.upload_reply
            )
            if self.link.generation != generation or self.identity.current is not m:
                raise UnansweredError("projector identity changed before activation")
            activation = await self._exchange.send(
                frames[-1:],
                m.pacing.reply,
                keys=op.keys[-1:],
                ack_each=True,
                activation=True,
                before_write=before_write,
            )
            if not isinstance(activation[0], Ack):
                raise UnansweredError("the projector did not acknowledge activation")
            return [*events, *activation]
        if not isinstance(intent, intents.SwapParts):
            if on_ack is None and intents.evidence(m, intent) == ACK:
                on_ack, before_write = before_write, None
            enable_sound = isinstance(intent, intents.SetRegister) and intent.register is Register.LOCAL_SOUND_ENABLED
            dreamview_ack = policy.requires_dreamview_ack(m, intent)
            guard_layout = not ack_each and (len(frames) > 1 or policy.build_under_lock(m, intent))
            kind = intents.effect_kind(intent)
            route = m.effects.get(kind) if kind is not None else None
            events = await self._exchange.send(
                frames,
                m.pacing.reply,
                keys=op.keys,
                ack_each=ack_each or enable_sound,
                on_ack=on_ack,
                before_write=before_write,
                upload_reply=op.upload_reply,
                before_write_interval=route.before_write_interval if route else None,
                geometry=m.geometry if guard_layout else None,
            )
            if guard_layout and self.identity.current.geometry != m.geometry:
                raise UnansweredError("installed geometry changed before confirmation")
            if dreamview_ack and not all(isinstance(event, Ack) for event in events):
                raise UnansweredError("DreamView setting was not acknowledged")
            return events
        self.state.invalidate_appearance()
        try:
            return await self._exchange.send(frames, m.pacing.reply, keys=op.keys, ack_each=ack_each)
        finally:
            if self.link.connected:
                with suppress(BleakError, TimeoutError):
                    reads = (read for read in (Read.COLOUR_MODE, Read.SEGMENTS) if read in m.reads)
                    await self.read([query for read in reads for query in self._queries(m, read)], once=True)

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
            if evidence is Read.PHYSICAL_IC_COUNT:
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
        self, queries: list[Query], *, once: bool = False, identity: bool = False, poll: bool = False
    ) -> dict[FieldKey, object]:
        """Send queries and return the fields their replies carried. An unanswered query is sent again until it is
        answered; too many misses in a row end the link, so setup or the next poll retries.
        Sent `once`, or where the model may leave it unanswered, a query is asked only once."""
        # Use the base model until the identity reads finish.
        sends = [(query, frame) for query in queries for frame in intents.frames(self.identity.current, query)]
        fresh: dict[FieldKey, object] = {}
        for query, frame in sends:
            before_write: Callable[[], None] | None = self._yield_poll if poll else None
            model = self.identity.current
            ask_once = once or query.read in model.asked_once
            if query.read is model.edge_evidence:
                try:
                    reply, _pair = await self._read_retained_edges(model, frame, before_write=before_write)
                except UnansweredError:
                    continue  # the pair is a setting, so it may go unanswered
                fresh.update(reply.fields)
                continue
            required = (
                frozenset({Read.FIRMWARE.value, Read.HARDWARE.value})
                if identity
                else operations.required_fields(model, query.read)
            )
            previous_total = self.identity.physical_ic_count
            while True:
                (event,) = await self._exchange.send(
                    [frame], self.identity.current.pacing.read, required=required, before_write=before_write
                )
                if answered(event) or ask_once:
                    break
                if query.read is Read.PROTOCOL_ID and self.identity.protocol_advertised:
                    break
                if poll:
                    self._yield_poll()
                await self._exchange.missed_read(query.read)
            if isinstance(event, Reply):
                if event.output_counts:
                    if self._output_reply is None:
                        self._previous_total = previous_total
                    self._output_reply = event
                fresh.update(event.fields)
        return fresh

    async def _read_retained_edges(
        self, m: Resolved, query: bytes, *, before_write: Callable[[], None] | None = None
    ) -> tuple[Reply, bytes]:
        (reply,) = await self._exchange.send([query], m.pacing.read, before_write=before_write)
        if isinstance(reply, Reply) and isinstance(pair := reply.fields.get("retained_edge_pair"), bytes):
            return reply, pair
        raise UnansweredError("relative brightness needs a fresh complete edge reply")

    async def _cancel_light_count(self, m: Resolved) -> None:
        with suppress(BleakError, TimeoutError, RejectedError, UnansweredError):
            await self._exchange.send([intents.cancel_light_count(m)], m.pacing.reply)
