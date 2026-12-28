"""Tools that build one uploaded effect each.  A lamp lists the ones it plays."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from ..protocol.writers import counted_palette_music
from ..protocol.writers.counted_palette_music import CountedPaletteMusic
from . import music_labels
from .music import (
    MUSIC_PALETTE,
    MUSIC_PALETTE_MAX,
    NO_COLOUR,
    MusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Rgb,
    check_music_parameters,
)

LONG_STRIP_LIGHTS = 30
_SWITCH_OFF = MusicParameterSpec("switch", False)
_CAPPED_PIANO_KEYS = 15
_CAPPED_PIECES = 7
_LONG_PIANO_KEYS_MIN = 9
_PIECE_SPEED_MAX = 50
_CHANNEL_MAX = 0xFF
_RGB_CHANNELS = 3

BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    supports_calm=True,
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.BLOOM,
)
SHINY = MusicMode(
    "shiny",
    MusicCode.shiny,
    MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
    supports_calm=True,
    calm_settings={
        True: {"minimum_brightness": 20, "maximum_brightness": 70},
        False: {"minimum_brightness": 5, "maximum_brightness": 100},
    },
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.SHINY,
)


def sensitivity_alone(*modes: MusicMode) -> tuple[MusicMode, ...]:
    """The same effects, on a lamp that changes their sensitivity without a new upload."""
    return tuple(replace(mode, sensitivity_alone=True) for mode in modes)


@dataclass(frozen=True)
class SeparationGradient:
    lights: int

    def __call__(self, gradient: bool) -> Mapping[str, int]:
        if self.lights >= LONG_STRIP_LIGHTS:
            return {"gradient": int(gradient), "speed": 98 if gradient else 99}
        return {"gradient": int(gradient), "speed": 94 if gradient else 97}


def separation(lights: int) -> MusicMode:
    gradient = SeparationGradient(lights)
    return MusicMode(
        "separation",
        MusicCode.separation,
        MusicPreset(MUSIC_PALETTE, {"point": 3, **gradient(False)}),
        parameters={
            "point": MusicParameterSpec("number", 3, 1, 5),
            "gradient": MusicParameterSpec("switch", False, writes=gradient),
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SEPARATION,
    )


def _hopping_background(colour: Rgb | None) -> Mapping[str, Rgb]:
    return {"background": NO_COLOUR if colour is None else colour}


def _hopping_brightness(level: int) -> Mapping[str, int]:
    return {"rel_brightness": level}


def hopping(lights: int) -> MusicMode:
    return MusicMode(
        "hopping",
        MusicCode.hopping,
        MusicPreset(
            MUSIC_PALETTE,
            {
                "background": NO_COLOUR,
                "rel_brightness": 25,
                "speed": 98,
                "piece_length_min": 1,
                "piece_length_max": 3,
                "piece_count_min": max(1, (lights * 6 + 49) // 50),
                "piece_count_max": max(1, (lights * 2 + 4) // 5),
            },
        ),
        parameters={
            "background": MusicParameterSpec("colour", None, allow_none=True, writes=_hopping_background),
            "relative_brightness": MusicParameterSpec("number", 25, 0, 50, writes=_hopping_brightness),
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.HOPPING,
    )


def piano_off_minimum(lights: int) -> int:
    return 1 if lights >= LONG_STRIP_LIGHTS else max(1, (lights + 3) // 4)


def piano_off_maximum(minimum: int, keys: int) -> int:
    return max(minimum, keys // 2)


@dataclass(frozen=True)
class PianoKeyCount:
    off_minimum: int

    def __call__(self, keys: int) -> Mapping[str, int]:
        return {
            "key_count": keys,
            "off_minimum": self.off_minimum,
            "off_maximum": piano_off_maximum(self.off_minimum, keys),
        }


def scaled_piano_speed(lights: int) -> int:
    return 35 if lights >= LONG_STRIP_LIGHTS else 10


def _piano_keys(lights: int, *, keys: int, speed: int) -> MusicMode:
    if lights >= LONG_STRIP_LIGHTS:
        limits = _LONG_PIANO_KEYS_MIN, (lights * 3 + 4) // 5
    else:
        limits = (lights + 1) // 2, lights
    count = PianoKeyCount(piano_off_minimum(lights))
    return MusicMode(
        "piano_keys",
        MusicCode.piano_keys,
        MusicPreset(MUSIC_PALETTE, {"gradient": 0, "speed": speed, **count(keys)}),
        parameters={"gradient": _SWITCH_OFF, "key_count": MusicParameterSpec("number", keys, *limits, writes=count)},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.PIANO_KEYS,
    )


def capped_piano_keys(lights: int) -> MusicMode:
    """Long strips all start with the same number of keys."""
    keys = _CAPPED_PIANO_KEYS if lights >= LONG_STRIP_LIGHTS else lights * 3 // 4
    return _piano_keys(lights, keys=keys, speed=35 if lights > LONG_STRIP_LIGHTS else 10)


def scaled_piano_keys(lights: int) -> MusicMode:
    """Long strips start with more keys the longer they are."""
    keys = (lights * 3 + 9) // 10 if lights >= LONG_STRIP_LIGHTS else (lights * 3 + 3) // 4
    return _piano_keys(lights, keys=keys, speed=scaled_piano_speed(lights))


@dataclass(frozen=True)
class FountainDirection:
    lights: int
    fewest_pieces: int

    def __call__(self, direction: str) -> Mapping[str, int]:
        two_way = direction == "two_way"
        start = ("clockwise", "two_way", "counterclockwise").index(direction)
        if self.lights < LONG_STRIP_LIGHTS:
            length, count = 1, max(self.fewest_pieces, self.lights // (4 if two_way else 3))
        elif two_way:
            length, count = 2, (self.lights + 9) // 10
        else:
            length, count = 3, (self.lights * 8 + 49) // 50
        return {"start_point": start, "piece_len": length, "piece_num": count}


def fountain(lights: int, *, fewest_pieces: int) -> MusicMode:
    direction = FountainDirection(lights, fewest_pieces)
    return MusicMode(
        "fountain",
        MusicCode.fountain,
        MusicPreset(MUSIC_PALETTE, {**direction("two_way"), "speed": 85 if lights >= LONG_STRIP_LIGHTS else 80}),
        parameters={
            "direction": MusicParameterSpec(
                "select", "two_way", options=("clockwise", "counterclockwise", "two_way"), writes=direction
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Fountain",
    )


def _segment_count(count: int) -> Mapping[str, int]:
    return {"piece_count": count}


def _pieces_max(lights: int) -> int:
    return lights // 2 if lights < LONG_STRIP_LIGHTS else (lights + 4) // 5


def _day_and_night(pieces: int, *, speed: int, fastest: int, **count: MusicParameterSpec) -> MusicMode:
    return MusicMode(
        "day_and_night",
        MusicCode.day_and_night,
        MusicPreset(MUSIC_PALETTE, {"piece_count": pieces, "speed": speed, "gradient": 0}),
        parameters={**count, "speed": MusicParameterSpec("number", speed, 1, fastest), "gradient": _SWITCH_OFF},
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.DAY_AND_NIGHT,
    )


def _segments(lights: int, pieces: int) -> MusicParameterSpec:
    most = _pieces_max(lights)
    return MusicParameterSpec("number", min(pieces, most), min(pieces, 1), most, writes=_segment_count)


def _scaled_pieces(lights: int) -> int:
    return (lights * 7 + 49) // 50 if lights >= LONG_STRIP_LIGHTS else lights // 2


def day_and_night_speed(lights: int) -> int:
    return 20 if lights >= LONG_STRIP_LIGHTS else 10


def capped_day_and_night(lights: int) -> MusicMode:
    """Long strips all start with the same number of pieces."""
    pieces = _CAPPED_PIECES if lights >= LONG_STRIP_LIGHTS else lights // 2
    return _day_and_night(pieces, speed=20, fastest=100, segment_count=_segments(lights, pieces))


def scaled_day_and_night(lights: int) -> MusicMode:
    """Long strips start with more pieces the longer they are."""
    pieces = _scaled_pieces(lights)
    return _day_and_night(
        pieces,
        speed=day_and_night_speed(lights),
        fastest=_PIECE_SPEED_MAX,
        segment_count=_segments(lights, pieces),
    )


def day_and_night_by_speed(lights: int) -> MusicMode:
    """The piece count is fixed by the strip and sets the starting speed, which alone can be changed."""
    pieces = max(1, _scaled_pieces(lights))
    fastest = min(max(1, _pieces_max(lights)), _PIECE_SPEED_MAX)
    return _day_and_night(pieces, speed=min(pieces, fastest), fastest=fastest)


def panel_effect(slug: str, label: str, *, fewest_colours: int = 1) -> MusicMode:
    code = CountedPaletteMusic.PanelMode[slug]
    return MusicMode(
        slug,
        code,
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(fewest_colours, MUSIC_PALETTE_MAX),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=label,
    )


def _check_byte_settings(mode: MusicMode) -> None:
    if mode.colour_modes or mode.default_colour_mode is not None or mode.supports_calm:
        raise ValueError(f"counted-palette music selector {mode.slug} supports only mode and sensitivity")
    if mode.preset is None:
        if mode.parameters or mode.palette_range != (1, MUSIC_PALETTE_MAX):
            raise ValueError(f"counted-palette music mode {mode.slug} needs a preset for body settings")
        return
    for name, value in mode.preset.settings.items():
        channels = value if isinstance(value, tuple) else (value,)
        if (isinstance(value, tuple) and len(value) != _RGB_CHANNELS) or not all(
            isinstance(channel, int) and 0 <= channel <= _CHANNEL_MAX for channel in channels
        ):
            raise ValueError(f"counted-palette music preset field {name} must be a byte or RGB colour")
    for name, spec in mode.parameters.items():
        if (
            name not in mode.preset.settings
            or spec.allow_none
            or (spec.kind == "number" and not 0 <= spec.minimum <= spec.maximum <= _CHANNEL_MAX)
            or (spec.kind == "select" and not spec.wire_values)
        ):
            raise ValueError(f"counted-palette music parameter {name} needs a writable preset field")
        check_music_parameters(mode.slug, mode.parameters, {name: spec.default})
        if mode.preset.settings[name] != spec.settings(name, spec.default)[name]:
            raise ValueError(f"counted-palette music parameter {name} must match its preset default")


def counted_palette(
    *modes: MusicMode,
    upload: Callable[[int, Sequence[Rgb], Mapping[str, int | str | Rgb]], list[bytes]] = (
        counted_palette_music.music_body
    ),
    starts: Callable[[int, int, Mapping[str, int | str | Rgb]], bytes] = counted_palette_music.selector,
) -> tuple[MusicMode, ...]:
    """Effects whose upload counts its colours, and whose start command holds only a code and a sensitivity."""
    for mode in modes:
        _check_byte_settings(mode)
    return tuple(replace(mode, upload=upload, starts=starts, sensitivity_alone=True) for mode in modes)
