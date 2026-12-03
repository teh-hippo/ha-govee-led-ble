"""Writer for the standard "33" command frame and the selectors it carries."""

from typing import Any

from ...protocol_imports import load_generated_class
from ..converters import Rgb
from ..frame import child, serialize_frame

Cmd = load_generated_class("standard_commands", "StandardCommands")
Selectors = load_generated_class("selectors", "Selectors")
SharedValues = load_generated_class("shared_values", "SharedValues")


def _frame(opcode: Any, body_type: Any) -> tuple[Any, Any]:
    root = Cmd()
    root.header = b"\x33"
    root.opcode = opcode
    root.body = child(body_type, root)
    return root, root.body


def _multi(sub: Any, body_type: Any) -> tuple[Any, Any]:
    root, multi = _frame(Cmd.CommandOp.multi, Cmd.MultiCmd)
    multi.sub = sub
    multi.sub_body = child(body_type, multi)
    return root, multi.sub_body


def _static(sub: Any, body_type: Any) -> tuple[Any, Any]:
    root, static = _multi(Cmd.MultiSub.static, Cmd.StaticCmd)
    static.static_sub = sub
    static.static_body = child(body_type, static)
    return root, static.static_body


def _rgb(parent: Any, rgb: Rgb) -> Any:
    colour = child(SharedValues.Rgb, parent)
    colour.red, colour.green, colour.blue = rgb
    return colour


def _mask(parent: Any, bits: int) -> Any:
    mask = child(Cmd.SegmentMask, parent)
    mask.bits = bits
    return mask


def power(on: bool) -> bytes:
    root, body = _frame(Cmd.CommandOp.power, Cmd.PowerCmd)
    body.is_on = int(on)
    return serialize_frame(root)


def brightness(percent: int) -> bytes:
    root, body = _frame(Cmd.CommandOp.brightness, Cmd.BrightnessCmd)
    body.percent = percent
    return serialize_frame(root)


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    root, body = _static(Cmd.StaticSub.colour, Cmd.StaticColour)
    body.rgb_direct = _rgb(body, rgb_direct)
    body.kelvin = kelvin
    body.rgb_preview = _rgb(body, preview)
    body.mask = _mask(body, mask)
    body.unknown_tail = bytes(5)
    return serialize_frame(root)


def static_brightness(percent: int, mask: int) -> bytes:
    root, body = _static(Cmd.StaticSub.brightness, Cmd.StaticBrightness)
    body.percent = percent
    body.mask = _mask(body, mask)
    body.unknown_tail = bytes(12)
    return serialize_frame(root)


def scene_selector(code: int) -> bytes:
    root, body = _multi(Cmd.MultiSub.scene, Selectors.SceneActivate)
    body.code = code
    body.scene_type = 0
    return serialize_frame(root)


def music_selector(mode_id: int, sensitivity: int) -> bytes:
    root, body = _multi(Cmd.MultiSub.music, Selectors.MusicSelector)
    body.mode_id = Selectors.MusicMode(mode_id)
    body.sensitivity = sensitivity
    if body.is_legacy:
        body.style = 0
        body.has_fixed_colour = 0
    return serialize_frame(root)


def diy_selector(code: int) -> bytes:
    root, body = _multi(Cmd.MultiSub.diy, Selectors.DiySelector)
    body.code = code
    return serialize_frame(root)
