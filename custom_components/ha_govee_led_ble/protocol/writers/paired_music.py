"""Music frames for two bars that take a fixed colour each."""

from typing import Any

from .. import load_generated_class
from ..converters import BarMask, Rgb
from ..frame import child, rgb_node, serialize_frame

Music = load_generated_class("paired_music", "PairedMusic")


def fill(body: Any, mode_id: int, sensitivity: int, calm: bool, colour: Rgb | None, mask: int) -> None:
    if colour is not None and mask not in BarMask:
        raise ValueError("paired music colour needs a selected light")
    body.mode, body.sensitivity = mode_id, sensitivity
    if body.is_rhythm:
        body.style = int(calm)
    if body.is_base:
        body.fixed = int(colour is not None)
        if colour is not None:
            body.mask = BarMask(mask)
            body.rgb = rgb_node(body, colour)
    elif colour is not None:
        raise ValueError("this music mode has no fixed colour")
    body.padding = bytes(body.len_padding)


def music(
    mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None, mask: int = BarMask.both
) -> bytes:
    root = Music()
    root.body = child(Music.MusicWrite, root)
    fill(root.body, mode_id, sensitivity, calm, colour, mask)
    return serialize_frame(root)
