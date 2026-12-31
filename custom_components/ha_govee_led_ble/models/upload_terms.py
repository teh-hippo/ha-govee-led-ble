"""How a lamp takes uploads: the wait before each packet, the answer's form and how long the answer may take."""

from dataclasses import dataclass
from math import ceil
from typing import Literal

type LayeredReply = Literal["status", "prefix_status"]  # which byte of the acknowledgement holds the verdict


@dataclass(frozen=True, slots=True)
class UploadTerms:
    reply: LayeredReply | None  # the acknowledgement of its upload; None: this request uploads nothing
    before_write_interval: float  # seconds, before the first write and the start too


@dataclass(frozen=True, slots=True, kw_only=True)
class AfterLastPacket:
    """Each packet restarts the wait: `seconds`, and as long again for every `packets` of the whole request, its start
    command included."""

    seconds: float
    packets: int

    def due(self, packets: int, first: float, last: float) -> float:
        """When the answer is overdue, from when its first packet was due out and its last was written."""
        return last + ((packets + 1) // self.packets + 1) * self.seconds


@dataclass(frozen=True, slots=True, kw_only=True)
class FromFirstPacket:
    """One wait for the whole upload: `seconds` for every `packets`, or part of them."""

    seconds: float
    packets: int

    def due(self, packets: int, first: float, last: float) -> float:
        """When the answer is overdue, from when its first packet was due out and its last was written."""
        return first + ceil(packets / self.packets) * self.seconds


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadsAnswered:
    """How long an identity's reads may take, where that differs from the lamp's pacing."""

    seconds: float


type UploadDeadline = AfterLastPacket | FromFirstPacket
