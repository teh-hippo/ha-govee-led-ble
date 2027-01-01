"""Exchange ordered frames and correlate replies on one subscription.

The lamp answers in order and carries no transaction ID.  A request owns the next answer of its kind; an answer that
arrives after its request stopped waiting is still owed, so it is dropped when it comes and the next request of that
kind waits for it first.  Only consecutive misses on the same link count towards its retry limit."""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass

from ..models.geometry import Geometry
from ..models.upload_terms import UploadTerms
from ..models.vocab import (
    ACK,
    ReadName,
)
from ..protocol.transport import (
    BULK_PREFIX,
    BYTE_INDEX_UPLOAD_PREFIX,
    COMMAND_PREFIX,
    COUNTED_UPLOAD_PREFIX,
    QUERY_PREFIX,
    WORD_INDEX_UPLOAD_PREFIX,
    BulkAssembly,
)
from . import status
from .identity import Identity
from .link import Link
from .status import Ack, FieldKey, Reply, ReplyKey
from .trace import Event

MAX_CONSECUTIVE_MISSES = 10
_UPLOAD_PREFIXES = (
    BYTE_INDEX_UPLOAD_PREFIX,
    COUNTED_UPLOAD_PREFIX,
    WORD_INDEX_UPLOAD_PREFIX,
)


def _upload_ack(key: ReplyKey | None) -> bool:
    return key is not None and key[0] == ACK and key[1] in _UPLOAD_PREFIXES


class DeviceCommandError(Exception):
    """A device operation failed."""


class RejectedError(DeviceCommandError):
    """The device acknowledged a write with a failure status."""


class UnansweredError(TimeoutError, DeviceCommandError):
    """The lamp left too many queries in a row unanswered, so the link was ended."""


class CalibrationUncertainError(UnansweredError):
    """The calibration may have started, but completion was not observed."""


class LampOffError(DeviceCommandError):
    """The lamp takes this only while it is on."""


@dataclass(slots=True)
class _UploadProgress:
    packets: int
    first: float = 0.0  # when its first packet was due out
    unanswered: bool = False  # packets went out and no answer has come


@dataclass(frozen=True, slots=True)
class Played:
    refused: bool  # the lamp refused at least one message
    answered: bool  # every answer owed came


@dataclass(frozen=True, slots=True)
class _Waiter:
    future: asyncio.Future[Ack | Reply | None]
    attribution: Event
    on_ack: Callable[[], None] | None


class Exchange:
    def __init__(self, link: Link, identity: Identity, bulk: BulkAssembly) -> None:
        self.link = link
        self.identity = identity
        self._bulk = bulk
        self._waiters: dict[ReplyKey, _Waiter] = {}
        self._owed: dict[ReplyKey, int] = {}
        self._owed_generation = 0
        self._settled: dict[ReplyKey, asyncio.Future[None]] = {}
        self._played: list[Ack | Reply] | None = None  # answers to messages being played, as they are paid
        self._owed_before_play: dict[ReplyKey, int] = {}  # answers owed when playing began; they are paid first
        self.mutation_attempts = 0
        self.last_command = 0
        self._misses = 0
        self._miss_generation = 0
        self._guard: Callable[[], None] | None = None

    @contextmanager
    def choosing(self, generation: int) -> Iterator[None]:
        """Every write inside goes out only while the rules chosen at `generation` still apply."""
        previous, self._guard = self._guard, self.identity.guard(generation)
        try:
            yield
        finally:
            self._guard = previous

    def observe(self, event: Ack | Reply) -> bool:
        """Return whether a current waiter will handle this event."""
        late = self._pay(event.key)
        if late and self._played is not None:
            if earlier := self._owed_before_play.get(event.key):
                self._owed_before_play[event.key] = earlier - 1
            else:
                self._played.append(event)
        pending = None if late else self._waiters.pop(event.key, None)
        if pending is not None and pending.future.done():
            pending = None
        fields: Event = {"matched": pending is not None, "late": late}
        if pending is not None:
            fields.update(pending.attribution)
        if isinstance(event, Ack):
            fields.update(prefix=event.key[1], subtype=event.key[2], ok=event.ok, template_ok=event.template_ok)
        self.link.trace.record_event(self.link.generation, ACK if isinstance(event, Ack) else "reply", **fields)
        if pending is not None:
            pending.future.set_result(event)
            if isinstance(event, Ack) and event.ok and pending.on_ack is not None:
                pending.on_ack()
        return pending is not None

    def reset(self) -> None:
        """The subscription ended: complete every pending wait without a reply; nothing more is owed."""
        for pending in self._waiters.values():
            if not pending.future.done():
                pending.future.set_result(None)
        self._waiters.clear()
        self._forgive()

    def _forgive(self) -> None:
        self._owed.clear()
        for settled in self._settled.values():
            if not settled.done():
                settled.set_result(None)
        self._settled.clear()

    def _debts(self) -> dict[ReplyKey, int]:
        """Answers owed on this link; a closed link owes nothing, even when it closed on purpose."""
        if self._owed and (self._owed_generation != self.link.generation or not self.link.connected):
            self._forgive()
        return self._owed

    def _owe(self, key: ReplyKey) -> None:
        if self.link.connected:
            debts = self._debts()
            self._owed_generation = self.link.generation
            debts[key] = debts.get(key, 0) + 1

    def _retire(self, key: ReplyKey, waiter: asyncio.Future[Ack | Reply | None]) -> None:
        """Stop waiting; an answer that has not come is still owed."""
        pending = self._waiters.get(key)
        if pending is None or pending.future is not waiter:
            return  # its answer came, or the subscription ended
        del self._waiters[key]
        if waiter.cancelled() or not waiter.done():  # a wait that gives up cancels its future
            self._owe(key)

    def _pay(self, key: ReplyKey) -> bool:
        if not (debt := self._debts().get(key)):
            return False
        if debt > 1:
            self._owed[key] = debt - 1
        else:
            del self._owed[key]
            if (settled := self._settled.pop(key, None)) is not None and not settled.done():
                settled.set_result(None)
        return True

    async def _paid(self, key: ReplyKey, wait: float) -> asyncio.Future[None] | None:
        """Wait for owed answers.  Returns the wait that ran out, or None once nothing is owed."""
        if key not in self._debts():
            return None
        settled = self._settled.get(key)
        if settled is None:
            settled = self._settled[key] = asyncio.get_running_loop().create_future()
        try:
            async with asyncio.timeout(wait):
                await asyncio.shield(settled)
        except TimeoutError:
            return settled
        return None

    async def _settle(self, key: ReplyKey, wait: float) -> None:
        """Wait for owed answers and give up those that do not come.  An unanswered upload owes none: `send` ends its
        link."""
        if (unpaid := await self._paid(key, wait)) is not None:
            self.link.trace.record_event(self.link.generation, "owed_answer_lost", count=self._owed.pop(key, 0))
            if self._settled.get(key) is unpaid:
                del self._settled[key]

    @asynccontextmanager
    async def waiting(self, key: ReplyKey, wait: float) -> AsyncIterator[asyncio.Future[Ack | Reply | None]]:
        """Wait for the next answer of a kind, owed answers first, while the caller writes what asks for it."""
        await self._settle(key, wait)
        waiter = self._register_waiter(key)
        try:
            yield waiter
        finally:
            self._retire(key, waiter)

    async def wait_for_identity_reply(self, read: ReadName, frame: bytes, interval: float) -> None:
        key = (read, 0)
        async with self.waiting(key, interval) as waiter:
            while not waiter.done() and self.link.connected:
                await self.link.write(frame)
                await asyncio.wait((waiter,), timeout=interval)
                if not waiter.done():
                    await self.missed_read(read)
            if not waiter.done() or not isinstance(waiter.result(), Reply):
                raise UnansweredError(f"disconnected waiting for {read}")
            self._misses = 0

    async def missed_read(self, read: ReadName) -> None:
        if self._miss_generation != self.link.generation:
            self._miss_generation = self.link.generation
            self._misses = 0
        self._misses += 1
        if self._misses > MAX_CONSECUTIVE_MISSES:
            self._misses = 0
            await self.link.release()
            raise UnansweredError(f"no reply to its {read.replace('_', ' ')} query")

    def _register_waiter(
        self, key: ReplyKey, on_ack: Callable[[], None] | None = None
    ) -> asyncio.Future[Ack | Reply | None]:
        waiter = asyncio.get_running_loop().create_future()
        self._waiters[key] = _Waiter(waiter, self.link.trace.attribution(), on_ack)
        return waiter

    async def _arm(
        self,
        key: ReplyKey | None,
        on_ack: Callable[[], None] | None,
        wait: float,
        before_write: Callable[[], None] | None,
        geometry: Geometry | None,
    ) -> asyncio.Future[Ack | Reply | None] | None:
        if key is not None:
            await self._settle(key, wait)
        if self._guard is not None:
            self._guard()
        if geometry is not None and self.identity.current.geometry != geometry:
            raise UnansweredError("installed geometry changed before write")
        if before_write is not None:
            before_write()
        if key is None:
            return None
        waiter = self._register_waiter(key, on_ack)
        domain, prefix, *detail = key
        self.link.trace.record(
            self.link.generation,
            "waiter_armed",
            prefix=prefix if domain == ACK else None,
            subtype=detail[0] if domain == ACK else None,
        )
        return waiter

    async def write(self, frame: bytes) -> None:
        if frame[0] not in (QUERY_PREFIX, BULK_PREFIX):
            # A backend interrupted during the write may already have transmitted it.
            self.mutation_attempts += 1
            if frame[0] not in _UPLOAD_PREFIXES:
                self.last_command = self.mutation_attempts
        await self.link.write(frame, guard=self._guard)

    def _trace_reply(
        self, event: Ack | Reply | None, waiter: asyncio.Future[Ack | Reply | None] | None, prefix: int, position: int
    ) -> None:
        trace, generation = self.link.trace, self.link.generation
        if event is None and waiter is not None:
            reset = not waiter.cancelled()
            trace.failure(
                generation,
                "wait_ended",
                "reset" if reset else "unconfirmed",
                reason="link_reset" if reset else "timeout",
                prefix=prefix,
                position=position,
            )
        elif isinstance(event, Ack) and not event.ok:
            trace.failure(generation, "wait_ended", "rejected", prefix=prefix, position=position)

    async def play(
        self,
        frames: list[bytes],
        gap: float,
        wait: float,
        *,
        keys: tuple[ReplyKey | None, ...],
        upload: UploadTerms | None,
        geometry: Geometry,
    ) -> Played:
        """Write frames in order, `gap` seconds after one another, stopping for no answer.  After the last, wait once,
        up to `wait` seconds, for the answers of its kind.  An answer that has still not come stays owed, so a later
        request of that kind waits for it first.  Answers owed from before are paid first and are not this run's."""
        if any(map(_upload_ack, keys)) and (upload is None or upload.reply is None):
            raise ValueError("an upload needs its lamp's terms")
        heard = self._played = []
        self._owed_before_play = dict(self._debts())
        owed = 0
        try:
            for frame, key in zip(frames, keys, strict=True):
                if self._guard is not None:
                    self._guard()
                if self.identity.current.geometry != geometry:
                    raise UnansweredError("installed geometry changed before write")
                self.link.trace.stage("upload" if frame[0] in _UPLOAD_PREFIXES else "send")
                if key is not None:
                    self._owe(key)
                    owed += 1
                await self.write(frame)
                await asyncio.sleep(gap)
            if (last := next((key for key in reversed(keys) if key is not None), None)) is not None:
                await self._paid(last, wait)
        finally:
            self._played = None
            self._owed_before_play = {}
        by_status = upload is not None and upload.reply == "prefix_status"

        def took(answer: Ack) -> bool:
            return answer.template_ok is True if by_status and _upload_ack(answer.key) else answer.ok

        refused = any(isinstance(event, Ack) and not took(event) for event in heard)
        return Played(refused, len(heard) == owed)

    async def send(
        self,
        frames: list[bytes],
        wait: float,
        *,
        ack_each: bool = False,
        on_ack: Callable[[], None] | None = None,
        keys: tuple[ReplyKey | None, ...] | None = None,
        upload: UploadTerms | None,
        activation: bool = False,
        required: frozenset[FieldKey] = frozenset(),
        before_write: Callable[[], None] | None = None,
        geometry: Geometry | None = None,
    ) -> list[Ack | Reply | None]:
        """Write frames in order, each waiting up to `wait` seconds for its own reply, registered before the write; an
        upload's answer has until the lamp's own deadline.  Nothing after an upload goes out until the lamp accepts it,
        and an upload left unanswered ends the link, so its late answer cannot be taken for another's.  The callbacks
        belong to the final frame."""
        events: list[Ack | Reply | None] = []
        keys = keys if keys is not None else tuple(status.reply_keys(self.identity.current, frames))
        if any(map(_upload_ack, keys)) and (upload is None or upload.reply is None):
            raise ValueError("an upload needs its lamp's terms")
        progress = _UploadProgress(sum(frame[0] in _UPLOAD_PREFIXES for frame in frames))
        try:
            for index, (frame, key) in enumerate(zip(frames, keys, strict=True)):
                uploading = frame[0] in _UPLOAD_PREFIXES
                follows_upload = index > 0 and frames[index - 1][0] in _UPLOAD_PREFIXES
                if uploading and not follows_upload:
                    progress.first = asyncio.get_running_loop().time()
                if upload is not None and upload.before_write_interval:
                    await asyncio.sleep(upload.before_write_interval)
                if frame[0] not in (QUERY_PREFIX, BULK_PREFIX):
                    starts = activation or (follows_upload and frame[0] == COMMAND_PREFIX)
                    self.link.trace.stage("upload" if uploading else "activation" if starts else "send")
                final = index == len(frames) - 1
                event = await self._exchange_one(
                    frame,
                    key,
                    wait,
                    index,
                    on_ack=on_ack if final else None,
                    before_write=before_write if final else None,
                    geometry=geometry,
                    required=required,
                    upload=upload,
                    progress=progress,
                )
                events.append(event)
                if ack_each and key is not None and key[0] == ACK:
                    if isinstance(event, Ack) and not event.ok:
                        raise RejectedError("the lamp refused the command")
                    if event is None and not final:
                        raise UnansweredError("the lamp did not acknowledge the command")
                if _upload_ack(key):
                    if event is None:
                        raise UnansweredError("the lamp did not acknowledge the upload")
                    if isinstance(event, Ack) and not event.ok:
                        raise RejectedError("the lamp refused the upload")
        finally:
            if progress.unanswered:
                self.link.abandon()
        return events

    async def _exchange_one(
        self,
        frame: bytes,
        key: ReplyKey | None,
        wait: float,
        position: int,
        *,
        on_ack: Callable[[], None] | None,
        before_write: Callable[[], None] | None,
        geometry: Geometry | None,
        required: frozenset[FieldKey],
        upload: UploadTerms | None,
        progress: _UploadProgress,
    ) -> Ack | Reply | None:
        """Write one frame and wait for its reply, if it has one."""
        asking = frame[0] == BULK_PREFIX
        event = waiter = None
        try:
            if asking:
                self._bulk.ask(True, frame[1])  # before settling, so an owed bulk answer is assembled and paid
            waiter = await self._arm(key, on_ack, wait, before_write, geometry)
            await self.write(frame)  # one that fails partway ends the link itself
            if frame[0] in _UPLOAD_PREFIXES:
                progress.unanswered = True
            if _upload_ack(key):
                last = asyncio.get_running_loop().time()
                wait = self.identity.current.upload_deadline.due(progress.packets, progress.first, last) - last
            event = await self._wait_for_reply(waiter, wait)
            if _upload_ack(key) and upload is not None and upload.reply == "prefix_status" and isinstance(event, Ack):
                event = Ack(event.key, event.template_ok is True)
            self._trace_reply(event, waiter, frame[0], position)
            if required and isinstance(event, Reply) and not required <= (event.fields.keys() | event.identity.keys()):
                self.link.trace.failure(self.link.generation, "wait_ended", "unconfirmed", reason="incomplete_reply")
                event = None
            if event is not None:
                self._misses = 0
        finally:
            if asking:
                self._bulk.ask(False)
            if key is not None and waiter is not None:
                if _upload_ack(key) and waiter.done() and not waiter.cancelled() and waiter.result() is not None:
                    progress.unanswered = False
                self._retire(key, waiter)
        return event

    @staticmethod
    async def _wait_for_reply(waiter: asyncio.Future[Ack | Reply | None] | None, wait: float) -> Ack | Reply | None:
        if waiter is None:
            return None
        try:
            async with asyncio.timeout(wait):
                return await waiter
        except TimeoutError:
            return None
