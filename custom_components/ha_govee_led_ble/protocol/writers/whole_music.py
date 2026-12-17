"""Whole-device music selectors, with RGB only for a fixed colour."""

from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize_frame

WholeMusic = load_generated_class("whole_music", "WholeMusic")
Selectors = load_generated_class("selectors", "Selectors")
_RGB = 3  # RGB channels
_NO_COLOUR_FLAG_TAIL = 14  # bytes after sensitivity when there is no inline colour flag
_STYLED_TAIL = 13  # bytes after the fixed-colour flag when it carries no colour


def _selector(selector: Any, body_type: Any, sensitivity: int, calm: bool, *body_params: bool) -> tuple[Any, Any]:
    if calm:
        raise ValueError("whole-device music has no calm flag")
    root = WholeMusic()
    root.selector = selector
    root.body = child(body_type, root, *body_params)
    root.body.sensitivity = sensitivity
    return root, root.body


def _colour(body: Any, colour: Rgb | None, tail: int) -> None:
    if colour is not None:
        body.rgb = rgb_node(body, colour)
    body.unknown_tail = bytes(tail - _RGB * int(colour is not None))


def single_music_selector(_mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    """The lamp's only music mode: its selector names no mode."""
    root, body = _selector(WholeMusic.Selector.single, WholeMusic.SingleMusic, sensitivity, calm)
    body.colour_flag = int(colour is not None)
    _colour(body, colour, _NO_COLOUR_FLAG_TAIL)
    return serialize_frame(root)


def music_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    uploaded = mode_id in (Selectors.MusicMode.bloom, Selectors.MusicMode.shiny)
    if uploaded and colour is not None:
        raise ValueError("uploaded music carries its palette in the upload")
    root, body = _selector(WholeMusic.Selector.styled, WholeMusic.StyledMusic, sensitivity, calm and not uploaded, True)
    body.mode_id = Selectors.MusicMode(mode_id)
    if not uploaded:
        body.has_fixed_colour = int(colour is not None)
    _colour(body, colour, _NO_COLOUR_FLAG_TAIL if uploaded else _STYLED_TAIL)
    return serialize_frame(root)
