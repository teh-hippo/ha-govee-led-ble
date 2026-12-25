"""Music modes whose palettes can hold a single colour."""

from ..vocab import MUSIC_PALETTE_MAX, PANEL_MUSIC, replace

MUSIC = replace(
    PANEL_MUSIC, modes=tuple(replace(mode, palette_range=(1, MUSIC_PALETTE_MAX)) for mode in PANEL_MUSIC.modes)
)
