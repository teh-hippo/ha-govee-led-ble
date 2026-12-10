"""Shared converters from intent values to wire values. Models pick these by name."""

from collections.abc import Iterable
from dataclasses import dataclass

type Rgb = tuple[int, int, int]

# Lamps ignore the direct RGB of a Kelvin write; only the companion colour is stored.
KELVIN_DIRECT_RGB: Rgb = (255, 255, 255)

PERCENT_MAX = 100
KELVIN_STEP = 100  # lamps take Kelvin on this grid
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
_RGB_KELVIN = {rgb: kelvin for kelvin, rgb in _KELVIN_RGB.items()}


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


@dataclass(frozen=True)
class KelvinRange:
    """Clamp to the model's range, round to the Kelvin grid (ties up) and look up the companion."""

    low: int
    high: int

    def __call__(self, kelvin: int) -> tuple[int, Rgb]:
        value = max(self.low, min(self.high, kelvin))
        value = max(self.low, min(self.high, (value + KELVIN_STEP // 2) // KELVIN_STEP * KELVIN_STEP))
        return value, _KELVIN_RGB[value]

    def kelvin_of(self, companion: Rgb) -> int | None:
        """The Kelvin whose companion this is, within the range; None for any other colour."""
        kelvin = _RGB_KELVIN.get(companion)
        return kelvin if kelvin is not None and self.low <= kelvin <= self.high else None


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
