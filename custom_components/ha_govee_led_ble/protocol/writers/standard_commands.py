"""Writer for the standard "33" command frame and the selectors it carries."""

from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize_frame
from ..transport import COMMAND_PREFIX

Cmd = load_generated_class("standard_commands", "StandardCommands")
Selectors = load_generated_class("selectors", "Selectors")
# The bytes a static body's segment mask fills, up to the checksum.
_COLOUR_MASK = 7
_BRIGHTNESS_MASK = 14
_VIDEO_TAIL = 10  # zero bytes after a video selector, up to the checksum
_GRADUAL_PADDING = 16  # validated zero bytes after the gradual value, up to the checksum


def _frame(opcode: Any, body_type: Any) -> tuple[Any, Any]:
    root = Cmd()
    root.header = bytes((COMMAND_PREFIX,))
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


def _mask(parent: Any, bits: int, size: int) -> Any:
    mask = child(Cmd.SegmentMask, parent)
    mask.bits = bits.to_bytes(size, "little")
    return mask


def power(on: bool) -> bytes:
    root, body = _frame(Cmd.CommandOp.power, Cmd.PowerCmd)
    body.is_on = int(on)
    return serialize_frame(root)


def gradual(value: int, opcode: Any = Cmd.CommandOp.gradual) -> bytes:
    """The gradual register: whether colours blend between sections."""
    root, body = _frame(opcode, Cmd.FlagCmd)
    body.value, body.padding = value, [0] * _GRADUAL_PADDING
    return serialize_frame(root)


def gradual_early(value: int) -> bytes:
    """The gradual register where the early command language keeps it."""
    return gradual(value, Cmd.CommandOp.gradual_early)


def brightness(percent: int) -> bytes:
    root, body = _frame(Cmd.CommandOp.brightness, Cmd.BrightnessCmd)
    body.percent = percent
    return serialize_frame(root)


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    root, body = _static(Cmd.StaticSub.colour, Cmd.StaticColour)
    body.rgb_direct = rgb_node(body, rgb_direct)
    body.kelvin = kelvin
    body.rgb_preview = rgb_node(body, preview)
    body.mask = _mask(body, mask, _COLOUR_MASK)
    return serialize_frame(root)


def static_brightness(percent: int, mask: int) -> bytes:
    root, body = _static(Cmd.StaticSub.brightness, Cmd.StaticBrightness)
    body.percent = percent
    body.mask = _mask(body, mask, _BRIGHTNESS_MASK)
    return serialize_frame(root)


def scene_selector(code: int) -> bytes:
    root, body = _multi(Cmd.MultiSub.scene, Selectors.SceneActivate)
    body.code = code
    body.scene_type = 0
    return serialize_frame(root)


def music_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root, body = _multi(Cmd.MultiSub.music, Selectors.MusicSelector)
    body.mode_id = Selectors.MusicMode(mode_id)
    body.sensitivity = sensitivity
    if body.has_inline_style:
        body.style = int(calm)
        body.has_fixed_colour = int(colour is not None)
        if colour is not None:
            body.rgb = rgb_node(body, colour)
    return serialize_frame(root)


def music_selector_0f(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root, body = _multi(Cmd.MultiSub.music_0f, Selectors.Music0fSelector)
    body.mode_id = Selectors.Music0fMode(mode_id)
    body.sensitivity = sensitivity
    if body.mode_id == Selectors.Music0fMode.rhythm:
        body.dynamic = int(not calm)
    if body.has_inline_colour:
        body.has_fixed_colour = int(colour is not None)
        if colour is not None:
            body.rgb = rgb_node(body, colour)
    return serialize_frame(root)


def video_selector(
    source: int, *, whole_screen: bool, saturation: int, sound_effects: bool, softness: int, brightness: int
) -> bytes:
    root, body = _multi(Cmd.MultiSub.video, Selectors.VideoSelector)
    body.whole_screen = int(whole_screen)
    body.source = Selectors.VideoSource(source)
    body.saturation = saturation
    body.sound_effects = int(sound_effects)
    body.softness = softness
    body.brightness = brightness
    body.unknown_tail = bytes(_VIDEO_TAIL)
    return serialize_frame(root)


def diy_selector(code: int) -> bytes:
    root, body = _multi(Cmd.MultiSub.diy, Selectors.DiySelector)
    body.code = code
    return serialize_frame(root)
