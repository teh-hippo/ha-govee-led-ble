"""Whole-device music carries RGB only in Spectrum and Rolling."""

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize_frame

Music = load_generated_class("plain_music", "PlainMusic")


def music_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root = Music()
    body = root.body = child(Music.MusicSelector, root)
    body.mode_id = Music.MusicMode(mode_id)
    body.sensitivity = sensitivity
    if body.has_rgb:
        body.rgb = rgb_node(body, colour or (255, 0, 0))
    body.unknown_tail = bytes(11 if body.has_rgb else 14)
    return serialize_frame(root)
