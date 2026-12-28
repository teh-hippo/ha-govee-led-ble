"""Music for the pair of bars."""

from ..vocab import BLUE, GREEN, MUSIC_PALETTE, RED, BarMask, MusicCode, MusicMode, MusicPreset, sensitivity_alone

_BARS = {name: BarMask[name] for name in ("left_bar", "right_bar")}

MUSIC = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_targets=_BARS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Energetic",
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        supports_calm=True,
        colour_targets=_BARS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label="Rhythm",
    ),
    MusicMode(
        "impact",
        MusicCode.impact,
        colour_targets=_BARS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Impact",
    ),
    MusicMode(
        "spray",
        MusicCode.spray,
        colour_targets=_BARS,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Spray",
    ),
    *sensitivity_alone(
        MusicMode(
            "beat",
            MusicCode.beat_palette,
            MusicPreset((RED, GREEN, BLUE), {}),
            palette_range=(2, 8),
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=False,
            label="Beat",
        ),
        MusicMode(
            "torch",
            MusicCode.torch,
            MusicPreset(MUSIC_PALETTE, {}),
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=False,
            label="Torch",
        ),
        MusicMode(
            "rainbow_ring",
            MusicCode.shiny_palette,
            MusicPreset(MUSIC_PALETTE, {}),
            palette_range=(6, 8),
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=False,
            label="Rainbow Ring",
        ),
        MusicMode(
            "glitter",
            MusicCode.glitter_palette,
            MusicPreset(MUSIC_PALETTE, {}),
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=False,
            label="Glitter",
        ),
    ),
)
