"""Tools that build one uploaded effect each.  A lamp lists the ones it plays."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from ..protocol.writers.counted_palette_music import CountedPaletteMusic
from . import music_labels
from .music import (
    NO_COLOUR,
    MusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Rgb,
    Span,
    check_music_parameters,
)

LONG_STRIP_LIGHTS = 30
_CHANNEL_MAX = 0xFF
_RGB_CHANNELS = 3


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


def separation(
    lights: int, *, palette: tuple[Rgb, ...], point: Span, gradient: bool, colours: tuple[int, int]
) -> MusicMode:
    fade = SeparationGradient(lights)
    return MusicMode(
        "separation",
        MusicCode.separation,
        MusicPreset(palette, {"point": point.start, **fade(gradient)}),
        palette_range=colours,
        parameters={
            "point": MusicParameterSpec.number(point, counted=True),
            "gradient": MusicParameterSpec("switch", gradient, writes=fade),
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SEPARATION,
        default_calm=False,
        sensitivity_alone=False,
    )


def _hopping_background(colour: Rgb | None) -> Mapping[str, Rgb]:
    return {"background": NO_COLOUR if colour is None else colour}


def _hopping_brightness(level: int) -> Mapping[str, int]:
    return {"rel_brightness": level}


def hopping(
    lights: int, *, palette: tuple[Rgb, ...], background: Rgb | None, brightness: Span, colours: tuple[int, int]
) -> MusicMode:
    return MusicMode(
        "hopping",
        MusicCode.hopping,
        MusicPreset(
            palette,
            {
                **_hopping_background(background),
                **_hopping_brightness(brightness.start),
                "speed": 98,
                "piece_length_min": 1,
                "piece_length_max": 3,
                "piece_count_min": max(1, (lights * 6 + 49) // 50),
                "piece_count_max": max(1, (lights * 2 + 4) // 5),
            },
        ),
        parameters={
            "background": MusicParameterSpec("colour", background, allow_none=True, writes=_hopping_background),
            "relative_brightness": MusicParameterSpec.number(brightness, _hopping_brightness, counted=False),
        },
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.HOPPING,
        default_calm=False,
        sensitivity_alone=False,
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


def piano_keys(
    lights: int, *, palette: tuple[Rgb, ...], keys: Span, gradient: bool, speed: int, colours: tuple[int, int]
) -> MusicMode:
    count = PianoKeyCount(piano_off_minimum(lights))
    return MusicMode(
        "piano_keys",
        MusicCode.piano_keys,
        MusicPreset(palette, {"gradient": int(gradient), "speed": speed, **count(keys.start)}),
        parameters={
            "gradient": MusicParameterSpec("switch", gradient),
            "key_count": MusicParameterSpec.number(keys, count, counted=True),
        },
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.PIANO_KEYS,
        default_calm=False,
        sensitivity_alone=False,
    )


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


def fountain(
    lights: int,
    *,
    palette: tuple[Rgb, ...],
    directions: tuple[str, ...],
    direction: str,
    direction_labels: Mapping[str, str],
    fewest_pieces: int,
    colours: tuple[int, int],
) -> MusicMode:
    flow = FountainDirection(lights, fewest_pieces)
    return MusicMode(
        "fountain",
        MusicCode.fountain,
        MusicPreset(palette, {**flow(direction), "speed": 85 if lights >= LONG_STRIP_LIGHTS else 80}),
        parameters={
            "direction": MusicParameterSpec(
                "select", direction, options=directions, writes=flow, labels=direction_labels
            )
        },
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Fountain",
        default_calm=False,
        sensitivity_alone=False,
    )


def _segment_count(count: int) -> Mapping[str, int]:
    return {"piece_count": count}


def day_and_night(
    pieces: int, *, palette: tuple[Rgb, ...], count: Span | None, speed: Span, gradient: bool, colours: tuple[int, int]
) -> MusicMode:
    """`count` limits a chosen number of pieces; without it the number stays as it starts."""
    counted = {} if count is None else {"segment_count": MusicParameterSpec.number(count, _segment_count, counted=True)}
    return MusicMode(
        "day_and_night",
        MusicCode.day_and_night,
        MusicPreset(palette, {"piece_count": pieces, "speed": speed.start, "gradient": int(gradient)}),
        parameters={
            **counted,
            "speed": MusicParameterSpec.number(speed, counted=False),
            "gradient": MusicParameterSpec("switch", gradient),
        },
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.DAY_AND_NIGHT,
        default_calm=False,
        sensitivity_alone=False,
    )


def panel_effect(slug: str, label: str, *, palette: tuple[Rgb, ...], colours: tuple[int, int]) -> MusicMode:
    code = CountedPaletteMusic.PanelMode[slug]
    return MusicMode(
        slug,
        code,
        MusicPreset(palette, {}),
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=label,
        default_calm=False,
        sensitivity_alone=False,
    )


def _check_byte_settings(mode: MusicMode) -> None:
    if mode.colour_modes or mode.default_colour_mode is not None or mode.supports_calm:
        raise ValueError(f"counted-palette music selector {mode.slug} supports only mode and sensitivity")
    if mode.preset is None:
        if mode.parameters:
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
    upload: Callable[[int, Sequence[Rgb], Mapping[str, int | str | Rgb]], list[bytes]],
    starts: Callable[[int, int, Mapping[str, int | str | Rgb]], bytes],
) -> tuple[MusicMode, ...]:
    """Effects whose upload counts its colours, and whose start command holds only a code and a sensitivity."""
    for mode in modes:
        _check_byte_settings(mode)
    return tuple(replace(mode, upload=upload, starts=starts, sensitivity_alone=True) for mode in modes)
