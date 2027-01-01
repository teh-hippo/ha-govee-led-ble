"""Lamp-owned inventories are independent of the Home Assistant effect library."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..protocol.converters import KelvinRange, Rgb
from ..protocol.transport import Upload
from ..protocol.writers.effect_bodies import SpeedPage
from .editing import RefusedValueError
from .upload_terms import UploadTerms


@dataclass(frozen=True, slots=True)
class SegmentColours:
    colours: tuple[Rgb, ...]


@dataclass(frozen=True, slots=True)
class StoredScene:
    code: int
    upload: Upload | None  # what playing it sends before its code


type PresetValue = Rgb | int | SegmentColours | StoredScene


@dataclass(frozen=True, slots=True)
class LampPreset:
    description: Mapping[str, object]
    kind: int
    payload: bytes


@dataclass(frozen=True, slots=True)
class StoredSpeed:
    """How a preset keeps a scene's speed, where that differs from playing it."""

    unmoved: int  # the speed of a scene whose speed was never chosen
    compose: Callable[[bytes, Sequence[SpeedPage], int | None], Upload]  # a composed scene's body at a speed


@dataclass(frozen=True, slots=True)
class DevicePresets:
    request: Callable[[tuple[Any, ...]], bytes | None]  # the next query after these replies; None once complete
    decode: Callable[[str, tuple[Any, ...]], tuple[LampPreset, ...]]  # from the lamp's own schema
    add: Callable[[tuple[LampPreset, ...], PresetValue], tuple[tuple[LampPreset, ...], list[bytes]]]
    reorder: Callable[[tuple[LampPreset, ...], tuple[LampPreset, ...]], list[bytes]]  # current, then wanted
    delete: Callable[[tuple[LampPreset, ...], int], list[bytes]]
    upload: UploadTerms = field(kw_only=True)  # an edit's
    combined: bool = field(kw_only=True)  # answered in the frames that otherwise carry combined status
    speed: StoredSpeed | None = None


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
        white: KelvinRange | None,  # None: the lamp has no white control
        swatches: KelvinRange | None,  # the whites a picked colour is stored as, on a lamp that does that
        segments: int,
        scene: Callable[[str], StoredScene],
    ) -> tuple[tuple[LampPreset, ...], list[bytes]]:
        if sum(value is not None for value in (self.colour, self.order, self.remove, self.scene)) != 1:
            raise ValueError("Choose one lamp preset operation")
        value: PresetValue | None = self.colour
        if self.scene is not None:
            value = scene(self.scene.casefold())
        if swatches and isinstance(self.colour, tuple) and (swatch := swatches.kelvin_of(self.colour)):
            value = swatch
        if value is not None:
            if isinstance(self.colour, int) and white is None:
                raise RefusedValueError("The lamp has no white control")
            if isinstance(self.colour, int) and white and not white.low <= self.colour <= white.high:
                raise RefusedValueError(f"White temperature must be {white.low} to {white.high} K")
            if isinstance(self.colour, SegmentColours) and len(self.colour.colours) != segments:
                raise ValueError("Supply one colour per installed segment")
            updated, frames = presets.add(current, value)
            descriptions = [item.description for item in updated]
            if any(description in descriptions[:index] for index, description in enumerate(descriptions)):
                raise ValueError("Lamp preset already exists")
            return updated, frames
        if self.order is not None:
            if sorted(self.order) != list(range(1, len(current) + 1)):
                raise ValueError("Expected every preset position exactly once")
            ordered = tuple(current[index - 1] for index in self.order)
            return ordered, [] if ordered == current else presets.reorder(current, ordered)
        if self.remove is None or not 1 <= self.remove <= len(current):
            raise ValueError("Unknown lamp preset position")
        index = self.remove - 1
        return current[:index] + current[index + 1 :], presets.delete(current, index)
