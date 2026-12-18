"""Early RGBIC music has a conditional rhythm style and a fixed-colour flag."""

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize_frame

Music = load_generated_class("masked_music", "MaskedMusic")
_BODY_BYTES = 16


def music_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root = Music()
    body = root.body = child(Music.MusicSelector, root)
    body.mode_id = mode_id
    body.sensitivity = sensitivity
    used = 3
    if body.mode_id == Music.MusicMode.rhythm:
        body.style = int(calm)
        used += 1
    body.has_fixed_colour = int(colour is not None)
    if colour is not None:
        body.rgb = rgb_node(body, colour)
        used += 3
    body.unknown_tail = bytes(_BODY_BYTES - used)
    return serialize_frame(root)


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
