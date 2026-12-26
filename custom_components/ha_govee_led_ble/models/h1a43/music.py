"""The panel's music effects, for its light count."""

from ..vocab import (
    BLOOM,
    SHINY,
    STANDARD_MUSIC_MODES,
    MusicCode,
    MusicMode,
    counted_palette,
    fountain,
    hopping,
    panel_effect,
    replace,
    scaled_day_and_night,
    scaled_piano_keys,
    separation,
)


def music(lights: int) -> tuple[MusicMode, ...]:
    _energetic, *inline = STANDARD_MUSIC_MODES
    return (
        MusicMode("energetic", MusicCode.energetic),
        *inline,
        separation(lights),
        hopping(lights),
        replace(scaled_piano_keys(lights), code=MusicCode.piano_keys_alternate),
        fountain(lights, fewest_pieces=0),
        scaled_day_and_night(lights),
        BLOOM,
        SHINY,
        *counted_palette(
            panel_effect("splash"),
            panel_effect("orbit"),
            panel_effect("ripple"),
            panel_effect("spring", fewest_colours=2),
            panel_effect("meteor", fewest_colours=4),
        ),
    )
