"""Writer for the standard "33" command frame and the selectors it carries."""

from collections.abc import Callable, Sequence
from typing import Any

from .. import load_generated_class
from ..converters import RGB_WHITE, KelvinRange, Rgb
from ..frame import child, rgb_node, serialize_frame
from . import low_blue_light as _low_blue_light
from .scene_groups import MAX_GROUPS
from .scene_groups import Wire as SceneGroups

Cmd = load_generated_class("standard_commands", "StandardCommands")
Selectors = load_generated_class("selectors", "Selectors")
CaptureRegion = Selectors.CaptureRegion
# The bytes a static body's segment mask fills, up to the checksum.
_COLOUR_MASK = 7
_BRIGHTNESS_MASK = 14
_GRADIENT_MASK = 6
_VIDEO_TAIL = 10  # zero bytes after a video selector, up to the checksum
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


def _flag(value: int, opcode: Any) -> bytes:
    root, body = _frame(opcode, Cmd.FlagCmd)
    body.value, body.padding = value, [0] * _FLAG_PADDING
    return serialize_frame(root)


def brightness_mode(value: int) -> bytes:
    root, body = _frame(Cmd.CommandOp.brightness_mode, Cmd.BrightnessModeCmd)
    body.value, body.padding = value, [0] * _FLAG_PADDING
    return serialize_frame(root)


def device_switch(selector: int, value: int) -> bytes:
    root, body = _frame(Cmd.CommandOp.strip_direction, Cmd.DeviceSwitchCmd)
    body.selector, body.value, body.padding = selector, value, [0] * (_FLAG_PADDING - 1)
    return serialize_frame(root)


def gradual(value: int) -> bytes:
    """The gradual register: whether colours blend between sections."""
    return _flag(value, Cmd.CommandOp.gradual)


def gradual_early(value: int) -> bytes:
    """The gradual register where the early command language keeps it."""
    return _flag(value, Cmd.CommandOp.gradual_early)


def curtain_direction(value: int) -> bytes:
    return _flag(value, Cmd.CommandOp.curtain_direction)


def current_limit(value: int) -> bytes:
    return _flag(value, Cmd.CommandOp.current_limit)


def refresh_installation() -> bytes:
    root, _ = _frame(Cmd.CommandOp.refresh_installation, Cmd.EmptyCmd)
    return serialize_frame(root)


def disconnect_speaker() -> bytes:
    root, _ = _frame(Cmd.CommandOp.disconnect_speaker, Cmd.EmptyCmd)
    return serialize_frame(root)


def configured_strings(count: int) -> bytes:
    root, body = _frame(Cmd.CommandOp.configured_strings, Cmd.ConfiguredStringsCmd, 9)
    body.count = count
    return serialize_frame(root)


def logo(colour: Rgb | None, brightness: int | None) -> bytes:
    root, body = _frame(Cmd.CommandOp.logo, Cmd.LogoCmd)
    body.custom = int(colour is not None)
    if colour is not None:
        body.brightness = brightness
        body.colour = rgb_node(body, colour)
    body.zeros = [0] * (12 if body.custom else 16)
    return serialize_frame(root)


def set_low_blue_light(enabled: bool, level: int) -> bytes:
    root = Cmd()
    root.opcode = Cmd.CommandOp.low_blue_light
    body = child(_low_blue_light.SetBody, root)
    body.enabled = int(enabled)
    body.red, body.green, body.blue = 100, 100, level
    root.body = body
    return serialize_frame(root)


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


def static_gradient(colours: Sequence[Rgb], mask: int) -> bytes:
    root, body = _static(Cmd.StaticSub.gradient, Cmd.StaticGradient)
    body.colours = [rgb_node(body, colour) for colour in colours]
    body.mask = _mask(body, mask, _GRADIENT_MASK)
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


def scene_group_selector(count: int) -> bytes:
    root, body = _multi(Cmd.MultiSub.scene_groups, SceneGroups.Selector)
    body.composite_id = 0
    body.enabled = [int(index < count) for index in range(MAX_GROUPS)]
    body.padding = [0] * body.padding_size
    return serialize_frame(root)


def scene_group_editor(open_: bool) -> bytes:
    root, body = _frame(Cmd.CommandOp.scene_group_editor, SceneGroups.Editor)
    body.action = SceneGroups.EditorAction.open if open_ else SceneGroups.EditorAction.close
    body.padding = [0] * _FLAG_PADDING
    return serialize_frame(root)


def scene_group_layout(groups: Sequence[tuple[int, bool]]) -> bytes:
    root, body = _frame(Cmd.CommandOp.scene_group_layout, SceneGroups.Layout)
    body.save, body.highlighted = SceneGroups.Layout.save, SceneGroups.Layout.highlighted
    body.num_lengths = len(groups)
    body.lengths = [length for length, _reversed in groups]
    body.reversed = [index < len(groups) and groups[index][1] for index in range(8)]
    body.padding = [0] * body.padding_size
    return serialize_frame(root)


def music_selector(mode_id: int, sensitivity: int, /, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root, body = _multi(Cmd.MultiSub.music, Selectors.MusicSelector)
    body.mode_id = Selectors.MusicMode(mode_id)
    body.sensitivity = sensitivity
    if body.has_inline_style:
        body.style = int(calm)
        body.has_fixed_colour = int(colour is not None)
        if colour is not None:
            body.rgb = rgb_node(body, colour)
    return serialize_frame(root)


def rhythm_flag_music_selector(
    mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None
) -> bytes:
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


def inline_zone_video_selector(
    source: int, *, submode: int, saturation: int, sound_effects: bool, softness: int, zones: tuple[int, int, int, int]
) -> bytes:
    root, body = _multi(Cmd.MultiSub.video, Selectors.InlineZoneVideoSelector)
    body.submode = submode
    body.source = Selectors.VideoSource(source)
    body.saturation = saturation
    body.sound_effects = int(sound_effects)
    body.softness = softness
    body.zones = list(zones)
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


def four_style_video_selector(
    source: int, *, picture_style: int, saturation: int, sound_effects: bool, softness: int
) -> bytes:
    root, body = _multi(Cmd.MultiSub.video, Selectors.FourStyleVideoSelector)
    body.source = Selectors.VideoSource(source)
    body.picture_style = picture_style
    body.saturation = saturation
    body.sound_effects = int(sound_effects)
    body.softness = softness
    body.unknown_tail = bytes(_VIDEO_TAIL)
    return serialize_frame(root)
