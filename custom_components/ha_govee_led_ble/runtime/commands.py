"""Intent to frames to sent writes to the declared confirmation evidence, plus recovery after (re)connect."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable, Hashable, Iterable, Mapping
from contextlib import asynccontextmanager

from bleak.exc import BleakError

from ..models.vocab import ACK, IDENTITY_READS, Evidence, IdentityUnknownError, IdentityValue, Model, Read, setup_needs
from ..protocol.transport import A1_PREFIX, A3_PREFIX
from . import intents, status
from .identity import Identity
from .intents import Intent, Query
from .link import Link
from .state import DeviceState
from .status import Ack, FieldKey, Reply, ReplyKey

_LOGGER = logging.getLogger(__name__)
_READS_PER_CHECK = 2  # a mismatch earns one re-read, never acceptance
# The reference's limit: more unanswered queries in a row than this end the link.
MISSES_BEFORE_DROP = 10
_UPLOADS = (A3_PREFIX, A1_PREFIX)  # the transfers whose last frame the lamp acknowledges for the whole upload


class RejectedError(Exception):
    """The device acknowledged a write with a failure status."""


class UnansweredError(TimeoutError):
    """The lamp left too many queries in a row unanswered, so the link was ended."""


class Commands:
    """One operation at a time per device. The first request starts at once; queued requests for the
    same control are skipped when a newer one arrives before their turn, so the latest wins."""

    def __init__(self, model: Model, link: Link, identity: Identity, state: DeviceState) -> None:
        self.model, self.link, self.identity, self.state = model, link, identity, state
        self._lock = asyncio.Lock()
        self._latest: dict[Hashable, object] = {}
        self._waiters: dict[ReplyKey, asyncio.Future[Ack | Reply | None]] = {}
        self._writes = 0
        self._misses = 0  # unanswered queries in a row; any reply resets it
        self._recovery: asyncio.Task[None] | None = None
        self._state_due = self._segments_due = 0.0  # monotonic times the slower reads are next due
        self._reread = False  # the lamp reported a power change: read everything at the next poll
        # Every state-changing request takes appearance ownership; reads never do.
        self.generation = 0

    def _reported(self, key: FieldKey) -> object:
        value = self.state.value(key)
        return self.state.remembered.get(key) if value is None else value

    def observe(self, event: Ack | Reply) -> None:
        if (waiter := self._waiters.pop(event.key, None)) is not None and not waiter.done():
            waiter.set_result(event)

    def reset(self) -> None:
        """The subscription ended: complete every pending wait without a reply."""
        for waiter in self._waiters.values():
            if not waiter.done():
                waiter.set_result(None)
        self._waiters.clear()

    async def submit(self, intent: Intent) -> int:
        """Run an intent; returns the ownership generation it took (unchanged for a read)."""
        if not isinstance(intent, Query):
            self.generation += 1
        owned = self.generation
        intent = intents.complete(intent, self._reported)
        m, steps = self._build(intent)  # refuse before requesting or sending anything
        values = self._fields(m, intent)
        generations = self.state.request(values)
        key = _control(intent)
        token = self._latest[key] = object()
        try:
            async with self._lock:
                if self._latest.get(key) is token:
                    writes = None
                    started = time.monotonic()
                    try:
                        async with self._session():
                            writes = self._writes
                            ready = time.monotonic()
                            await self._execute(m, steps, generations, values)
                        _LOGGER.debug(
                            "%s: %s took %.2fs (%.2fs before its first write)",
                            self.link.address,
                            type(intent).__name__,
                            time.monotonic() - started,
                            ready - started,
                        )
                    except BaseException:
                        if writes in (None, self._writes):
                            self.state.withdraw(generations)  # nothing reached the device
                        raise
        finally:
            if self._latest.get(key) is token:
                del self._latest[key]
        return owned

    async def refresh(self) -> None:
        """The routine poll. A new connection reads everything, identity too: a firmware update reboots the lamp,
        which ends the link. A held one reads what is due, and everything once power changed outside the integration."""
        async with self._lock, self.link.session() as new:
            if new:
                await self.recover(identity=True)
            elif not self.identity.missing:
                await self.read(self._identity_queries(needed=False), once=True)
                if self._reread or await self._power_changed(self._due()):
                    await self.recover(identity=False, settings=True)
        self.state.settle()

    async def recover(self, *, identity: bool, settings: bool = False) -> None:
        """Re-query identity when asked, then state in the form the identity gives. Nothing is inferred."""
        if identity:
            await self.read(self._identity_queries(needed=True))
            await self.read(self._identity_queries(needed=False), once=True)
        if self.identity.missing:
            return  # the layout of state replies is not known yet; readiness reports what is missing
        now = time.monotonic()
        self._reread = False
        changed = await self._power_changed(self._agreed(lambda m: self._state_reads(m, segments=True)))
        self._state_due = now + self.identity.current.pacing.state_poll
        self._segments_due = now + self.identity.current.pacing.segment_poll
        # Settings change only by command: read them on a new link, and after power changed outside the integration.
        if identity or settings or changed:
            await self.read(self._agreed(lambda m: [Query(read) for read in m.setting_reads]))

    def _identity_queries(self, *, needed: bool) -> list[Query]:
        """The version reads setup waits for, or the still unknown ones only some actions need: those are asked
        once per connection and poll, and an unanswered one leaves just those actions waiting."""
        wanted = setup_needs(self.model)
        return [
            Query(read)
            for read in IDENTITY_READS
            if read in self.model.status.reads
            and (IdentityValue(read) in wanted) == needed
            and (needed or IdentityValue(read) not in self.identity.known)
        ]

    def power_changed_outside(self) -> None:
        """As after a poll that saw power change: everything is read at the next poll."""
        self._reread = True

    def _due(self) -> list[Query]:
        """Power on every poll; brightness and mode, then the segment pages, when their clocks come round."""
        now, pacing = time.monotonic(), self.identity.current.pacing
        state, segments = now >= self._state_due, now >= self._segments_due
        if state:
            self._state_due = now + pacing.state_poll
        if segments:
            self._segments_due = now + pacing.segment_poll
        queries = self._agreed(lambda m: self._state_reads(m, segments=segments))
        return queries if state else [query for query in queries if query.read in (Read.POWER, Read.SEGMENTS)]

    def _state_reads(self, m: Model, *, segments: bool) -> list[Query]:
        reads = m.status.reads
        queries = [Query(read) for read in (Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE) if read in reads]
        if segments and Read.SEGMENTS in reads:
            queries += [Query(Read.SEGMENTS, group) for group in _groups(m, range(1, m.commands.segments + 1))]
        return queries

    def _agreed(self, queries: Callable[[Model], list[Query]]) -> list[Query]:
        """The reads every identity the lamp may still have makes alike, and reads alike; the rest wait for it."""
        current = self.identity.current
        made = [{query: _read(m, query) for query in queries(m)} for m in self.identity.resolution.candidates]
        return [query for query in queries(current) if all(read.get(query) == _read(current, query) for read in made)]

    async def _power_changed(self, queries: list[Query]) -> bool:
        """Read the queries; whether the lamp reports a power state other than the one last observed."""
        before = self.state.field("power").observed
        fresh = await self.read(queries)
        return before is not None and "power" in fresh and fresh["power"] != before

    def cancel(self) -> None:
        if self._recovery is not None:
            self._recovery.cancel()

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[bool]:
        """The command first; a new link recovers state afterwards, outside the caller, so the service call returns
        once the command lands."""
        async with self.link.session() as new:
            yield new
            if new and (self._recovery is None or self._recovery.done()):
                # Not started eagerly: the call's next command takes the free lock first, so recovery follows the call.
                self._recovery = self.link.hass.async_create_task(
                    self._recover_after(), "govee state recovery", eager_start=False
                )

    async def _recover_after(self) -> None:
        """Queued behind the lock, so waiting commands go first; a link closed meanwhile is not reopened for it."""
        try:
            async with self._lock:
                if not self.link.connected:
                    return  # the next session is new and recovers then
                async with self.link.session():
                    await self.recover(identity=True)  # the command opened this link
        except (BleakError, TimeoutError) as err:
            _LOGGER.debug("%s: state recovery failed: %s", self.link.address, err)

    async def _execute(
        self,
        m: Model,
        steps: list[tuple[Intent, list[bytes]]],
        generations: dict[FieldKey, int],
        values: Mapping[FieldKey, object],
    ) -> None:
        for step, frames in steps:
            keys = self._fields(m, step).keys()
            await self._execute_step(m, step, frames, {k: generations[k] for k in keys}, {k: values[k] for k in keys})

    def _build(self, intent: Intent) -> tuple[Model, list[tuple[Intent, list[bytes]]]]:
        """The intent's frames, when the whole operation is the same whatever the rules still waiting for identity
        decide: the writes, the replies they draw, the fields requested and what confirms them. Otherwise the intent
        waits for that value (IdentityUnknownError); the rest of the device keeps working."""
        resolution = self.identity.resolution
        steps = intents.steps(intent)
        built: list[tuple[object, Model]] = []
        for model in resolution.candidates:
            try:
                outcome: object = tuple(self._operation(model, step) for step in steps)
            except ValueError as error:
                outcome = str(error)
            if all(outcome != other for other, _model in built):
                built.append((outcome, model))
        if len(built) > 1:
            raise IdentityUnknownError(resolution.pending[0][1])
        ((outcome, model),) = built
        if isinstance(outcome, str):
            raise ValueError(outcome)
        return model, [(step, list(intents.frames(model, step))) for step in steps]

    def _operation(self, m: Model, step: Intent) -> tuple[object, ...]:
        frames = intents.frames(m, step)
        values = self._fields(m, step)
        evidence = intents.evidence(m, step)
        checks = tuple(_read(m, query) for query in _checks(m, evidence, values))
        keys = tuple(status.reply_keys(m, frames))
        return tuple(frames), keys, tuple(values.items()), evidence, checks, _upload_acked(m, step)

    async def _execute_step(
        self,
        m: Model,
        intent: Intent,
        frames: list[bytes],
        generations: dict[FieldKey, int],
        values: Mapping[FieldKey, object],
    ) -> None:
        try:
            events = await self._send(frames, m.pacing.reply, uploads_acknowledged=_upload_acked(m, intent))
        except RejectedError, UnansweredError:
            self.state.withdraw(generations)  # nothing started it
            raise
        acks = [event for event in events if isinstance(event, Ack)]
        if any(not ack.ok for ack in acks):
            self.state.withdraw(generations)
            raise RejectedError(f"{m.sku} refused {type(intent).__name__}")
        acknowledged = bool(acks) and len(acks) == sum(key is not None for key in status.reply_keys(m, frames))
        if acknowledged:
            self.state.delivered(values)
        evidence = intents.evidence(m, intent)
        if evidence is None:
            return
        if evidence == ACK:
            if acknowledged:
                self.state.confirm(generations)
            return
        queries = _checks(m, evidence, values)
        # A mismatch earns one re-read, never acceptance; without a matching fresh reply the value stays requested.
        try:
            for _attempt in range(_READS_PER_CHECK):
                fresh = await self.read(queries)
                if all(key in fresh and self.state.matches(key, value, fresh[key]) for key, value in values.items()):
                    self.state.confirm(generations)
                    return
        except UnansweredError:
            return  # the write was sent; the value stays requested until the next connection reads it

    async def read(self, queries: list[Query], *, once: bool = False) -> dict[FieldKey, object]:
        """Send queries and return the fields their replies carried. As in the reference, an unanswered query is
        sent again until it is answered; too many misses in a row end the link, so setup or the next poll retries.
        Sent `once`, an unanswered query is left unanswered."""
        # Queries use the identity read so far: the declared model reads identity itself.
        sends = [(query, frame) for query in queries for frame in intents.frames(self.identity.current, query)]
        fresh: dict[FieldKey, object] = {}
        for query, frame in sends:
            while (event := (await self._send([frame], self.identity.current.pacing.read))[0]) is None and not once:
                self._misses += 1
                if self._misses > MISSES_BEFORE_DROP:
                    self._misses = 0
                    await self.link.release()
                    raise UnansweredError(f"no reply to its {query.read.replace('_', ' ')} query")
            if isinstance(event, Reply):
                fresh.update(event.fields)
        return fresh

    async def _send(
        self, frames: list[bytes], wait: float, *, uploads_acknowledged: bool = False
    ) -> list[Ack | Reply | None]:
        """Write frames in order, each waiting up to `wait` seconds for its own reply, registered before the write.
        Where uploads are acknowledged, nothing after an upload goes out until the lamp accepts it."""
        loop = asyncio.get_running_loop()
        events: list[Ack | Reply | None] = []
        for frame, key in zip(frames, status.reply_keys(self.identity.current, frames), strict=True):
            waiter = None
            if key is not None:
                waiter = self._waiters[key] = loop.create_future()
            try:
                sent = time.monotonic()
                await self.link.write(frame)
                self._writes += 1
                event = None
                if waiter is not None:
                    try:
                        async with asyncio.timeout(wait):
                            event = await waiter
                    except TimeoutError:
                        pass
                if event is not None:
                    self._misses = 0
                _LOGGER.debug(
                    "%s: frame %s answered=%s in %.2fs",
                    self.link.address,
                    frame.hex(),
                    event is not None,
                    time.monotonic() - sent,
                )
            finally:
                if key is not None and self._waiters.get(key) is waiter:
                    del self._waiters[key]
            events.append(event)
            if uploads_acknowledged and key is not None and key[1] in _UPLOADS and key[0] == "ack":
                if event is None:
                    raise UnansweredError("the lamp did not acknowledge the upload")
                if isinstance(event, Ack) and not event.ok:
                    raise RejectedError("the lamp refused the upload")
            if (delay := self.identity.current.pacing.write_delay) > 0:
                await asyncio.sleep(delay)
        return events

    def _fields(self, m: Model, intent: Intent) -> dict[FieldKey, object]:
        """The field values an intent requests, in the form replies report them."""
        cmd = m.commands
        every = range(1, cmd.segments + 1)
        match intent:
            case intents.Power(on):
                return {"power": on}
            case intents.Brightness(percent):  # what the lamp will report back
                return {"brightness": cmd.brightness_reply(cmd.brightness(percent))}
            case intents.Colour(rgb):
                return {("colour", n): rgb for n in every}
            case intents.ColourTemp(kelvin):
                return {("colour", n): cmd.kelvin(kelvin)[0] for n in every}
            case intents.SegmentColour(groups):
                return {("colour", n): rgb for segments, rgb in groups for n in segments}
            case intents.SegmentBrightness(segments, percent):
                return {("level", n): cmd.brightness(percent) for n in segments}
            case intents.SegmentColourTemp(segments, kelvin):
                return {("colour", n): cmd.kelvin(kelvin)[0] for n in segments}
            case intents.PartPower(key, on):
                return {("part", intents.lamp_part(m, key).enable): on}
            case intents.Scene(key) if m.scenes is not None and (found := m.scenes.by_name.find(key)) is not None:
                return {"mode": ("scene", m.scenes.selector(found[1]))}
            case intents.MusicIntent(slug) if m.music is not None:
                code = next((mode.code for mode in m.music.modes if mode.slug == slug), None)
                return {"mode": ("music", code)} if code is not None else {}
            case intents.SetRegister(register, value):
                return {register.value: value}
            case intents.VideoIntent(slug) if m.video is not None:
                return {"mode": ("video", intents.video_source(m, slug)), **intents.setting_fields(m, intent)}
            case intents.WhiteBalance() | intents.EdgeBrightness() | intents.BlankScreen():
                return intents.setting_fields(m, intent)
            case _ if isinstance(intent, intents.DREAMVIEW_INTENTS):
                return intents.setting_fields(m, intent)
            case intents.PaintDiy() | intents.PaletteDiy() | intents.LayeredEffect():
                mode = intents.started(m, intent)
                return {"mode": mode} if mode is not None else {}
        return {}


def _upload_acked(m: Model, intent: Intent) -> bool:
    return (intents.CAPS.get(type(intent)) or intents.effect_kind(intent)) in m.upload_acks


def _groups(m: Model, segments: Iterable[int]) -> list[int]:
    size = m.status.segment_group_size
    return sorted({(n - 1) // size + 1 for n in segments})


def _checks(m: Model, evidence: Evidence | None, values: Mapping[FieldKey, object]) -> list[Query]:
    """The reads that confirm a write, when a read does."""
    if evidence is None or evidence == ACK:
        return []
    if evidence == Read.SEGMENTS:
        return [
            Query(Read.SEGMENTS, group) for group in _groups(m, (key[1] for key in values if isinstance(key, tuple)))
        ]
    return [Query(evidence)]


def _read(m: Model, query: Query) -> tuple[object, ...]:
    """How a model asks a query and reads its reply: the frames, and for segment pages their layout."""
    layout = (m.status.segment_query, m.status.segment_group_size) if query.read == Read.SEGMENTS else ()
    return tuple(intents.frames(m, query)), layout


def _control(intent: Intent) -> Hashable:
    """Requests for the same control coalesce; RGB and Kelvin are one colour control."""
    match intent:
        case intents.Colour() | intents.ColourTemp():
            return "colour"
        case intents.SegmentColour(groups):
            return "segment_colour", tuple(segments for segments, _rgb in groups)
        case intents.SegmentColourTemp(segments):
            return "segment_colour", (segments,)
        case intents.SegmentBrightness(segments):
            return "segment_level", segments
        case intents.PartPower(key):
            return "part", key
        case intents.SetRegister(register):
            return "register", register
    return type(intent).__name__
