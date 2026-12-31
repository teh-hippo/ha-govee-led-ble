"""How the light bars' steady colour is sent and read."""

from collections.abc import Mapping
from typing import Any

from ...protocol.converters import BarMask, KelvinRange, Rgb, kelvin_report_rgb, shown_rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ..static_colour import Reading, StaticColour, rgb, white_or_its_reported_rgb
from ..vocab import (
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_by_bar,
    white_swatch_sent_as_kelvin,
)

_WIRE = schema_root("h6053")
_KELVIN = KelvinRange(2000, 9000, palette_aliases=True)
_ANY_KELVIN = KelvinRange(0, 0xFFFF, palette_aliases=True)
_BARS = {1: BarMask.left_bar, 2: BarMask.right_bar, 3: BarMask.both}


def written_kelvin(colour: Rgb) -> int | None:
    """The bars store a recognised white as a temperature, or their lowest one if it is outside their range."""
    return None if _ANY_KELVIN.kelvin_of(colour) is None else _KELVIN.kelvin_of(colour) or _KELVIN.low


def static_colour(direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    root = _WIRE.BarColourFrame()
    root.body = child(_WIRE.ColourWrite, root)
    root.body.mask = _BARS[mask]
    colour = shown_rgb(direct, kelvin, preview)
    root.body.rgb = rgb_node(root.body, colour)
    root.body.kelvin = kelvin or written_kelvin(direct) or 0
    root.body.padding = bytes(10)
    return serialize_frame(root)


def read(data: Any) -> Reading:
    """The mode reply gives each bar a colour or a temperature."""
    colours: dict[Any, object] = {}
    for n, source in enumerate(data.mode_body.bars.sources, 1):
        kelvin = int(source.kelvin)
        known = not kelvin or kelvin_report_rgb(kelvin) is not None
        colours["colour", n] = (kelvin or rgb(source.rgb)) if known else None
    return Reading(
        fields=colours,
        confirms_mode=True,
        shown_only=False,
    )


def agrees(requested: object, observed: object, table: KelvinRange | None) -> bool:
    if isinstance(requested, tuple) and isinstance(observed, int):
        return written_kelvin(requested) == observed
    return white_or_its_reported_rgb(requested, observed, table)


BARS = StaticColour(static_colour, read, agrees, swatches=None)


def colour_of(whites: KelvinRange, bars: Mapping[str, tuple[int, ...]]) -> StaticColour:
    """A picked white is sent as that white; each bar reports its own temperature."""
    picked = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, whites, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    return white_by_bar(picked.write, bars, swatches=picked.swatches)
