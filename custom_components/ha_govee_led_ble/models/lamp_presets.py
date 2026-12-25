"""Lamp-owned inventories are independent of the Home Assistant effect library."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from ..protocol.converters import KelvinRange, Rgb
from .catalogue import Scene
from .scenes import Scenes


@dataclass(frozen=True, slots=True)
class SegmentColours:
    colours: tuple[Rgb, ...]


type PresetValue = Rgb | int | SegmentColours | Scene


@dataclass(frozen=True, slots=True)
class LampPreset:
    description: Mapping[str, object]
    kind: int
    payload: bytes


@dataclass(frozen=True, slots=True)
class DevicePresets:
    limit: int
    request: Callable[[tuple[Any, ...]], bytes | None]  # the next query after these replies; None once complete
    decode: Callable[[str, tuple[Any, ...]], tuple[LampPreset, ...]]  # from the lamp's own schema
    add: Callable[[PresetValue], tuple[LampPreset, list[bytes]]]
    reorder: Callable[[tuple[LampPreset, ...]], list[bytes]]
    delete: Callable[[LampPreset, int], list[bytes]]


@dataclass(frozen=True, slots=True)
class PresetEdit:
    colour: Rgb | int | SegmentColours | None = None
    order: tuple[int, ...] | None = None
    remove: int | None = None
    scene: str | None = None

    def prepare(
        self,
        presets: DevicePresets,
        current: tuple[LampPreset, ...],
        white: KelvinRange,
        segments: int,
        scenes: Scenes | None,
    ) -> tuple[tuple[LampPreset, ...], list[bytes]]:
        if sum(value is not None for value in (self.colour, self.order, self.remove, self.scene)) != 1:
            raise ValueError("Choose one lamp preset operation")
        value: PresetValue | None = self.colour
        if self.scene is not None:
            if not scenes or not (scene := scenes.by_name.get(self.scene.casefold())) or not scenes.accepts(scene):
                raise ValueError("Unknown lamp scene")
            value = scene
        if value is not None:
            if len(current) >= presets.limit:
                raise ValueError("Lamp preset inventory is full")
            if isinstance(self.colour, int) and not white.low <= self.colour <= white.high:
                raise ValueError("White temperature outside the lamp range")
            if isinstance(self.colour, SegmentColours) and len(self.colour.colours) != segments:
                raise ValueError("Supply one colour per installed segment")
            record, frames = presets.add(value)
            if any(item.description == record.description for item in current):
                raise ValueError("Lamp preset already exists")
            return (*current, record), frames
        if self.order is not None:
            if sorted(self.order) != list(range(1, len(current) + 1)):
                raise ValueError("Expected every preset position exactly once")
            ordered = tuple(current[index - 1] for index in self.order)
            return ordered, [] if ordered == current else presets.reorder(ordered)
        if self.remove is None or not 1 <= self.remove <= len(current):
            raise ValueError("Unknown lamp preset position")
        index = self.remove - 1
        return current[:index] + current[index + 1 :], presets.delete(current[index], index)
