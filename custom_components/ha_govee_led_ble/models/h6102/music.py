"""Music for each generation of the strip's firmware."""

from dataclasses import replace
from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ..music_replies import MusicReading, described_music
from ..static_colour import rgb
from ..vocab import (
    BLOOM,
    SHINY,
    MusicMode,
    capped_day_and_night,
    capped_piano_keys,
    fountain,
    hopping,
    separation,
)

_WIRE = schema_root("h6102")


def retained_selector(mode_id: int, retained: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root = _WIRE.MusicWrite()
    body = root.body = child(_WIRE.MusicSelector, root)
    body.mode_id = mode_id
    body.unknown_retained = retained
    if body.has_rgb:
        body.rgb = rgb_node(body, colour or (255, 0, 0))
    body.unknown_tail = bytes(11 if body.has_rgb else 14)
    return serialize_frame(root)


def music_reply(data: Any) -> MusicReading:
    """The firmware that keeps its own sensitivity reports what a start command must repeat."""
    reading, body = described_music(data), data.mode_body
    if not hasattr(body, "unknown_retained"):
        return reading
    kept = {"music_retained": body.unknown_retained, "music_colour": rgb(body.rgb) if body.has_rgb else None}
    return replace(reading, fields=kept)


def uploaded_effects(lights: int) -> tuple[MusicMode, ...]:
    return (
        separation(lights),
        hopping(lights),
        capped_piano_keys(lights),
        fountain(lights, fewest_pieces=1),
        capped_day_and_night(lights),
        BLOOM,
        SHINY,
    )
