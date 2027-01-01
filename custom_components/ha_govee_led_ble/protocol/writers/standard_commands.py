"""Writer for the standard "33" command frame and the selectors it carries."""

from collections.abc import Callable, Sequence
from typing import Any

from .. import load_generated_class
from ..converters import RGB_WHITE, KelvinRange, Rgb
from ..frame import child, rgb_node, serialize_frame

Cmd = load_generated_class("standard_commands", "StandardCommands")
Selectors = load_generated_class("selectors", "Selectors")
CaptureRegion = Selectors.CaptureRegion
# The bytes a static body's segment mask fills, up to the checksum.
_COLOUR_MASK = 7
_BRIGHTNESS_MASK = 14
_BREATHING_PADDING = 15  # zero bytes after the start or stop action
_VIDEO_TAIL = 10  # zero bytes after a video selector, up to the checksum
_LEVEL_PLACES = 15  # bytes after the sub-command, up to the checksum
_SHOW_PADDING = 15  # zero bytes after the sub-command, up to the checksum
_GROUP_PADDING = 2  # zero bytes after a group's four colours, up to the checksum
_FLAG_PADDING = 16  # validated zero bytes after the register value, up to the checksum


def _frame(opcode: Any, body_type: Any, *params: int) -> tuple[Any, Any]:
    root = Cmd()
    root.opcode = opcode
    root.body = child(body_type, root, *params)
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


def flag(name: str, value: int) -> bytes:
    """Set the register of that name."""
    root, body = _frame(Cmd.CommandOp[name], Cmd.FlagCmd)
    body.value, body.padding = value, [0] * _FLAG_PADDING
    return serialize_frame(root)


def gradual(value: int) -> bytes:
    """The gradual register: whether colours blend between sections."""
    return flag("gradual", value)


def configured_strings(count: int) -> bytes:
    root, body = _frame(Cmd.CommandOp.configured_strings, Cmd.ConfiguredStringsCmd)
    body.count = count
    return serialize_frame(root)


def brightness(percent: int) -> bytes:
    root, body = _frame(Cmd.CommandOp.brightness, Cmd.BrightnessCmd)
    body.percent = percent
    return serialize_frame(root)


def breathing(*, start: bool) -> bytes:
    """Start the uploaded breathing programme, or stop it."""
    root, body = _multi(Cmd.MultiSub.breathing, Selectors.BreathingSelector)
    body.action = Selectors.BreathingAction.start if start else Selectors.BreathingAction.stop
    body.padding = [0] * _BREATHING_PADDING
    return serialize_frame(root)


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    root, body = _static(Cmd.StaticSub.colour, Cmd.StaticColour)
    body.rgb_direct = rgb_node(body, rgb_direct)
    body.kelvin = kelvin
    body.rgb_preview = rgb_node(body, preview)
    body.mask = _mask(body, mask, _COLOUR_MASK)
    return serialize_frame(root)


def swatch_colour(
    rgb_direct: Rgb,
    kelvin: int,
    preview: Rgb,
    mask: int,
    *,
    swatches: KelvinRange,
    writer: Callable[[Rgb, int, Rgb, int], bytes],
) -> bytes:
    if not kelvin and (value := swatches.kelvin_of(rgb_direct)) is not None:
        return writer(RGB_WHITE, value, rgb_direct, mask)
    return writer(rgb_direct, kelvin, preview, mask)


def static_brightness(percent: int, mask: int) -> bytes:
    root, body = _static(Cmd.StaticSub.brightness, Cmd.StaticBrightness)
    body.percent = percent
    body.mask = _mask(body, mask, _BRIGHTNESS_MASK)
    return serialize_frame(root)


def section_levels(levels: Sequence[int], *, group: int | None) -> bytes:
    """The level of each section in order, after the number of their group where there is one; zeros fill the rest."""
    root, body = _static(Cmd.StaticSub.levels, Cmd.StaticLevels)
    values = [*(() if group is None else (group,)), *levels]
    body.values = [*values, *[0] * (_LEVEL_PLACES - len(values))]
    return serialize_frame(root)


def show_uploaded_sections() -> bytes:
    """Show the section colours just uploaded."""
    root, body = _static(Cmd.StaticSub.show_upload, Cmd.StaticShowUpload)
    body.padding = [0] * _SHOW_PADDING
    return serialize_frame(root)


def grouped_colours(group: int, colours: Sequence[Rgb], *, size: int) -> bytes:
    """One group of `size` consecutive sections, counted from 1; a short last group is filled with zeros."""
    root, body = _static(Cmd.StaticSub.grouped_colours, Cmd.StaticGroupedColours)
    body.group = group
    body.colours = [rgb_node(body, colour) for colour in (*colours, *[(0, 0, 0)] * (size - len(colours)))]
    body.padding = [0] * _GROUP_PADDING
    return serialize_frame(root)


def scene_selector(code: int) -> bytes:
    root, body = _multi(Cmd.MultiSub.scene, Selectors.SceneActivate)
    body.code = code
    body.scene_type = 0
    return serialize_frame(root)


def music_selector(mode_id: int, sensitivity: int, /, *, calm: bool, colour: Rgb | None) -> bytes:
    root, body = _multi(Cmd.MultiSub.music, Selectors.MusicSelector)
    body.mode_id = Selectors.MusicMode(mode_id)
    body.sensitivity = sensitivity
    if body.has_inline_style:
        body.style = int(calm)
        body.has_fixed_colour = int(colour is not None)
        if colour is not None:
            body.rgb = rgb_node(body, colour)
    return serialize_frame(root)


def rhythm_flag_music_selector(mode_id: int, sensitivity: int, *, calm: bool, colour: Rgb | None) -> bytes:
    root, body = _multi(Cmd.MultiSub.rhythm_flag_music, Selectors.RhythmFlagMusicSelector)
    body.mode_id = Selectors.RhythmFlagMusicMode(mode_id)
    body.sensitivity = sensitivity
    if body.mode_id == Selectors.RhythmFlagMusicMode.rhythm:
        body.dynamic = int(not calm)
    if body.has_inline_colour:
        body.has_fixed_colour = int(colour is not None)
        if colour is not None:
            body.rgb = rgb_node(body, colour)
    return serialize_frame(root)


def picture_capture_video_selector(
    source: int, *, whole_screen: bool, saturation: int, sound_effects: bool, softness: int
) -> bytes:
    root, body = _multi(Cmd.MultiSub.video, Selectors.PictureCaptureVideoSelector)
    body.source = Selectors.VideoSource(source)
    body.capture_region = CaptureRegion.all if whole_screen else CaptureRegion.part
    body.saturation = saturation
    body.sound_effects = int(sound_effects)
    body.softness = softness
    body.unknown_tail = bytes(_VIDEO_TAIL)
    return serialize_frame(root)


def diy_selector(code: int) -> bytes:
    root, body = _multi(Cmd.MultiSub.diy, Selectors.DiySelector)
    body.code = code
    return serialize_frame(root)
