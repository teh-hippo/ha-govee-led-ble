"""Fades and put-back order of a lamp with separate light sources."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

type _Rgb = tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class SourceCommands:
    fade: Callable[[str, int, tuple[_Rgb, ...]], list[bytes]]
    fades: Mapping[str, str]  # Studio's name for each fade and the source it targets
    restore_order: tuple[int, ...]  # part numbers, in the order a put-back switches them
