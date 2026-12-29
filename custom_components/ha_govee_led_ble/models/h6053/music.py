"""Music for the pair of bars."""

from ...protocol.converters import Rgb
from ...protocol.frame import child, schema_root, serialize_frame
from ...protocol.writers import paired_music
from ...protocol.writers.standard_commands import Cmd
from .. import music_labels
from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    RED,
    BarMask,
    MusicCode,
    MusicMode,
    MusicPreset,
    replace,
    sensitivity_alone,
)

_WIRE = schema_root("h6053")
_PROTOCOL_1_1_CODES = _WIRE.Protocol11MusicMode
_PROTOCOL_1_1_SUB = Cmd.MultiSub.music_0c

_TARGETS = {target.name: target for target in BarMask}

_BASE_MODES = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_targets=_TARGETS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.VIVID,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        supports_calm=True,
        colour_targets=_TARGETS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "impact",
        MusicCode.impact,
        colour_targets=_TARGETS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.STRIKE,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "spray",
        MusicCode.spray,
        colour_targets=_TARGETS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.VIBRATE,
        default_calm=False,
        sensitivity_alone=False,
    ),
)

_WITH_PALETTE_MODES = (
    *_BASE_MODES,
    *sensitivity_alone(
        MusicMode(
            "beat",
            MusicCode.beat_palette,
            MusicPreset((RED, GREEN, BLUE), {}),
            palette_range=(2, 8),
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=False,
            label=music_labels.BEAT,
            default_calm=False,
            sensitivity_alone=False,
        ),
        MusicMode(
            "torch",
            MusicCode.torch,
            MusicPreset(MUSIC_PALETTE, {}),
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=False,
            label=music_labels.TORCH,
            palette_range=(1, 8),
            default_calm=False,
            sensitivity_alone=False,
        ),
        MusicMode(
            "rainbow_ring",
            MusicCode.shiny_palette,
            MusicPreset(MUSIC_PALETTE, {}),
            palette_range=(6, 8),
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=False,
            label=music_labels.RAINBOW_CIRCLE,
            default_calm=False,
            sensitivity_alone=False,
        ),
        MusicMode(
            "glitter",
            MusicCode.glitter_palette,
            MusicPreset(MUSIC_PALETTE, {}),
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=False,
            label=music_labels.SHINY,
            palette_range=(1, 8),
            default_calm=False,
            sensitivity_alone=False,
        ),
    ),
)


def music(*, palette_modes: bool, protocol_1_1: bool) -> tuple[MusicMode, ...]:
    modes = _WITH_PALETTE_MODES if palette_modes else _BASE_MODES
    if not protocol_1_1:
        return modes
    codes = {mode.name: mode for mode in _PROTOCOL_1_1_CODES}
    return tuple(replace(mode, code=codes.get(mode.slug, mode.code)) for mode in modes)


def protocol_1_1_selector(
    mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None, mask: int = BarMask.both
) -> bytes:
    root = _WIRE.Protocol11MusicFrame()
    root.body = child(_WIRE.MusicWrite, root, _PROTOCOL_1_1_SUB)
    paired_music.fill(root.body, mode_id, sensitivity, calm, colour, mask)
    return serialize_frame(root)
