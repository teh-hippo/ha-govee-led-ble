"""Exchange ordered frames and correlate replies on one subscription."""

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from ..models.versions import parse
from ..models.vocab import (
    ACK,
    COUNT_READS,
    LayeredReply,
    Read,
)
from ..protocol.transport import (
    BULK_PREFIX,
    BYTE_INDEX_UPLOAD_PREFIX,
    COMMAND_PREFIX,
    EARLY_UPLOAD_DELAY,
    EARLY_UPLOAD_PREFIX,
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
    EARLY_UPLOAD_PREFIX,
    WORD_INDEX_UPLOAD_PREFIX,
)


class DeviceCommandError(Exception):
    """A device operation failed."""


class RejectedError(DeviceCommandError):
    """The device acknowledged a write with a failure status."""


class UnansweredError(TimeoutError, DeviceCommandError):
    """The lamp left too many queries in a row unanswered, so the link was ended."""


class CalibrationUncertainError(UnansweredError):
    """The calibration may have started, but completion was not observed."""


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
        self._unanswered: dict[ReplyKey, int] = {}
        self.mutation_attempts = 0
        self.last_command = 0
        self._misses = 0

    @property
    def unresolved(self) -> set[ReplyKey]:
        return {key for key, generation in self._unanswered.items() if generation == self.link.generation}

    def observe(self, event: Ack | Reply) -> None:
        pending = self._waiters.pop(event.key, None)
        if pending is not None and pending.future.done():
            pending = None
        fields: Event = {"matched": pending is not None}
        if pending is not None:
            fields.update(pending.attribution)
        if isinstance(event, Ack):
            fields.update(prefix=event.key[1], subtype=event.key[2], ok=event.ok, template_ok=event.template_ok)
        self.link.trace.record_event(self.link.generation, ACK if isinstance(event, Ack) else "reply", **fields)
        if pending is not None:
            pending.future.set_result(event)
            if isinstance(event, Ack) and event.ok and pending.on_ack is not None:
                pending.on_ack()

    def reset(self) -> None:
        """The subscription ended: complete every pending wait without a reply."""
        for pending in self._waiters.values():
            if not pending.future.done():
                pending.future.set_result(None)
        self._waiters.clear()
        self._unanswered.clear()

    @contextmanager
    def waiting(self, key: ReplyKey) -> Iterator[asyncio.Future[Ack | Reply | None]]:
        waiter = self._register_waiter(key)
        try:
            yield waiter
        finally:
            self._waiters.pop(key, None)

    async def wait_for_identity_reply(self, read: Read, frame: bytes, interval: float) -> None:
        key = (read.value, 0)
        with self.waiting(key) as waiter:
            while not waiter.done() and self.link.connected:
                await self.link.write(frame)
                await asyncio.wait((waiter,), timeout=interval)
                if not waiter.done():
                    await self.missed_read(read)
            if not waiter.done() or not isinstance(waiter.result(), Reply):
                raise UnansweredError(f"disconnected waiting for {read}")
            self._misses = 0

    async def missed_read(self, read: Read) -> None:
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

    def _arm(
        self, key: ReplyKey | None, on_ack: Callable[[], None] | None
    ) -> asyncio.Future[Ack | Reply | None] | None:
        if key is None:
            return None
        if self._unanswered.get(key) == self.link.generation:
            raise UnansweredError("an earlier command may still answer on this subscription")
        waiter = self._register_waiter(key, on_ack)
        domain, prefix, *detail = key
        self.link.trace.record(
            self.link.generation,
            "waiter_armed",
            prefix=prefix if domain == ACK else None,
            subtype=detail[0] if domain == ACK else None,
        )
        return waiter

    async def _unanswered_reply(self, key: ReplyKey | None, *, retire: bool) -> None:
        if retire:
            await self.link.release()
        elif key is not None and key[:2] == (ACK, COMMAND_PREFIX) and self.link.connected:
            self._unanswered[key] = self.link.generation

    async def write(self, frame: bytes) -> None:
        if frame[0] not in (QUERY_PREFIX, BULK_PREFIX):
            # A backend interrupted during the write may already have transmitted it.
            self.mutation_attempts += 1
            if frame[0] not in _UPLOAD_PREFIXES:
                self.last_command = self.mutation_attempts
        await self.link.write(frame)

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

    async def send(
        self,
        frames: list[bytes],
        wait: float,
        *,
        ack_each: bool = False,
        on_ack: Callable[[], None] | None = None,
        keys: tuple[ReplyKey | None, ...] | None = None,
        upload_reply: LayeredReply = "status",
        retire_unanswered: bool = False,
        activation: bool = False,
        required: frozenset[FieldKey] = frozenset(),
    ) -> list[Ack | Reply | None]:
        """Write frames in order, each waiting up to `wait` seconds for its own reply, registered before the write.
        Nothing after an upload goes out until the lamp accepts it."""
        events: list[Ack | Reply | None] = []
        keys = keys if keys is not None else tuple(status.reply_keys(self.identity.current, frames))
        for index, (frame, key) in enumerate(zip(frames, keys, strict=True)):
            previous = frames[index - 1][0] if index else None
            follows_upload = previous in _UPLOAD_PREFIXES and frame[0] == COMMAND_PREFIX
            if frame[0] == EARLY_UPLOAD_PREFIX or (follows_upload and previous == EARLY_UPLOAD_PREFIX):
                await asyncio.sleep(EARLY_UPLOAD_DELAY)
            elif previous == BYTE_INDEX_UPLOAD_PREFIX and (
                interval := self.identity.current.pacing.byte_index_upload_interval
            ):
                await asyncio.sleep(interval)
            if frame[0] not in (QUERY_PREFIX, BULK_PREFIX):
                self.link.trace.stage(
                    "upload"
                    if frame[0] in _UPLOAD_PREFIXES
                    else "activation"
                    if activation or follows_upload
                    else "send"
                )
            waiter = self._arm(key, on_ack)
            asking = frame[0] == BULK_PREFIX
            upload_ack = key is not None and key[0] == ACK and key[1] in _UPLOAD_PREFIXES
            event = None
            try:
                if asking:
                    self._bulk.ask(True)
                await self.write(frame)
                event = await self._wait_for_reply(waiter, wait)
                if upload_reply == "prefix_status" and upload_ack and isinstance(event, Ack):
                    event = Ack(event.key, event.template_ok is True)
                self._trace_reply(event, waiter, frame[0], index)
                if (
                    required
                    and isinstance(event, Reply)
                    and not required <= (event.fields.keys() | event.identity.keys())
                ):
                    self.link.trace.failure(
                        self.link.generation, "wait_ended", "unconfirmed", reason="incomplete_reply"
                    )
                    event = None
                if answered(event):
                    self._misses = 0
            finally:
                if asking:
                    self._bulk.ask(False)
                if key is not None:
                    self._waiters.pop(key, None)
                if event is None:
                    await self._unanswered_reply(key, retire=upload_ack or retire_unanswered)
            events.append(event)
            if ack_each and key is not None and key[0] == ACK:
                if isinstance(event, Ack) and not event.ok:
                    raise RejectedError("the lamp refused the command")
                if event is None and index < len(frames) - 1:
                    raise UnansweredError("the lamp did not acknowledge the command")
            if upload_ack:
                if event is None:
                    raise UnansweredError("the lamp did not acknowledge the upload")
                if isinstance(event, Ack) and not event.ok:
                    raise RejectedError("the lamp refused the upload")
        return events

    @staticmethod
    async def _wait_for_reply(waiter: asyncio.Future[Ack | Reply | None] | None, wait: float) -> Ack | Reply | None:
        if waiter is None:
            return None
        try:
            async with asyncio.timeout(wait):
                return await waiter
        except TimeoutError:
            return None


def answered(event: Ack | Reply | None) -> bool:
    """An unreadable version cannot establish device identity."""
    return event is not None and not (
        isinstance(event, Reply)
        and any(parse(v) is None for k, v in event.identity.items() if k not in (*COUNT_READS, Read.PROTOCOL_ID))
    )
