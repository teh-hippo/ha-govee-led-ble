"""Music effects for made-up strips."""

from dataclasses import replace

from custom_components.ha_govee_led_ble.models.vocab import (
    BLOOM,
    MUSIC_PALETTE,
    RED,
    SHINY,
    STANDARD_MUSIC_MODES,
    MusicCode,
    MusicMode,
    MusicPreset,
    capped_day_and_night,
    capped_piano_keys,
    fountain,
    hopping,
    separation,
)

ENERGETIC_WITH_PALETTE = MusicMode(
    "energetic",
    MusicCode.energetic,
    MusicPreset(MUSIC_PALETTE, {"fixed_colour": 1, "colour_low_byte": RED[2]}),
    colour_modes=(),
    default_colour_mode=None,
    supports_calm=False,
    label="Energic",
)


# Named like one of the made-up strip's scenes, so the effect list has to tell the two apart.
_STANDARD = tuple(
    replace(mode, label="Energetic") if mode.slug == "energetic" else mode for mode in STANDARD_MUSIC_MODES
)


def strip_music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_STANDARD,
        separation(lights),
        hopping(lights),
        capped_piano_keys(lights),
        fountain(lights, fewest_pieces=1),
        capped_day_and_night(lights),
        BLOOM,
        SHINY,
    )
