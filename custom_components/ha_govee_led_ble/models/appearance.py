"""A stored look whose light sources a lamp can switch and edit separately."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from .status import ReadName


@dataclass(frozen=True)
class SourceEdit:
    source: str
    enabled: bool
    brightness: int | None = None
    colour: tuple[int, int, int] | None = None


@dataclass(frozen=True, slots=True)
class LightSource:
    """One source, by the names `observe` reports it under. A source without a colour field has a fixed colour."""

    key: str
    brightness: str
    colour: str | None = None


@dataclass(frozen=True, slots=True)
class Appearance:
    sources: tuple[LightSource, ...]
    editable: Mapping[Any, object]  # what the lamp must report for an edit
    reads: tuple[ReadName, ...]  # these say so
    query: Callable[[], bytes]
    observe: Callable[[bytes], Mapping[str, object]]
    edit: Callable[[bytes, SourceEdit], bytes]
    activate: Callable[[bytes], list[bytes]]
    # Unreadable: edits change Home Assistant's copy, which starts as, and a rearranging action resets to, this.
    remembered: Callable[[], bytes] | None = None
