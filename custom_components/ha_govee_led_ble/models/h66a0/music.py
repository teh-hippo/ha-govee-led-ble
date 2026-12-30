"""The camera backlight's music modes."""

from ...protocol.frame import schema_root
from ...protocol.writers import effect_bodies
from ...protocol.writers.counted_palette_music import music_body, selector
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
    MusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    PianoKeyCount,
    Rgb,
    SeparationGradient,
    Span,
    counted_palette,
    day_and_night,
    fountain,
    hopping,
    piano_keys,
    separation,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

FOUNTAIN_DIRECTIONS = ("clockwise", "counterclockwise", "two_way")

_WIRE = schema_root("h66a0")

_BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    style_labels=("Dynamic", "Soft"),
    default_calm=True,
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.BLOOM,
    palette_range=(1, 8),
    sensitivity_alone=True,
    upload=effect_bodies.music_body,
    starts=BY_LAMP,
)

_CHANGE = _WIRE.ColourChange

_LIVE = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        style_labels=("Dynamic", "Soft"),
        default_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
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
_OWN = counted_palette(
    MusicMode(
        "splash",
        _WIRE.CameraMode.splash,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SPLASH,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "spring",
        _WIRE.CameraMode.spring,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SPRING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "painting",
        _WIRE.CameraMode.painting,
        MusicPreset(MUSIC_PALETTE, {"colour_change": _CHANGE.multi}),
        parameters={
            "colour_change": MusicParameterSpec.choice(
                _CHANGE.multi,
                _CHANGE.single,
                _CHANGE.multi,
                labels={"single": "Single color switching", "multi": "Multi-color dazzling"},
                label="Color switching mode",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.COLOR_PAINTING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "beat",
        _WIRE.CameraMode.beat,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.BeatDirection.clockwise}),
        parameters={
            "direction": MusicParameterSpec.choice(
                _WIRE.BeatDirection.clockwise,
                _WIRE.BeatDirection.clockwise,
                _WIRE.BeatDirection.counterclockwise,
                _WIRE.BeatDirection.centre,
                labels={"clockwise": "Clockwise", "counterclockwise": "Counterclockwise", "centre": "Centre Point"},
                label="Direction",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.BEAT,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "windmill",
        _WIRE.CameraMode.windmill,
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.WINDMILL,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "flowing_light",
        _WIRE.CameraMode.flowing_light,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.FlowDirection.right}),
        parameters={
            "direction": MusicParameterSpec.choice(
                _WIRE.FlowDirection.right,
                _WIRE.FlowDirection.left,
                _WIRE.FlowDirection.right,
                labels={"left": "Leftward", "right": "Rightward"},
                label="Direction",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.FLOWING_LIGHT,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    upload=music_body,
    starts=selector,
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


def _piano_keys(lights: int) -> MusicMode:
    """Long strips start with more keys the longer they are."""
    if lights >= _LONG_STRIP:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=(lights * 3 + 9) // 10)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=(lights * 3 + 3) // 4)
    speed = 35 if lights >= _LONG_STRIP else 10
    fewest_off = 1 if lights >= _LONG_STRIP else max(1, (lights + 3) // 4)
    return piano_keys(
        gradient_label="Gradient",
        keys_label="Number of keys",
        code=MusicCode.piano_keys,
        label=music_labels.PIANO_KEYS,
        keys=keys,
        gradient=False,
        speed=speed,
        count=PianoKeyCount(fewest_off, _off_maximum),
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def _day_and_night(lights: int) -> MusicMode:
    """Long strips start with more pieces the longer they are."""
    pieces = (lights * 7 + 49) // 50 if lights >= _LONG_STRIP else lights // 2
    most = (lights + 4) // 5 if lights >= _LONG_STRIP else lights // 2
    count = Span(low=min(pieces, 1), high=most, start=min(pieces, most))
    speed = Span(1, 50, 20 if lights >= _LONG_STRIP else 10)
    return day_and_night(
        pieces,
        count_label="Number of segments",
        speed_label="Speed",
        gradient_label="Gradient",
        code=MusicCode.day_and_night,
        label=music_labels.DAY_AND_NIGHT,
        count=count,
        speed=speed,
        gradient=False,
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def music(lights: int) -> tuple[MusicMode, ...]:
    return (
        *_LIVE,
        _separation(lights),
        _hopping(lights),
        _piano_keys(lights),
        _fountain(lights),
        _day_and_night(lights),
        _BLOOM,
        *_OWN,
    )
