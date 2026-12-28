"""Music effects for made-up strips."""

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
    label="Energetic",
)


def strip_music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *STANDARD_MUSIC_MODES,
        separation(lights),
        hopping(lights),
        capped_piano_keys(lights),
        fountain(lights, fewest_pieces=1),
        capped_day_and_night(lights),
        BLOOM,
        SHINY,
    )
