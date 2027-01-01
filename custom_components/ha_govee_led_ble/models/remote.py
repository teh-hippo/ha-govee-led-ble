"""A lamp's own handheld remote: once the lamp has paired one, only that remote controls the light."""

from collections.abc import Callable
from dataclasses import dataclass

from .status import OnReading


@dataclass(frozen=True, slots=True, kw_only=True)
class Remote:
    query: Callable[[], bytes]  # whether a remote is paired
    write: Callable[[bool], bytes]  # True: wait for a button on the remote; False: forget the remote
    leave: Callable[[], bytes]  # ends a pairing nobody completed
    read_paired: OnReading  # the value the query's reply carries
    notice_paired: OnReading  # the value the lamp reports unasked
    notice_failed: OnReading  # whether that value says the request failed
    unanswered: bool | None  # what no answer to the query means: None where it says nothing
    wait: float  # seconds the user has to press a button on the remote
    enabled_default: bool
