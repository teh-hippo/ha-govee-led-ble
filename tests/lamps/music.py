"""Music effects for made-up strips."""

from custom_components.ha_govee_led_ble.models.vocab import (
    BLOOM,
    SHINY,
    STANDARD_MUSIC_MODES,
    MusicMode,
    capped_day_and_night,
    capped_piano_keys,
    fountain,
    hopping,
    separation,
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
