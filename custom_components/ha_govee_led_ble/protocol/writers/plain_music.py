"""Whole-device music carries RGB only in Spectrum and Rolling."""

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize_frame

Music = load_generated_class("plain_music", "PlainMusic")
Retained = load_generated_class("retained_music", "RetainedMusic")


def music_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    return _selector(mode_id, colour, sensitivity=sensitivity)


def retained_selector(mode_id: int, retained: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    return _selector(mode_id, colour, retained=retained)


def _selector(mode_id: int, colour: Rgb | None, *, sensitivity: int | None = None, retained: int = 0) -> bytes:
    schema = Music if sensitivity is not None else Retained
    root = schema()
    body = root.body = child(schema.MusicSelector, root)
    body.mode_id = Music.MusicMode(mode_id)
    if sensitivity is None:
        body.unknown_retained = retained
    else:
        body.sensitivity = sensitivity
    if body.has_rgb:
        body.rgb = rgb_node(body, colour or (255, 0, 0))
    body.unknown_tail = bytes(11 if body.has_rgb else 14)
    return serialize_frame(root)
