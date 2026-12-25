"""Music for the pair of bars."""

from ..vocab import BLUE, GREEN, MUSIC_PALETTE, RED, BarMask, Music, MusicCode, MusicMode, MusicPreset

_BARS = {name: BarMask[name] for name in ("left_bar", "right_bar")}

MUSIC = Music(
    modes=(
        MusicMode("energetic", MusicCode.energetic, colour_targets=_BARS),
        MusicMode("rhythm", MusicCode.rhythm, supports_calm=True, colour_targets=_BARS),
        MusicMode("impact", MusicCode.impact, colour_targets=_BARS),
        MusicMode("spray", MusicCode.spray, colour_targets=_BARS),
        MusicMode("beat", MusicCode.beat_palette, MusicPreset((RED, GREEN, BLUE), {}), palette_range=(2, 8)),
        MusicMode("torch", MusicCode.torch, MusicPreset(MUSIC_PALETTE, {})),
        MusicMode(
            "rainbow_ring",
            MusicCode.shiny_palette,
            MusicPreset(MUSIC_PALETTE, {}),
            palette_range=(6, 8),
        ),
        MusicMode("glitter", MusicCode.glitter_palette, MusicPreset(MUSIC_PALETTE, {})),
    )
)
