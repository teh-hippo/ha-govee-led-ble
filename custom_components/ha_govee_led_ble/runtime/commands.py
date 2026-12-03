"""Intent to frames to sent writes to the declared confirmation evidence, plus recovery after (re)connect."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Hashable, Iterable, Mapping
from contextlib import asynccontextmanager

from bleak.exc import BleakError

from ..models.catalogue import scenes
from ..models.vocab import ACK, Model, Read, effective
from . import intents, status
from .identity import Identity
from .intents import Intent, Query
from .link import Link
from .state import DeviceState
from .status import Ack, FieldKey, Reply, ReplyKey

_LOGGER = logging.getLogger(__name__)


class RejectedError(Exception):
    """The device acknowledged a write with a failure status."""


class Commands:
    """One operation at a time per device. The first request starts at once; queued requests for the
    same control are skipped when a newer one arrives before their turn, so the latest wins."""

    def __init__(self, model: Model, link: Link, identity: Identity, state: DeviceState) -> None:
        self.model, self.link, self.identity, self.state = model, link, identity, state
        self._lock = asyncio.Lock()
        self._latest: dict[Hashable, object] = {}
        self._waiters: dict[ReplyKey, asyncio.Future[Ack | Reply | None]] = {}
        self._writes = 0
        self._recovery: asyncio.Task[None] | None = None
        # Every state-changing request takes appearance ownership; reads never do.
        self.generation = 0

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
        values = self._fields(intent)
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
                            await self._execute(intent, generations, values)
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
        """The routine poll: identity is re-read every time, so a firmware change shows within one poll."""
        async with self._lock, self.link.session():
            reads = self.model.status.reads
            await self.read([Query(read) for read in (Read.FIRMWARE, Read.HARDWARE) if read in reads])
            await self.recover()
        self.state.settle()

    async def recover(self) -> None:
        """Re-query state. Nothing is inferred."""
        reads = self.model.status.reads
        state = [Query(read) for read in (Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE) if read in reads]
        if Read.SEGMENTS in reads:
            state += [Query(Read.SEGMENTS, group) for group in self._groups(range(1, self.model.commands.segments + 1))]
        await self.read(state)

    def cancel(self) -> None:
        if self._recovery is not None:
            self._recovery.cancel()

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[bool]:
        """Identity first (the frames depend on the revision), then the command; a new link recovers state afterwards,
        outside the caller, so the service call returns once the command lands."""
        async with self.link.session() as new:
            await self.read([Query(read) for read in self.identity.missing])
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
                    await self.recover()
        except (BleakError, TimeoutError) as err:
            _LOGGER.debug("%s: state recovery failed: %s", self.link.address, err)

    async def _execute(
        self, intent: Intent, generations: dict[FieldKey, int], values: Mapping[FieldKey, object]
    ) -> None:
        revision = self.identity.revision
        frames = intents.frames(self.model, revision, intent)
        events = await self._send(frames, effective(self.model, revision).pacing.reply)
        acks = [event for event in events if isinstance(event, Ack)]
        if any(not ack.ok for ack in acks):
            self.state.withdraw(generations)
            raise RejectedError(f"{self.model.sku} refused {type(intent).__name__}")
        acknowledged = bool(acks) and len(acks) == sum(key is not None for key in status.reply_keys(self.model, frames))
        if acknowledged:
            self.state.delivered(values)
        cap = intents.CAPS.get(type(intent))
        evidence = self.model.confirm.get(cap) if cap is not None else None
        if evidence is None:
            return
        if evidence == ACK:
            if acknowledged:
                self.state.confirm(generations)
            return
        queries = [Query(evidence)]
        if evidence == Read.SEGMENTS:
            segments = (key[1] for key in values if isinstance(key, tuple))
            queries = [Query(evidence, group) for group in self._groups(segments)]
        # A mismatch earns one re-read, never acceptance; without a matching fresh reply the value stays requested.
        for _attempt in range(2):
            fresh = await self.read(queries)
            if all(key in fresh and self.state.matches(key, value, fresh[key]) for key, value in values.items()):
                self.state.confirm(generations)
                return

    async def read(self, queries: list[Query]) -> dict[FieldKey, object]:
        """Send queries and return the fields their replies carried; missing replies are not an error."""
        if not queries:
            return {}
        revision = self.identity.revision
        frames = [frame for query in queries for frame in intents.frames(self.model, revision, query)]
        fresh: dict[FieldKey, object] = {}
        for event in await self._send(frames, effective(self.model, revision).pacing.read):
            if isinstance(event, Reply):
                fresh.update(event.fields)
        return fresh

    async def _send(self, frames: list[bytes], timeout: float) -> list[Ack | Reply | None]:
        """Write frames in order, each paced behind its own reply, registered before the write."""
        pacing = effective(self.model, self.identity.revision).pacing
        loop = asyncio.get_running_loop()
        events: list[Ack | Reply | None] = []
        for frame, key in zip(frames, status.reply_keys(self.model, frames), strict=True):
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
                        async with asyncio.timeout(timeout):
                            event = await waiter
                    except TimeoutError:
                        pass
                _LOGGER.debug(
                    "%s: frame %s answered=%s in %.2fs",
                    self.link.address,
                    frame[:2].hex(),
                    event is not None,
                    time.monotonic() - sent,
                )
            finally:
                if key is not None and self._waiters.get(key) is waiter:
                    del self._waiters[key]
            events.append(event)
            if pacing.write_delay:
                await asyncio.sleep(pacing.write_delay)
        return events

    def _groups(self, segments: Iterable[int]) -> list[int]:
        size = self.model.status.segment_group_size
        return sorted({(n - 1) // size + 1 for n in segments})

    def _fields(self, intent: Intent) -> dict[FieldKey, object]:
        """The field values an intent requests, in the form replies report them."""
        m = effective(self.model, self.identity.revision)
        cmd = m.commands
        every = range(1, cmd.segments + 1)
        match intent:
            case intents.Power(on):
                return {"power": on}
            case intents.Brightness(percent):
                return {"brightness": cmd.brightness(percent)}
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
            case intents.Scene(key) if m.scenes is not None and key in (catalogue := scenes(m.scenes.catalogue)):
                return {"mode": ("scene", catalogue[key].code)}
            case intents.MusicIntent(slug) if m.music is not None:
                codes = [mode.code for mode in m.music.modes if mode.slug == slug]
                return {"mode": ("music", codes[0])} if codes else {}
            case intents.PaintDiy(code=code) | intents.PaletteDiy(code=code):
                return {"mode": ("diy", code)}
            case intents.LayeredEffect(code=code):
                return {"mode": ("scene", code)}
        return {}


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
    return type(intent).__name__
