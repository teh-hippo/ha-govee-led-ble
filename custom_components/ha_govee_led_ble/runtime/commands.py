"""Intent to frames to sent writes to the declared confirmation evidence, plus recovery after (re)connect."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable, Hashable, Iterable, Mapping
from contextlib import asynccontextmanager, suppress

from bleak.exc import BleakError

from ..models.versions import parse
from ..models.vocab import ACK, IDENTITY_READS, Clock, ConnectRead, Evidence, Model, Read, Reread
from ..protocol.transport import A1_PREFIX, A3_PREFIX, A4_PREFIX, BULK_PREFIX, BulkAssembly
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
_UPLOADS = (
    A3_PREFIX,
    A1_PREFIX,
    A4_PREFIX,
)  # the transfers whose last frame the lamp acknowledges for the whole upload


class RejectedError(Exception):
    """The device acknowledged a write with a failure status."""


class UnansweredError(TimeoutError):
    """The lamp left too many queries in a row unanswered, so the link was ended."""


class Commands:
    """One operation at a time per device. The first request starts at once; queued requests for the
    same control are skipped when a newer one arrives before their turn, so the latest wins."""

    def __init__(self, model: Model, link: Link, identity: Identity, state: DeviceState, bulk: BulkAssembly) -> None:
        self.model, self.link, self.identity, self.state = model, link, identity, state
        self._bulk = bulk
        self._lock = asyncio.Lock()
        self._latest: dict[Hashable, object] = {}
        self._waiters: dict[ReplyKey, asyncio.Future[Ack | Reply | None]] = {}
        self._writes = 0
        self._misses = 0  # unanswered queries in a row; any readable reply resets it
        self._recovery: asyncio.Task[None] | None = None
        self._state_due = self._segments_due = 0.0  # monotonic times the slower reads are next due
        self._reread = False  # the lamp reported a power change: read everything at the next poll
        # Who made the last state-changing request, sent or not; reads never change it. None: Home Assistant.
        self.owner: object = None
        self.saved: intents.Saved = intents.unsaved  # the lamp's saved defaults, given by whoever owns them

    def observe(self, event: Ack | Reply) -> None:
        if (waiter := self._waiters.pop(event.key, None)) is not None and not waiter.done():
            waiter.set_result(event)

    def reset(self) -> None:
        """The subscription ended: complete every pending wait without a reply."""
        for waiter in self._waiters.values():
            if not waiter.done():
                waiter.set_result(None)
        self._waiters.clear()

    async def submit(self, intent: Intent, owner: object = None, *, when: Callable[[], bool] | None = None) -> bool:
        """Run an intent for its owner, who now owns the light's appearance unless it is a read; whether the lamp
        confirmed every value it asked for."""
        if not isinstance(intent, Query) and owner is None:
            self.owner = None
        mode = self.state.value("mode")
        intent = intents.complete(intent, self.state.reported, self.saved)
        m = self.identity.current
        steps = self._built(m, intent)  # refused before anything is sent
        values = self._values(m, intent, steps)
        generations = self.state.request(values)
        key = _control(intent)
        token = self._latest[key] = object()
        sent = False
        ok = False
        try:
            async with self._lock:
                if self._latest.get(key) is token and (when is None or when()):
                    if not isinstance(intent, Query):
                        self.owner = owner
                    sent = True
                    writes = None
                    started = time.monotonic()
                    try:
                        async with self._session() as new:
                            writes = self._writes
                            if new:  # the lamp may have changed while disconnected: read who it is, then build again
                                await self._read_identity()
                                m = self.identity.current
                                steps = [(step, list(intents.frames(m, step))) for step, _frames in steps]
                                if (fresh := self._values(m, intent, steps)) != values:
                                    values, generations = fresh, self.state.request(fresh)
                            ready = time.monotonic()
                            ok = await self._execute(m, intent, steps, generations, values)
                            current = self.identity.current
                            if also := intents.also_changed(current, intent, mode):
                                await self.read([query for read in also for query in self._queries(current, read)])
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
                else:
                    self.state.withdraw(generations)
        finally:
            if self._latest.get(key) is token:
                del self._latest[key]
        return sent and ok

    def check(self, intent: Intent) -> None:
        """Build an intent as `submit` would, sending nothing: raises what it would refuse."""
        self._built(self.identity.current, intents.complete(intent, self.state.reported, self.saved))

    def _built(self, m: Model, intent: Intent) -> list[tuple[Intent, list[bytes]]]:
        every = intents.steps(m, intent, self.state.reported, self.saved)
        return [(step, list(intents.frames(m, step))) for step in every]

    async def refresh(self) -> None:
        """The routine poll. A new connection reads everything, identity first, as the reference does: a firmware
        update reboots the lamp, which ends the link. A held one reads what is due, and everything once power changed
        outside the integration."""
        async with self._lock, self.link.session() as new:
            if new:
                await self.recover(identity=True)
            elif not self.identity.missing and (self._reread or await self._rereads(self._due())):
                await self.recover(identity=False, settings=True)
        self.state.settle()

    async def recover(self, *, identity: bool, settings: bool = False) -> None:
        """Read the model's connect reads in their order, identity first, as the reference does on a new link; with
        identity already read, just the rest. Nothing is inferred."""
        before = self.state.field("power").observed
        fresh: dict[FieldKey, object] = {}
        done: set[Read] = set()
        while (step := self._next_connect_read(done, identity=identity)) is not None:
            done.add(step.read)
            if self.identity.missing and step.read not in IDENTITY_READS:
                return  # the layout of state replies is not known yet; readiness reports what is missing
            fresh |= await self.read(self._queries(self.identity.current, step.read), once=step.optional)
        if self.identity.missing:
            return
        m = self.identity.current
        now = time.monotonic()
        self._reread = False
        self._state_due = now + m.pacing.state_poll
        self._segments_due = now + m.pacing.segment_poll
        # Settings change only by command: read them on a new link, and after power changed outside the integration.
        if identity or settings or self._power_changed(before, fresh):
            await self.read([Query(read) for read in m.setting_reads])

    async def _read_identity(self) -> None:
        """The connect reads that say who the lamp is, in their order."""
        for step in self.identity.model.status.connect:
            if step.read in IDENTITY_READS:
                await self.read(self._queries(self.identity.current, step.read), once=step.optional)

    def _next_connect_read(self, done: set[Read], *, identity: bool) -> ConnectRead | None:
        """The next connect read not yet made: the declared model's while identity is read, then its rules' outcome's
        (rules never change the identity reads, so the order holds across the switch)."""
        return next(
            (
                step
                for step in self.identity.current.status.connect
                if step.read not in done and (identity or step.read not in IDENTITY_READS)
            ),
            None,
        )

    def power_changed_outside(self) -> None:
        """As after a poll that saw power change: everything is read at the next poll, where the model says so."""
        self._reread = Reread.POWER_CHANGED_OUTSIDE in self.identity.current.status.reread_on

    def _due(self) -> list[Query]:
        """What the model polls whose clock has come round: power on every poll by default; brightness and mode, then
        the segment pages, when their clocks do."""
        m = self.identity.current
        now, pacing = time.monotonic(), m.pacing
        due = {Clock.EVERY_POLL}
        if now >= self._state_due:
            self._state_due = now + pacing.state_poll
            due.add(Clock.STATE)
        if now >= self._segments_due:
            self._segments_due = now + pacing.segment_poll
            due.add(Clock.SEGMENTS)
        return [query for step in m.status.polled if step.clock in due for query in self._queries(m, step.read)]

    @staticmethod
    def _queries(m: Model, read: Read) -> list[Query]:
        if read is Read.SEGMENTS and Read.SEGMENTS not in m.status.bulk:
            return [Query(Read.SEGMENTS, group) for group in _groups(m, range(1, m.commands.segments + 1))]
        return [Query(read)]

    async def _rereads(self, queries: list[Query]) -> bool:
        """Read the queries; whether they show an event after which the model reads everything again: power other
        than last observed."""
        before = self.state.field("power").observed
        return self._power_changed(before, await self.read(queries))

    def _power_changed(self, before: object, fresh: Mapping[FieldKey, object]) -> bool:
        """Whether fresh replies show power changed outside the integration, where the model reads everything again."""
        changed = before is not None and "power" in fresh and fresh["power"] != before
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
                    await self.recover(identity=False, settings=True)  # the command opened this link, reading identity
        except (BleakError, TimeoutError) as err:
            _LOGGER.debug("%s: state recovery failed: %s", self.link.address, err)

    async def _execute(
        self,
        m: Model,
        intent: Intent,
        steps: list[tuple[Intent, list[bytes]]],
        generations: dict[FieldKey, int],
        values: Mapping[FieldKey, object],
    ) -> bool:
        covered: set[FieldKey] = set()
        confirmed = True
        try:
            for step, frames in steps:
                # A step answers for the values it leaves as the request's: not one a later step replaces.
                keys = [key for key, value in self._fields(m, step).items() if values[key] == value]
                owned = {k: generations[k] for k in keys}
                confirmed = await self._execute_step(m, step, frames, owned, {k: values[k] for k in keys}) and confirmed
                covered.update(keys)
        except BaseException:
            self.state.withdraw({k: generations[k] for k in values.keys() - covered})  # what was never sent
            raise
        if rest := values.keys() - covered:  # what the request's own evidence shows, such as the effect it left
            evidence = intents.evidence(m, intent)
            confirmed = (
                await self._confirm(m, evidence, {k: generations[k] for k in rest}, {k: values[k] for k in rest})
                and confirmed
            )
        return confirmed

    async def _execute_step(
        self,
        m: Model,
        intent: Intent,
        frames: list[bytes],
        generations: dict[FieldKey, int],
        values: Mapping[FieldKey, object],
    ) -> bool:
        ack_each = isinstance(intent, intents.SetLightCount)
        writes = self._writes
        try:
            events = await self._send(
                frames,
                m.pacing.reply,
                uploads_acknowledged=_upload_acked(m, intent),
                ack_each=ack_each,
            )
        except RejectedError as err:
            # Frame 0 (`start`) refused means calibration mode was never entered.
            if ack_each and self._writes > writes + 1 and self.link.connected:
                await self._cancel_light_count(m)
            self.state.withdraw(generations)  # nothing started it
            raise err
        except UnansweredError:
            if ack_each and self._writes > writes and self.link.connected:
                await self._cancel_light_count(m)
            self.state.withdraw(generations)  # nothing started it
            raise
        except BaseException:
            if ack_each and self._writes > writes and self.link.connected:
                await self._cancel_light_count(m)
                self.state.withdraw(generations)
            raise
        acks = [event for event in events if isinstance(event, Ack)]
        if any(not ack.ok for ack in acks):
            self.state.withdraw(generations)
            raise RejectedError(f"{m.sku} refused {type(intent).__name__}")
        if isinstance(intent, intents.Scene):
            self.state.scene = intent.key
        acknowledged = bool(acks) and len(acks) == sum(key is not None for key in status.reply_keys(m, frames))
        if acknowledged:
            self.state.delivered(values)
        evidence = intents.evidence(m, intent)
        if evidence == ACK:
            if acknowledged:
                self.state.confirm(generations)
            return acknowledged
        confirmed = await self._confirm(m, evidence, generations, values)
        if ack_each and not confirmed and self.link.connected:
            await self._cancel_light_count(m)
        return confirmed

    async def _confirm(
        self, m: Model, evidence: Evidence | None, generations: dict[FieldKey, int], values: Mapping[FieldKey, object]
    ) -> bool:
        """Read what confirms a write. A mismatch earns one re-read, never acceptance; without a matching fresh reply
        the value stays requested."""
        if evidence is None or evidence == ACK or not values:
            return True
        queries = _checks(m, evidence, values)
        try:
            for _attempt in range(_READS_PER_CHECK):
                fresh = await self.read(queries)
                if all(key in fresh and self.state.matches(key, value, fresh[key]) for key, value in values.items()):
                    self.state.confirm(generations)
                    return True
        except UnansweredError:
            return False  # the write was sent; the value stays requested until the next connection reads it
        return False

    async def read(self, queries: list[Query], *, once: bool = False) -> dict[FieldKey, object]:
        """Send queries and return the fields their replies carried. As in the reference, an unanswered query is
        sent again until it is answered; too many misses in a row end the link, so setup or the next poll retries.
        Sent `once`, an unanswered query is left unanswered."""
        # Queries use the identity read so far: the declared model reads identity itself.
        sends = [(query, frame) for query in queries for frame in intents.frames(self.identity.current, query)]
        fresh: dict[FieldKey, object] = {}
        for query, frame in sends:
            required = _combined(self.identity.current, query.read)
            while (
                not _answered(
                    event := (await self._send([frame], self.identity.current.pacing.read, required=required))[0]
                )
                and not once
            ):
                self._misses += 1
                if self._misses > MISSES_BEFORE_DROP:
                    self._misses = 0
                    await self.link.release()
                    raise UnansweredError(f"no reply to its {query.read.replace('_', ' ')} query")
            if isinstance(event, Reply):
                fresh.update(event.fields)
        return fresh

    async def _cancel_light_count(self, m: Model) -> None:
        with suppress(BleakError, TimeoutError, RejectedError, UnansweredError):
            await self._send([intents.cancel_light_count(m)], m.pacing.reply)

    async def _send(
        self,
        frames: list[bytes],
        wait: float,
        *,
        uploads_acknowledged: bool = False,
        ack_each: bool = False,
        required: frozenset[FieldKey] = frozenset(),
    ) -> list[Ack | Reply | None]:
        """Write frames in order, each waiting up to `wait` seconds for its own reply, registered before the write.
        Where uploads are acknowledged, nothing after an upload goes out until the lamp accepts it."""
        loop = asyncio.get_running_loop()
        events: list[Ack | Reply | None] = []
        for index, (frame, key) in enumerate(
            zip(frames, status.reply_keys(self.identity.current, frames), strict=True)
        ):
            waiter = None
            if key is not None:
                waiter = self._waiters[key] = loop.create_future()
            asking = frame[0] == BULK_PREFIX
            try:
                if asking:
                    self._bulk.ask(True)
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
                if required and isinstance(event, Reply) and not required <= event.fields.keys():
                    event = None  # a combined reply without everything asked of it
                if _answered(event):
                    self._misses = 0
                _LOGGER.debug(
                    "%s: frame %s answered=%s in %.2fs",
                    self.link.address,
                    frame.hex(),
                    event is not None,
                    time.monotonic() - sent,
                )
            finally:
                if asking:
                    self._bulk.ask(False)
                if key is not None and self._waiters.get(key) is waiter:
                    del self._waiters[key]
            events.append(event)
            if ack_each and key is not None and key[0] == "ack":
                if isinstance(event, Ack) and not event.ok:
                    raise RejectedError("the lamp refused the command")
                if event is None and index < len(frames) - 1:
                    raise UnansweredError("the lamp did not acknowledge the command")
            if uploads_acknowledged and key is not None and key[1] in _UPLOADS and key[0] == "ack":
                if event is None:
                    raise UnansweredError("the lamp did not acknowledge the upload")
                if isinstance(event, Ack) and not event.ok:
                    raise RejectedError("the lamp refused the upload")
            if (delay := self.identity.current.pacing.write_delay) > 0:
                await asyncio.sleep(delay)
        return events

    def _values(self, m: Model, intent: Intent, steps: list[tuple[Intent, list[bytes]]]) -> dict[FieldKey, object]:
        """What a request leaves the lamp reporting: each step's values, the later one where two name the same, and
        for putting back the static appearance, the static mode the effect is left for."""
        values = {key: value for step, _frames in steps for key, value in self._fields(m, step).items()}
        if isinstance(intent, intents.PutBack) and intent.snapshot.effect is None and Read.COLOUR_MODE in m.reads:
            values["mode"] = ("static", None)
        return values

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
            case intents.SetRegister(register, value):
                return {register.value: value}
            case intents.SetLightCount(count):
                return {Read.PHYSICAL_IC_COUNT.value: count}
            case intents.VideoIntent() if m.video is not None:
                return {"mode": intents.leaves(m, intent), **intents.setting_fields(m, intent)}
            case intents.WhiteBalance() | intents.EdgeBrightness() | intents.BlankScreen():
                return intents.setting_fields(m, intent)
            case _ if isinstance(intent, intents.DREAMVIEW_INTENTS):
                return intents.setting_fields(m, intent)
        mode = intents.leaves(m, intent)
        return {} if mode is None else {"mode": mode}


def _upload_acked(m: Model, intent: Intent) -> bool:
    return (intents.capability(intent) or intents.effect_kind(intent)) in m.upload_acks


def _groups(m: Model, segments: Iterable[int]) -> list[int]:
    size = m.status.page_size
    return sorted({(n - 1) // size + 1 for n in segments})


def _checks(m: Model, evidence: Evidence | None, values: Mapping[FieldKey, object]) -> list[Query]:
    """The reads that confirm a write, when a read does."""
    if evidence is None or evidence == ACK:
        return []
    if evidence == Read.SEGMENTS and Read.SEGMENTS not in m.status.bulk:
        return [
            Query(Read.SEGMENTS, group) for group in _groups(m, (key[1] for key in values if isinstance(key, tuple)))
        ]
    return [Query(evidence)]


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


def _combined(m: Model, read: Read) -> frozenset[FieldKey]:
    """What a combined read must carry to count as answered: the mode, and every segment it was asked for."""
    if not m.status.bulk or read not in (Read.COLOUR_MODE, Read.BULK_STATUS):
        return frozenset()
    segments = {("colour", n) for n in range(1, m.commands.segments + 1)} if Read.SEGMENTS in m.status.bulk else set()
    return frozenset({"mode", *segments})


def _answered(event: Ack | Reply | None) -> bool:
    """A reply, and any version it carries is one that can be read: an unreadable version is no answer."""
    return event is not None and not (
        isinstance(event, Reply)
        and any(parse(v) is None for k, v in event.identity.items() if k != Read.PHYSICAL_IC_COUNT)
    )
