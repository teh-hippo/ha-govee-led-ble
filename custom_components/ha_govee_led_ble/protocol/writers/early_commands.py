"""Writer for the early "33" command language: a brightness register, and its own colour and music selectors."""

from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize_frame
from ..transport import COMMAND_PREFIX

Early = load_generated_class("early_commands", "EarlyCommands")
# Zero bytes after each body, up to the checksum.
_BRIGHTNESS_TAIL = 16
_COLOUR_TAIL = 9
_MUSIC_TAIL = {Early.MusicMode.energetic: 14, Early.MusicMode.rhythm: 9}
_MUSIC_TAIL_WITH_COLOUR = 10


def _frame(opcode: Any, body_type: Any) -> tuple[Any, Any]:
    root = Early()
    root.header = bytes((COMMAND_PREFIX,))
    root.opcode = opcode
    root.body = child(body_type, root)
    return root, root.body


def _multi(sub: Any, body_type: Any) -> tuple[Any, Any]:
    root, multi = _frame(Early.CommandOp.multi, Early.MultiCmd)
    multi.sub = sub
    multi.sub_body = child(body_type, multi)
    return root, multi.sub_body


def brightness(register: int) -> bytes:
    root, body = _frame(Early.CommandOp.brightness, Early.BrightnessRegister)
    body.register = register
    body.unknown_tail = bytes(_BRIGHTNESS_TAIL)
    return serialize_frame(root)


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    """The standard writer's arguments; this frame carries one colour, the preview for a Kelvin write."""
    root, body = _multi(Early.MultiSub.static_colour, Early.StaticColour)
    body.rgb = rgb_node(body, preview if kelvin else rgb_direct)
    body.kelvin = kelvin
    body.mask = mask
    body.unknown_tail = bytes(_COLOUR_TAIL)
    return serialize_frame(root)


def music_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root, body = _multi(Early.MultiSub.music, Early.MusicSelector)
    body.mode_id = Early.MusicMode(mode_id)
    body.sensitivity = sensitivity
    if body.mode_id == Early.MusicMode.rhythm:
        body.is_calm = int(calm)
    if body.mode_id != Early.MusicMode.energetic:
        body.has_fixed_colour = int(colour is not None)
        body.rgb = rgb_node(body, colour or (0, 0, 0))
    body.unknown_tail = bytes(_MUSIC_TAIL.get(body.mode_id, _MUSIC_TAIL_WITH_COLOUR))
    return serialize_frame(root)
