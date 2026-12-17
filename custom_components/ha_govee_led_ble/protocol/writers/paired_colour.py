"""Colour and music frames for independently addressed paired lights."""

from .. import load_generated_class
from ..converters import BarMask, KelvinRange, Rgb, shown_rgb
from ..frame import child, rgb_node, serialize_frame
from .standard_commands import Cmd

Colour = load_generated_class("paired_colour", "PairedColour")
Music = load_generated_class("paired_music", "PairedMusic")
_ALL_KELVIN = KelvinRange(1000, 10000)
_BAR_KELVIN = KelvinRange(2000, 9000)


def static_colour(rgb: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    if mask not in BarMask:
        raise ValueError("paired colour needs a selected light")
    wire_rgb = shown_rgb(rgb, kelvin, preview)
    if not kelvin and _ALL_KELVIN.kelvin_of(rgb) is not None:
        kelvin = _BAR_KELVIN.kelvin_of(rgb) or _BAR_KELVIN.low
    root = Colour()
    root.body = child(Colour.ColourWrite, root)
    root.body.mask = BarMask(mask)
    root.body.rgb = rgb_node(root.body, wire_rgb)
    root.body.kelvin = kelvin
    return serialize_frame(root)


def _music(selector: int, mode_id: int, sensitivity: int, calm: bool, colour: Rgb | None, mask: int) -> bytes:
    if colour is not None and mask not in BarMask:
        raise ValueError("paired music colour needs a selected light")
    root = Music()
    root.selector = selector
    root.body = child(Music.MusicWrite, root, selector)
    body = root.body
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
    return serialize_frame(root)


def legacy_music(
    mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None, mask: int = BarMask.both
) -> bytes:
    return _music(Cmd.MultiSub.early_music, mode_id, sensitivity, calm, colour, mask)


def music(
    mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None, mask: int = BarMask.both
) -> bytes:
    return _music(Cmd.MultiSub.music, mode_id, sensitivity, calm, colour, mask)
