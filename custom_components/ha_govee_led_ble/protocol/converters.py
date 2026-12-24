"""Shared converters from intent values to wire values. Models pick these by name."""

from collections.abc import Iterable
from dataclasses import dataclass

from . import load_generated_class

type Rgb = tuple[int, int, int]

RGB_WHITE: Rgb = (255, 255, 255)

PERCENT_MAX = 100
KELVIN_STEP = 100
PAIR_SIZE = 2
BarMask = load_generated_class("shared_values", "SharedValues").BarMask
_KELVIN_GRID_START = 1000

# Rendered companion for each Kelvin step from the start of the grid; values off the grid do not interpolate.
_KELVIN_RGB: dict[int, Rgb] = {
    _KELVIN_GRID_START + index * KELVIN_STEP: tuple(bytes.fromhex(rgb))  # type: ignore[misc]
    for index, rgb in enumerate(
        (
            "ff3300 ff4500 ff5200 ff5d00 ff6600 ff6f00 ff7600 ff7c00 ff8200 ff8700 "
            "ff8d0b ff921d ff9829 ff9d33 ffa23c ffa645 ffaa4d "
            "ffae54 ffb25b ffb662 ffb969 ffbd6f ffc076 ffc37c ffc682 ffc987 ffcb8d "
            "ffce92 ffd097 ffd39c ffd5a1 ffd7a6 ffd9ab ffdbaf ffddb4 ffdfb8 ffe1bc "
            "ffe2c0 ffe4c4 ffe5c8 ffe7cc ffe8d0 ffead3 ffebd7 ffedda ffeede ffefe1 "
            "fff0e4 fff1e7 fff3ea fff4ed fff5f0 fff6f3 fff7f7 fff8f8 fff9fb "
            "fff9fd fefaff fcf8ff faf7ff f7f5ff f5f4ff f3f3ff f1f1ff eff0ff "
            "eeefff eceeff eaedff e9ecff e7eaff e5e9ff e4e9ff e3e8ff e1e7ff e0e6ff "
            "dfe5ff dde4ff dce3ff dbe2ff dae2ff d9e1ff "
            "d8e0ff d7dfff d6dfff d5deff d4ddff d3ddff d2dcff d1dcff d0dbff cfdaff"
        ).split()
    )
}
_RGB_KELVIN_ALIASES: dict[Rgb, int] = {(255, 137, 18): 2000, (255, 209, 163): 4000}
_RGB_KELVIN = {rgb: kelvin for kelvin, rgb in _KELVIN_RGB.items()} | _RGB_KELVIN_ALIASES
_PALETTE_KELVIN: dict[Rgb, int] = {
    tuple(bytes.fromhex(rgb)): _KELVIN_GRID_START + index * KELVIN_STEP  # type: ignore[misc]
    for index, rgb in enumerate(
        (
            "ff3800 ff4700 ff5300 ff5d00 ff6500 ff6d00 ff7300 ff7900 ff7e00 ff8300 "
            "ff8912 ff8e21 ff932c ff9836 ff9d3f ffa148 ffa54f ffa957 ffad5e ffb165 "
            "ffb46b ffb872 ffbb78 ffbe7e ffc184 ffc489 ffc78f ffc994 ffcc99 ffce9f "
            "ffd1a3 ffd3a8 ffd5ad ffd7b1 ffd9b6 ffdbba ffddbe ffdfc2 ffe1c6 ffe3ca "
            "ffe4ce ffe6d2 ffe8d5 ffe9d9 ffebdc ffece0 ffeee3 ffefe6 fff0e9 fff2ec "
            "fff3ef fff4f2 fff5f5 fff6f8 fff8fb fff9fd fef9ff fcf7ff f9f6ff f7f5ff "
            "f5f3ff f3f2ff f0f1ff eff0ff edefff ebeeff e9edff e7ecff e6ebff e4eaff "
            "e3e9ff e1e8ff e0e7ff dee6ff dde6ff dce5ff dae4ff d9e3ff d8e3ff d7e2ff d6e1ff "
            "d4e1ff d3e0ff d2dfff d1dfff d0deff cfdfff cfdcff cedcff cdcdff ccdbff"
        ).split()
    )
}


@dataclass(frozen=True)
class PaletteTemperature:
    kelvin: int
    companion: Rgb


def temperature_tint(kelvin: int) -> Rgb | None:
    """Look up a mode report without applying picker or display limits."""
    return _KELVIN_RGB.get(kelvin)


def shown_rgb(rgb: Rgb, kelvin: int, preview: Rgb) -> Rgb:
    """The one colour a frame carries: the companion preview for a Kelvin write."""
    return preview if kelvin else rgb


def brightness_percent(percent: int) -> int:
    return max(0, min(PERCENT_MAX, percent))


@dataclass(frozen=True)
class BrightnessRegister:
    """A brightness register the lamp scales between `low` and `high`, for a 1..100 percentage."""

    low: int
    high: int
    _SPAN_EXTRA = 3  # the linear rule widens the span by three

    def to_wire(self, percent: int) -> int:
        if not 1 <= percent <= PERCENT_MAX:
            raise ValueError(f"brightness must be an integer from 1 to {PERCENT_MAX}")
        span = self.high - self.low + self._SPAN_EXTRA
        return (self.low * PERCENT_MAX + (percent - 1) * span) // PERCENT_MAX

    def from_wire(self, raw: int) -> int:
        """Inverts `to_wire`; a register outside the range reads as its nearest end."""
        span = self.high - self.low + self._SPAN_EXTRA
        clamped = min(max(raw, self.low), self.high)
        return max(1, min(PERCENT_MAX, 1 - (-((clamped - self.low) * PERCENT_MAX) // span)))


def _scale_kelvin(value: int, source: tuple[int, int], target: tuple[int, int]) -> int:
    low, high = source
    if value <= low:
        return target[0]
    if value >= high:
        return target[1]
    scaled = target[0] + (value - low) * (target[1] - target[0]) // (high - low)
    return (scaled + KELVIN_STEP // 2) // KELVIN_STEP * KELVIN_STEP


@dataclass(frozen=True)
class KelvinRange:
    """Clamp to the model's range, round to the Kelvin grid (ties up) and look up the companion."""

    low: int
    high: int
    display: tuple[int, int] | None = None
    palette_aliases: bool = False

    @property
    def display_bounds(self) -> tuple[int, int]:
        return self.display or (self.low, self.high)

    def to_display(self, kelvin: int) -> int:
        return _scale_kelvin(kelvin, (self.low, self.high), self.display) if self.display else kelvin

    def from_display(self, kelvin: int) -> int:
        return _scale_kelvin(kelvin, self.display, (self.low, self.high)) if self.display else kelvin

    def __call__(self, kelvin: int) -> tuple[int, Rgb]:
        value = max(self.low, min(self.high, kelvin))
        value = max(self.low, min(self.high, (value + KELVIN_STEP // 2) // KELVIN_STEP * KELVIN_STEP))
        return value, _KELVIN_RGB[value]

    def reported_rgb(self, kelvin: int) -> Rgb | None:
        """A reported temperature must be on the table, not rounded to a selectable value."""
        return temperature_tint(kelvin) if self.low <= kelvin <= self.high else None

    def kelvin_of(self, companion: Rgb) -> int | None:
        """The Kelvin whose companion this is, within the range; None for any other colour."""
        kelvin = _RGB_KELVIN.get(companion)
        if kelvin is None and self.palette_aliases:
            kelvin = _PALETTE_KELVIN.get(companion)
        return kelvin if kelvin is not None and self.low <= kelvin <= self.high else None

    def paired_kelvin(self, rgb: Rgb) -> int | None:
        """Paired bars use the lower endpoint for a recognised white outside the bar range."""
        if rgb not in _RGB_KELVIN and rgb not in _PALETTE_KELVIN:
            return None
        return self.kelvin_of(rgb) or self.low


WHITE_SWATCHES = KelvinRange(2700, 6500, palette_aliases=True)


def segment_mask_lsb(segments: Iterable[int], count: int) -> int:
    """One-based logical segments to a least-significant-bit-first mask."""
    mask = 0
    for segment in segments:
        if type(segment) is not int or not 1 <= segment <= count:
            raise ValueError(f"segment {segment} out of range 1..{count}")
        mask |= 1 << (segment - 1)
    if not mask:
        raise ValueError("no segments selected")
    return mask


def segment_mask_pair(segments: Iterable[int], count: int) -> int:
    """Map logical sections to the pair's non-adjacent mask bits."""
    if count != PAIR_SIZE:
        raise ValueError("paired addressing requires exactly two sections")
    mask = segment_mask_lsb(segments, count)
    return int((BarMask.left_bar, BarMask.right_bar, BarMask.both)[mask - 1])
