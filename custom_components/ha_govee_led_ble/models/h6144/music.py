"""Music on the original controllers, whose Energetic mode carries no colour flag."""

from ...protocol import load_generated_class
from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, serialize_frame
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

_WIRE = load_generated_class("masked_music", "MaskedMusic")
_BODY_BYTES = 16


def short_energetic_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root = _WIRE()
    body = root.body = child(_WIRE.ShortEnergeticSelector, root)
    body.mode_id = mode_id
    body.sensitivity = sensitivity
    used = 2
    if body.mode_id == _WIRE.MusicMode.rhythm:
        body.style = int(calm)
        used += 1
    if body.mode_id != _WIRE.MusicMode.energetic:
        body.has_fixed_colour = int(colour is not None)
        used += 1
        if colour is not None:
            body.rgb = rgb_node(body, colour)
            used += 3
    body.unknown_tail = bytes(_BODY_BYTES - used)
    return serialize_frame(root)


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
