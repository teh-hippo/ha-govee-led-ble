"""Tools that build one uploaded strip effect each, for a light count.  A lamp lists the ones it plays."""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from ..protocol.writers.standard_commands import Selectors
from .music import (
    FLOOR_LAMP_MUSIC,
    MUSIC_PALETTE,
    NO_COLOUR,
    RED,
    STANDARD_MUSIC_MODES,
    Music,
    MusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Rgb,
    RgbicMusicOptions,
)

LONG_STRIP_LIGHTS = 30
_SWITCH_OFF = MusicParameterSpec("switch", False)
_CAPPED_PIANO_KEYS = 15
_CAPPED_PIECES = 7
_LONG_PIANO_KEYS_MIN = 9
_PIECE_SPEED_MAX = 50


BLOOM = MusicMode(
    "bloom",
    MusicCode.bloom,
    MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
    supports_calm=True,
    calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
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
)
SPRAWL = MusicMode(
    "sprawl",
    MusicCode.sprawl,
    MusicPreset(MUSIC_PALETTE, {"start_point": "out"}),
    parameters={"start_point": MusicParameterSpec("select", "out", options=("up", "out", "down"))},
    palette_range=(2, 8),
)
GRAFFITI = MusicMode("graffiti", MusicCode.graffiti, MusicPreset(MUSIC_PALETTE, {}), palette_range=(2, 8))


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
        limits = max(1, (lights + 1) // 2), lights
    keys = max(1, keys)
    count = PianoKeyCount(piano_off_minimum(lights))
    return MusicMode(
        "piano_keys",
        MusicCode.piano_keys,
        MusicPreset(MUSIC_PALETTE, {"gradient": 0, "speed": speed, **count(keys)}),
        parameters={"gradient": _SWITCH_OFF, "key_count": MusicParameterSpec("number", keys, *limits, writes=count)},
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
    )


def _segment_count(count: int) -> Mapping[str, int]:
    return {"piece_count": count}


def _pieces_max(lights: int) -> int:
    return max(1, lights // 2 if lights < LONG_STRIP_LIGHTS else (lights + 4) // 5)


def _day_and_night(pieces: int, *, speed: int, fastest: int, **count: MusicParameterSpec) -> MusicMode:
    return MusicMode(
        "day_and_night",
        MusicCode.day_and_night,
        MusicPreset(MUSIC_PALETTE, {"piece_count": pieces, "speed": speed, "gradient": 0}),
        parameters={**count, "speed": MusicParameterSpec("number", speed, 1, fastest), "gradient": _SWITCH_OFF},
    )


def _segments(lights: int, pieces: int) -> MusicParameterSpec:
    most = _pieces_max(lights)
    return MusicParameterSpec("number", min(pieces, most), 1, most, writes=_segment_count)


def _scaled_pieces(lights: int) -> int:
    return max(1, (lights * 7 + 49) // 50 if lights >= LONG_STRIP_LIGHTS else lights // 2)


def day_and_night_speed(lights: int) -> int:
    return 20 if lights >= LONG_STRIP_LIGHTS else 10


def capped_day_and_night(lights: int) -> MusicMode:
    """Long strips all start with the same number of pieces."""
    pieces = _CAPPED_PIECES if lights >= LONG_STRIP_LIGHTS else max(1, lights // 2)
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
    pieces = _scaled_pieces(lights)
    fastest = min(_pieces_max(lights), _PIECE_SPEED_MAX)
    return _day_and_night(pieces, speed=min(pieces, fastest), fastest=fastest)


_DEFAULT_OPTIONS = RgbicMusicOptions()


def rgbic_music(lights: int, options: RgbicMusicOptions = _DEFAULT_OPTIONS) -> Music:
    """The unified strip screen's effects, for lamps that do not list their own."""
    energetic, *inline = STANDARD_MUSIC_MODES
    if options.energetic_companion:
        energetic = replace(
            energetic, preset=MusicPreset(MUSIC_PALETTE, {"fixed_colour": 1, "colour_low_byte": RED[2]})
        )
    if options.count_sets_speed:
        day_and_night = day_and_night_by_speed(lights)
    else:
        day_and_night = (scaled_day_and_night if options.scaled_day_and_night else capped_day_and_night)(lights)
    modes = (
        energetic,
        *inline,
        separation(lights),
        hopping(lights),
        (scaled_piano_keys if options.scaled_piano else capped_piano_keys)(lights),
        fountain(lights, fewest_pieces=int(not options.zero_fountain_pieces)),
        day_and_night,
        BLOOM,
        *((SHINY,) if options.include_shiny else ()),
    )
    return Music(
        modes=tuple(replace(mode, default_calm=options.soft_start and mode.supports_calm) for mode in modes),
        rgbic=options,
    )


RGBIC_SLUGS: frozenset[str] = frozenset(mode.slug for mode in rgbic_music(1).modes)


def floor_lamp_music_with_presets(lights: int) -> Music:
    gradient = SeparationGradient(lights)
    energetic, *others = FLOOR_LAMP_MUSIC.modes
    return Music(
        modes=(
            replace(energetic, default_colour=RED),
            *others,
            MusicMode(
                "skittles", Selectors.RhythmFlagMusicMode.skittles, MusicPreset(MUSIC_PALETTE, {}), palette_range=(2, 8)
            ),
            MusicMode("torch", Selectors.RhythmFlagMusicMode.torch, MusicPreset(MUSIC_PALETTE, {})),
            MusicMode(
                "candy_crush",
                Selectors.RhythmFlagMusicMode.candy_crush,
                MusicPreset(MUSIC_PALETTE, {}),
                palette_range=(3, 8),
            ),
            MusicMode(
                "fusion", Selectors.RhythmFlagMusicMode.fusion, MusicPreset(MUSIC_PALETTE, {}), palette_range=(2, 8)
            ),
            MusicMode(
                "shiny", Selectors.RhythmFlagMusicMode.shiny, MusicPreset(MUSIC_PALETTE, {}), palette_range=(4, 8)
            ),
            MusicMode(
                "separation",
                Selectors.RhythmFlagMusicMode.separation,
                MusicPreset(MUSIC_PALETTE, {"point": 2, **gradient(False)}),
                parameters={
                    "point": MusicParameterSpec("number", 2, 1, 3),
                    "gradient": MusicParameterSpec("switch", False, writes=gradient),
                },
                palette_range=(2, 8),
            ),
        )
    )
