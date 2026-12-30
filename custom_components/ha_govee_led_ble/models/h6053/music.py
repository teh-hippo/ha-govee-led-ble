"""Music for the pair of bars."""

from ...protocol.converters import Rgb
from ...protocol.frame import child, schema_root, serialize_frame
from ...protocol.writers import effect_bodies, paired_music
from ...protocol.writers.standard_commands import Cmd
from .. import music_labels
from ..music import BY_LAMP
from ..vocab import (
    BLUE,
    CYAN,
    GREEN,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
    BarMask,
    MusicCode,
    MusicMode,
    MusicPreset,
    replace,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

_WIRE = schema_root("h6053")
_PROTOCOL_1_1_CODES = _WIRE.Protocol11MusicMode
_PROTOCOL_1_1_SUB = Cmd.MultiSub.music_0c

_TARGETS = {target.name: target for target in BarMask}
_TARGETS_LABELS = {"both": "Both", "left_bar": "Left Bar", "right_bar": "Right Bar"}

_BASE_MODES = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_targets=_TARGETS,
        colour_target_labels=_TARGETS_LABELS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.VIVID,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        style_labels=("Dynamic", "Soft"),
        colour_targets=_TARGETS,
        colour_target_labels=_TARGETS_LABELS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "impact",
        MusicCode.impact,
        colour_targets=_TARGETS,
        colour_target_labels=_TARGETS_LABELS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.STRIKE,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "spray",
        MusicCode.spray,
        colour_targets=_TARGETS,
        colour_target_labels=_TARGETS_LABELS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.VIBRATE,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
)

_WITH_PALETTE_MODES = (
    *_BASE_MODES,
    MusicMode(
        "beat",
        MusicCode.beat_palette,
        MusicPreset((RED, GREEN, BLUE), {}),
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.BEAT,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "torch",
        MusicCode.torch,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.TORCH,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rainbow_ring",
        MusicCode.shiny_palette,
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(6, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.RAINBOW_CIRCLE,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "glitter",
        MusicCode.glitter_palette,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SHINY,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
)


def music(*, palette_modes: bool, protocol_1_1: bool) -> tuple[MusicMode, ...]:
    modes = _WITH_PALETTE_MODES if palette_modes else _BASE_MODES
    if not protocol_1_1:
        return modes
    codes = {mode.name: mode for mode in _PROTOCOL_1_1_CODES}
    return tuple(replace(mode, code=codes.get(mode.slug, mode.code)) for mode in modes)


def both_bars_selector(
    mode_id: int, sensitivity: int, *, calm: bool, colour: Rgb | None, mask: int = BarMask.both
) -> bytes:
    return paired_music.music(mode_id, sensitivity, calm=calm, colour=colour, mask=mask)


def protocol_1_1_selector(
    mode_id: int, sensitivity: int, *, calm: bool, colour: Rgb | None, mask: int = BarMask.both
) -> bytes:
    root = _WIRE.Protocol11MusicFrame()
    root.body = child(_WIRE.MusicWrite, root, _PROTOCOL_1_1_SUB)
    paired_music.fill(root.body, mode_id, sensitivity, calm, colour, mask)
    return serialize_frame(root)
