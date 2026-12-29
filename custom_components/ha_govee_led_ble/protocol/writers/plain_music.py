"""Whole-device music carries RGB only in Spectrum and Rolling."""

from dataclasses import dataclass

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize_frame

Music = load_generated_class("plain_music", "PlainMusic")


def music_selector(
    mode_id: int, sensitivity: int, *, automatic: Rgb, calm: bool = False, colour: Rgb | None = None
) -> bytes:
    """`automatic` is sent by a mode that carries a colour and is started without one."""
    root = Music()
    body = root.body = child(Music.MusicSelector, root)
    body.mode_id = Music.MusicMode(mode_id)
    body.sensitivity = sensitivity
    if body.has_rgb:
        body.rgb = rgb_node(body, colour or automatic)
    body.unknown_tail = bytes(11 if body.has_rgb else 14)
    return serialize_frame(root)


@dataclass(frozen=True, slots=True)
class Selector:
    """The selector of a lamp that sends `automatic` where a mode carries a colour and none is given."""

    automatic: Rgb

    def __call__(self, mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
        return music_selector(mode_id, sensitivity, automatic=self.automatic, calm=calm, colour=colour)
