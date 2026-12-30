"""Music on protocols 1/1 and 1/2, whose Energetic mode carries no colour flag."""

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ...protocol.writers import effect_bodies
from ...protocol.writers.masked_music import Music as MaskedMusic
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
    MusicPreset,
    PianoKeyCount,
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

STANDARD_MUSIC = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=False,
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
MASKED_MUSIC = (
    MusicMode(
        "energetic",
        MaskedMusic.MusicMode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=False,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rhythm",
        MaskedMusic.MusicMode.rhythm,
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
        MaskedMusic.MusicMode.spectrum,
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
        MaskedMusic.MusicMode.rolling,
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

_WIRE = schema_root("h6144")
_CODES = schema_root("masked_music").MusicMode
_SELECTOR = 0x11
_BODY_BYTES = 16


def short_energetic_selector(mode_id: int, sensitivity: int, *, calm: bool, colour: Rgb | None) -> bytes:
    root = _WIRE.Write()
    root.header = schema_root("framing").Prefix.command
    command = root.body = child(_WIRE.CommandWrite, root)
    command.opcode = _WIRE.CommandOp.multi
    multi = command.body = child(_WIRE.Multi, command)
    multi.sub = _SELECTOR
    body = multi.sub_body = child(_WIRE.ShortEnergeticSelector, multi)
    body.mode_id = mode_id
    body.sensitivity = sensitivity
    used = 2
    if body.mode_id == _CODES.rhythm:
        body.style = int(calm)
        used += 1
    if body.mode_id != _CODES.energetic:
        body.has_fixed_colour = int(colour is not None)
        used += 1
        if colour is not None:
            body.rgb = rgb_node(body, colour)
            used += 3
    body.unknown_tail = bytes(_BODY_BYTES - used)
    return serialize_frame(root)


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
        straight, two_way, speed = (1, max(1, lights // 3)), (1, max(1, lights // 4)), 80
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
    keys = Span(low=9, high=lights * 3 // 5, start=15)
    fewest_off = 1 if lights >= _LONG_STRIP else max(1, (lights + 3) // 4)
    return piano_keys(
        gradient_label="Gradient",
        keys_label="Number of keys",
        code=MusicCode.piano_keys,
        label=music_labels.PIANO_KEYS,
        keys=keys,
        gradient=False,
        speed=35,
        count=PianoKeyCount(fewest_off, _off_maximum),
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def _day_and_night(lights: int) -> MusicMode:
    count = Span(low=1, high=lights // 5, start=7)
    return day_and_night(
        7,
        count_label="Number of segments",
        speed_label="Speed",
        gradient_label="Gradient",
        code=MusicCode.day_and_night,
        label=music_labels.DAY_AND_NIGHT,
        count=count,
        speed=Span(1, 100, 20),
        gradient=False,
        palette=MUSIC_PALETTE,
        colours=(1, 8),
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def uploaded_effects(lights: int) -> tuple[MusicMode, ...]:
    return (
        _separation(lights),
        _hopping(lights),
        _piano_keys(lights),
        _fountain(lights),
        _day_and_night(lights),
        MusicMode(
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
        ),
        MusicMode(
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
        ),
    )
