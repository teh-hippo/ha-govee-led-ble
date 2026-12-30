"""The music effects the invented lamps make, each with all of its own numbers."""

from custom_components.ha_govee_led_ble.models import music_labels
from custom_components.ha_govee_led_ble.models.music import BY_LAMP
from custom_components.ha_govee_led_ble.models.vocab import (
    BLUE,
    CYAN,
    GREEN,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
    MusicCode,
    MusicMode,
    PianoKeyCount,
    SeparationGradient,
    Span,
    day_and_night,
    fountain,
    hopping,
    piano_keys,
    separation,
)
from custom_components.ha_govee_led_ble.protocol.writers import effect_bodies

MUSIC_PALETTE = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)
LONG_STRIP = 30  # lights
FOUNTAIN_DIRECTIONS = ("clockwise", "counterclockwise", "two_way")


def separation_mode(lights: int) -> MusicMode:
    return separation(
        code=MusicCode.separation,
        label=music_labels.SEPARATION,
        point=Span(1, 5, 3),
        gradient=False,
        speeds=SeparationGradient(99, 98) if lights >= LONG_STRIP else SeparationGradient(97, 94),
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=False,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
        point_label="Separation point",
        gradient_label="Gradient",
    )


def hopping_mode(lights: int) -> MusicMode:
    return hopping(
        code=MusicCode.hopping,
        label=music_labels.HOPPING,
        background=None,
        brightness=Span(0, 50, 25),
        speed=98,
        piece_length=(1, 3),
        piece_count=(max(1, (lights * 6 + 49) // 50), max(1, (lights * 2 + 4) // 5)),
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=False,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
        background_label="Background colour",
        brightness_label="Relative brightness",
    )


def _off_maximum(minimum: int, keys: int) -> int:
    return max(minimum, keys // 2)


def piano_mode(lights: int, *, keys: Span, speed: int) -> MusicMode:
    fewest_off = 1 if lights >= LONG_STRIP else max(1, (lights + 3) // 4)
    return piano_keys(
        code=MusicCode.piano_keys,
        label=music_labels.PIANO_KEYS,
        keys=keys,
        gradient=False,
        speed=speed,
        count=PianoKeyCount(fewest_off, _off_maximum),
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=False,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
        gradient_label="Gradient",
        keys_label="Number of keys",
    )


def fountain_mode(lights: int) -> MusicMode:
    if lights >= LONG_STRIP:
        straight, two_way, speed = (3, (lights * 8 + 49) // 50), (2, (lights + 9) // 10), 85
    else:
        straight, two_way, speed = (1, max(1, lights // 3)), (1, max(1, lights // 4)), 80
    return fountain(
        code=MusicCode.fountain,
        label=music_labels.FOUNTAIN,
        pieces={"clockwise": straight, "counterclockwise": straight, "two_way": two_way},
        directions=FOUNTAIN_DIRECTIONS,
        direction="two_way",
        direction_labels={"clockwise": "Clockwise", "counterclockwise": "Counterclockwise", "two_way": "Two-way"},
        speed=speed,
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=False,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
        setting_label="Direction",
    )


def day_and_night_mode(pieces: int, *, count: Span | None, speed: Span) -> MusicMode:
    return day_and_night(
        pieces,
        code=MusicCode.day_and_night,
        label=music_labels.DAY_AND_NIGHT,
        count=count,
        speed=speed,
        gradient=False,
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=False,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
        count_label="Number of segments",
        speed_label="Speed",
        gradient_label="Gradient",
    )
