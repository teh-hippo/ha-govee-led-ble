"""Layered templates whose colours are edited in groups."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import NamedTuple

from .layered_presets import LayeredPreset
from .music import Rgb


class GroupedFamily(NamedTuple):
    groups: tuple[tuple[str, int], ...]
    palettes: tuple[tuple[Rgb, ...], ...]
    targets: tuple[tuple[int, ...], ...]
    control: str
    minimum: int
    default: int
    saved_scene: int
    directions: int = 2
    set_low: bool = False


@dataclass(frozen=True)
class GroupedTemplates:
    menu: Mapping[int, tuple[str, GroupedFamily, int]]  # ID to name, family and direction within that family
    seeds: Callable[[int], tuple[LayeredPreset, ...]]  # the untouched templates at a light count
    max_colours: int
