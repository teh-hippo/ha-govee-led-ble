"""Music for the pair of bars."""

from ...protocol.writers import effect_bodies, paired_music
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
    Rgb,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

_BARS = {name: BarMask[name] for name in ("left_bar", "right_bar")}
_BARS_LABELS = {"left_bar": "Left Bar", "right_bar": "Right Bar"}

MUSIC = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_targets=_BARS,
        colour_target_labels=_BARS_LABELS,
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
        colour_targets=_BARS,
        colour_target_labels=_BARS_LABELS,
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
        colour_targets=_BARS,
        colour_target_labels=_BARS_LABELS,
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
        colour_targets=_BARS,
        colour_target_labels=_BARS_LABELS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.VIBRATE,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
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


def both_bars_selector(
    mode_id: int, sensitivity: int, *, calm: bool, colour: Rgb | None, mask: int = BarMask.both
) -> bytes:
    return paired_music.music(mode_id, sensitivity, calm=calm, colour=colour, mask=mask)
