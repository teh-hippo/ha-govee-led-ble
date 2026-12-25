"""Music on the original controllers, whose Energetic mode carries no colour flag."""

from ...protocol import load_generated_class
from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, serialize_frame

Music = load_generated_class("masked_music", "MaskedMusic")
_BODY_BYTES = 16


def short_energetic_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root = Music()
    body = root.body = child(Music.ShortEnergeticSelector, root)
    body.mode_id = mode_id
    body.sensitivity = sensitivity
    used = 2
    if body.mode_id == Music.MusicMode.rhythm:
        body.style = int(calm)
        used += 1
    if body.mode_id != Music.MusicMode.energetic:
        body.has_fixed_colour = int(colour is not None)
        used += 1
        if colour is not None:
            body.rgb = rgb_node(body, colour)
            used += 3
    body.unknown_tail = bytes(_BODY_BYTES - used)
    return serialize_frame(root)
