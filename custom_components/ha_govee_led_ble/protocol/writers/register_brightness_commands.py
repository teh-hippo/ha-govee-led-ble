"""Commands that set brightness as a register, and their own static colour and music selectors."""

from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize_frame

Commands = load_generated_class("register_brightness_commands", "RegisterBrightnessCommands")


def _frame(opcode: Any, body_type: Any) -> tuple[Any, Any]:
    root = Commands()
    root.opcode = opcode
    root.body = child(body_type, root)
    return root, root.body


def _multi(sub: Any, body_type: Any) -> tuple[Any, Any]:
    root, multi = _frame(Commands.CommandOp.multi, Commands.MultiCmd)
    multi.sub = sub
    multi.sub_body = child(body_type, multi)
    return root, multi.sub_body


def brightness(register: int) -> bytes:
    root, body = _frame(Commands.CommandOp.brightness, Commands.BrightnessRegister)
    body.register = register
    body.unknown_tail = bytes(body.tail_size)
    return serialize_frame(root)


def music_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root, body = _multi(Commands.MultiSub.music_0c, Commands.MusicSelector)
    body.mode_id = Commands.MusicMode(mode_id)
    body.sensitivity = sensitivity
    if body.mode_id == Commands.MusicMode.rhythm:
        body.is_calm = int(calm)
    if body.mode_id != Commands.MusicMode.energetic:
        body.has_fixed_colour = int(colour is not None)
        body.rgb = rgb_node(body, colour or (0, 0, 0))
    body.unknown_tail = bytes(body.tail_size)
    return serialize_frame(root)
