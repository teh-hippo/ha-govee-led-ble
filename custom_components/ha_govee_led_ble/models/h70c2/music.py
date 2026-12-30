"""The string light's music effects, for its light count."""

from ...protocol.writers import effect_bodies
from .. import music_labels
from ..music import BY_LAMP, MusicCode
from ..vocab import (
    BLUE,
    CYAN,
    GREEN,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    PianoKeyCount,
    Rgb,
    SeparationGradient,
    Span,
    day_and_night,
    fountain,
    hopping,
    piano_keys,
    separation,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

FOUNTAIN_DIRECTIONS = ("clockwise", "counterclockwise", "two_way")

_SPRAWL = MusicMode(
    "sprawl",
    MusicCode.sprawl,
    MusicPreset(MUSIC_PALETTE, {"start_point": "down"}),
    parameters={
        "start_point": MusicParameterSpec(
            "select",
            "down",
            options=("up", "out", "down"),
            labels={"up": "Up", "out": "Out", "down": "Down"},
            allow_none=False,
            label="Direction",
        )
    },
    palette_range=(2, 8),
    colour_modes=(),
    default_colour_mode=None,
    style_labels=None,
    label="Sprawl",
    default_calm=False,
    sensitivity_alone=True,
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
)
_GRAFFITI = MusicMode(
    "graffiti",
    MusicCode.graffiti,
    MusicPreset(MUSIC_PALETTE, {}),
    palette_range=(2, 8),
    colour_modes=(),
    default_colour_mode=None,
    style_labels=None,
    label="Graffiti",
    default_calm=False,
    sensitivity_alone=True,
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
)
_INLINE = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        MusicPreset(MUSIC_PALETTE, {"fixed_colour": 1, "colour_low_byte": RED[2]}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.ENERGIC,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        style_labels=("Dynamic", "Soft"),
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.SPECTRUM,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.ROLLING,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
)
_BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    style_labels=("Dynamic", "Soft"),
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.BLOOM,
    palette_range=(1, 8),
    default_calm=False,
    sensitivity_alone=True,
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
)
_SHINY = MusicMode(
    "shiny",
    MusicCode.shiny,
    MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
    style_labels=("Dynamic", "Soft"),
    calm_settings={
        True: {"minimum_brightness": 20, "maximum_brightness": 70},
        False: {"minimum_brightness": 5, "maximum_brightness": 100},
    },
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.SHINY,
    palette_range=(1, 8),
    default_calm=False,
    sensitivity_alone=True,
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
)


_LONG_STRIP = 30  # lights


def _separation(lights: int) -> MusicMode:
    speeds = SeparationGradient(99, 98) if lights >= _LONG_STRIP else SeparationGradient(97, 94)
    return separation(
        point_label="Separation point",
        gradient_label="Gradient",
        code=MusicCode.separation,
        label=music_labels.SEPARATION,
        point=Span(1, 5, 3),
        gradient=False,
        speeds=speeds,
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def _hopping(lights: int) -> MusicMode:
    return hopping(
        background_label="Background colour",
        brightness_label="Relative brightness",
        code=MusicCode.hopping,
        label=music_labels.HOPPING,
        background=None,
        brightness=Span(0, 50, 25),
        speed=98,
        piece_length=(1, 3),
        piece_count=(max(1, (lights * 6 + 49) // 50), max(1, (lights * 2 + 4) // 5)),
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def _off_maximum(minimum: int, keys: int) -> int:
    return max(minimum, keys // 2)


def _piano_keys(lights: int) -> MusicMode:
    fewest_off = 1 if lights >= _LONG_STRIP else max(1, (lights + 3) // 4)
    return piano_keys(
        gradient_label="Gradient",
        keys_label="Number of keys",
        code=MusicCode.piano_keys,
        label=music_labels.PIANO_KEYS,
        keys=Span(9, 120, 60),
        gradient=False,
        speed=35,
        count=PianoKeyCount(fewest_off, _off_maximum),
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def _fountain(lights: int) -> MusicMode:
    if lights >= _LONG_STRIP:
        straight, two_way, speed = (3, (lights * 8 + 49) // 50), (2, (lights + 9) // 10), 85
    else:
        straight, two_way, speed = (1, lights // 3), (1, lights // 4), 80
    return fountain(
        setting_label="Direction",
        code=MusicCode.fountain,
        label=music_labels.FOUNTAIN,
        pieces={"clockwise": straight, "counterclockwise": straight, "two_way": two_way},
        directions=FOUNTAIN_DIRECTIONS,
        direction="two_way",
        direction_labels={"clockwise": "Clockwise", "counterclockwise": "Counterclockwise", "two_way": "Two-way"},
        speed=speed,
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_INLINE,
        _separation(lights),
        _hopping(lights),
        _piano_keys(lights),
        _fountain(lights),
        # The piece count is fixed by the strip; only the speed can be changed.
        day_and_night(
            28,
            count_label="Number of segments",
            speed_label="Speed",
            gradient_label="Gradient",
            code=MusicCode.day_and_night,
            label=music_labels.DAY_AND_NIGHT,
            count=None,
            speed=Span(1, 40, 28),
            gradient=False,
            palette=MUSIC_PALETTE,
            colours=(1, 8),
            sensitivity_alone=True,
            upload=effect_bodies.music_body,
            starts=BY_LAMP,
        ),
        _BLOOM,
        _SHINY,
    )


def music_with_sprawl_and_graffiti(lights: int) -> tuple[MusicMode, ...]:
    return *music(lights), _SPRAWL, _GRAFFITI
