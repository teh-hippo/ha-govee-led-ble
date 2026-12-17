"""Bounded, payload-free runtime evidence, with opt-in wire evidence for safe replies."""

import asyncio
import logging
import time
from collections import deque
from contextvars import ContextVar, Token
from dataclasses import dataclass

from ..protocol.transport import BYTE_INDEX_UPLOAD_PREFIX, FRAME_SIZE, xor_checksum
from ..protocol.writers.effect_bodies import Subtype
from .encryption import SessionError, SessionReason

_LOGGER = logging.getLogger(__package__.rpartition(".")[0])
_LIMIT = 96
_UPLOAD_ACK_STATUS_END: dict[int, int] = {Subtype.layered_effect: 4, Subtype.palette_diy: 3}
_STATUS_BYTES = {0, 1}

type Value = int | str | bool | None
type Event = dict[str, Value]


@dataclass
class CommandTrace:
    sequence: int
    command: str
    stage: str = "prepare"
    first_failure: Event | None = None
    finished: bool = False


class Trace:
    def __init__(self) -> None:
        self._events: deque[Event] = deque(maxlen=_LIMIT)
        self._sequence = 0
        self._active: ContextVar[CommandTrace | None] = ContextVar("govee_command_trace", default=None)
        self._last_success: Event | None = None
        self._first_failure: Event | None = None

    def begin(self, connection: int, command: str) -> Token[CommandTrace | None]:
        token = self._active.set(CommandTrace(self._sequence + 1, command))
        self.record(connection, "command_start")
        return token

    def stage(self, name: str) -> None:
        if (active := self._active.get()) is not None:
            active.stage = name

    def end(
        self, token: Token[CommandTrace | None], connection: int, outcome: str, error: BaseException | None = None
    ) -> None:
        active = self._active.get()
        if (
            outcome == "unconfirmed"
            and active is not None
            and active.first_failure is not None
            and active.first_failure["outcome"] == "reset"
        ):
            outcome = "reset"
        if outcome == "success":
            self._last_success = self.record(connection, "command_end", outcome=outcome)
        else:
            self.failure(connection, "command_end", outcome, error)
        if outcome != "success" and active is not None and active.first_failure is not None:
            first = active.first_failure
            self._first_failure = (
                {**first, "exception": type(error).__name__}
                if error is not None and first["exception"] is None and first["outcome"] == outcome
                else first
            )
        if active is not None:
            active.finished = True
        self._active.reset(token)

    def attribution(self) -> Event:
        active = self._active.get()
        if active is not None and not active.finished:
            return {"operation": active.sequence, "command": active.command, "stage": active.stage}
        return {}

    def record(self, connection: int, event: str, **fields: Value) -> Event:
        return self.record_event(connection, event, **(self.attribution() | fields))

    def record_event(self, connection: int, event: str, **fields: Value) -> Event:
        """Callbacks run outside the request context. Only a matched waiter identifies their operation."""
        self._sequence += 1
        entry: Event = {
            "sequence": self._sequence,
            "t_ns": time.monotonic_ns(),
            "connection": connection,
            "event": event,
        }
        entry.update(fields)
        self._events.append(entry)
        _LOGGER.debug("Runtime trace: %s", entry)
        return entry

    def failure(
        self, connection: int, event: str, outcome: str, error: BaseException | None = None, **fields: Value
    ) -> None:
        entry = self.record(
            connection, event, outcome=outcome, exception=type(error).__name__ if error is not None else None, **fields
        )
        if (active := self._active.get()) is not None and not active.finished:
            if active.first_failure is None:
                active.first_failure = entry
        else:
            self._first_failure = entry

    def notification(self, connection: int, frame: bytes) -> None:
        fields: Event = {"length": len(frame)}
        if _LOGGER.isEnabledFor(logging.DEBUG) and _safe_reply(frame):
            fields["response_hex"] = frame.hex()
        self.record_event(connection, "notification", **fields)

    def snapshot(self) -> dict[str, list[Event] | Event | bool | None]:
        debug = _LOGGER.isEnabledFor(logging.DEBUG)

        def visible(event: Event) -> Event:
            return {key: value for key, value in event.items() if debug or key != "response_hex"}

        return {
            "debug_enabled": debug,
            "events": [visible(event) for event in self._events],
            "last_success": visible(self._last_success) if self._last_success is not None else None,
            "first_failure": visible(self._first_failure) if self._first_failure is not None else None,
        }


def _safe_reply(frame: bytes) -> bool:
    if (
        len(frame) != FRAME_SIZE
        or frame[0] != BYTE_INDEX_UPLOAD_PREFIX
        or (end := _UPLOAD_ACK_STATUS_END.get(frame[1])) is None
    ):
        return False
    # Unknown prefixes, tails and malformed replies must not surface as raw bytes.
    return (
        all(value in _STATUS_BYTES for value in frame[2:end])
        and not any(frame[end:-1])
        and xor_checksum(frame[:-1]) == frame[-1]
    )


def exception_outcome(error: BaseException) -> str:
    if isinstance(error, asyncio.CancelledError):
        return "cancelled"
    if isinstance(error, SessionError) and error.reason is SessionReason.SESSION_RESET:
        return "reset"
    return "error"
