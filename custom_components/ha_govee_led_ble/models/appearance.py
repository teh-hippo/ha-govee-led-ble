"""A stored look whose light sources a lamp can switch and edit separately."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class SourceEdit:
    stars: bool
    enabled: bool
    brightness: int | None = None
    colour: tuple[int, int, int] | None = None


@dataclass(frozen=True, slots=True)
class Appearance:
    query: Callable[[], bytes]
    observe: Callable[[bytes], Mapping[str, object]]
    edit: Callable[[bytes, SourceEdit], bytes]
    activate: Callable[[bytes], list[bytes]]
