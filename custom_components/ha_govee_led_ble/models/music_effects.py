"""Tools that build one uploaded effect each.  A lamp lists the ones it plays."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import IntEnum

from ..protocol.writers.counted_palette_music import CountedPaletteMusic
from .music import (
    NO_COLOUR,
    UNSTATED,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    MusicStart,
    MusicUpload,
    Rgb,
    Span,
    check_music_parameters,
)

_CHANNEL_MAX = 0xFF
_RGB_CHANNELS = 3
_START_POINTS = ("clockwise", "two_way", "counterclockwise")  # in the order of their wire numbers


@dataclass(frozen=True)
class SeparationGradient:
    speed: int
    blended_speed: int

    def __call__(self, gradient: bool) -> Mapping[str, int]:
        return {"gradient": int(gradient), "speed": self.blended_speed if gradient else self.speed}


def separation(
    *,
    code: IntEnum,
    label: str,
    point_label: str,
    gradient_label: str,
    palette: tuple[Rgb, ...],
    point: Span,
    gradient: bool,
    speeds: SeparationGradient,
    colours: tuple[int, int],
    sensitivity_alone: bool,
    upload: MusicUpload,
    starts: MusicStart,
) -> MusicMode:
    return MusicMode(
        "separation",
        code,
        MusicPreset(palette, {"point": point.start, **speeds(gradient)}),
        palette_range=colours,
        parameters={
            "point": MusicParameterSpec.number(point, counted=True, label=point_label),
            "gradient": MusicParameterSpec(
                "switch",
                gradient,
                writes=speeds,
                allow_none=False,
                label=gradient_label,
            ),
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=sensitivity_alone,
        upload=upload,
        starts=starts,
    )


def _hopping_background(colour: Rgb | None) -> Mapping[str, Rgb]:
    return {"background": NO_COLOUR if colour is None else colour}


def _hopping_brightness(level: int) -> Mapping[str, int]:
    return {"rel_brightness": level}


def hopping(
    *,
    code: IntEnum,
    label: str,
    background_label: str,
    brightness_label: str,
    palette: tuple[Rgb, ...],
    background: Rgb | None,
    brightness: Span,
    speed: int,
    piece_length: tuple[int, int],
    piece_count: tuple[int, int],
    colours: tuple[int, int],
    sensitivity_alone: bool,
    upload: MusicUpload,
    starts: MusicStart,
) -> MusicMode:
    """`piece_length` and `piece_count` are each a least and a most."""
    return MusicMode(
        "hopping",
        code,
        MusicPreset(
            palette,
            {
                **_hopping_background(background),
                **_hopping_brightness(brightness.start),
                "speed": speed,
                "piece_length_min": piece_length[0],
                "piece_length_max": piece_length[1],
                "piece_count_min": piece_count[0],
                "piece_count_max": piece_count[1],
            },
        ),
        parameters={
            "background": MusicParameterSpec(
                "colour", background, allow_none=True, writes=_hopping_background, label=background_label
            ),
            "relative_brightness": MusicParameterSpec.number(
                brightness, _hopping_brightness, counted=False, label=brightness_label
            ),
        },
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=sensitivity_alone,
        upload=upload,
        starts=starts,
    )


@dataclass(frozen=True)
class PianoKeyCount:
    off_minimum: int
    off_maximum: Callable[[int, int], int]  # from the fewest and the chosen keys

    def __call__(self, keys: int) -> Mapping[str, int]:
        return {
            "key_count": keys,
            "off_minimum": self.off_minimum,
            "off_maximum": self.off_maximum(self.off_minimum, keys),
        }


def piano_keys(
    *,
    code: IntEnum,
    label: str,
    gradient_label: str,
    keys_label: str,
    palette: tuple[Rgb, ...],
    keys: Span,
    gradient: bool,
    speed: int,
    count: PianoKeyCount,
    colours: tuple[int, int],
    sensitivity_alone: bool,
    upload: MusicUpload,
    starts: MusicStart,
) -> MusicMode:
    return MusicMode(
        "piano_keys",
        code,
        MusicPreset(palette, {"gradient": int(gradient), "speed": speed, **count(keys.start)}),
        parameters={
            "gradient": MusicParameterSpec(
                "switch",
                gradient,
                allow_none=False,
                label=gradient_label,
            ),
            "key_count": MusicParameterSpec.number(keys, count, counted=True, label=keys_label),
        },
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=sensitivity_alone,
        upload=upload,
        starts=starts,
    )


@dataclass(frozen=True)
class FountainDirection:
    pieces: Mapping[str, tuple[int, int]]  # length and number of pieces in each direction

    def __call__(self, direction: str) -> Mapping[str, int]:
        length, number = self.pieces[direction]
        return {"start_point": _START_POINTS.index(direction), "piece_len": length, "piece_num": number}


def fountain(
    *,
    code: IntEnum,
    label: str,
    setting_label: str,
    palette: tuple[Rgb, ...],
    pieces: Mapping[str, tuple[int, int]],
    directions: tuple[str, ...],
    direction: str,
    direction_labels: Mapping[str, str],
    speed: int,
    colours: tuple[int, int],
    sensitivity_alone: bool,
    upload: MusicUpload,
    starts: MusicStart,
) -> MusicMode:
    flow = FountainDirection(pieces)
    return MusicMode(
        "fountain",
        code,
        MusicPreset(palette, {**flow(direction), "speed": speed}),
        parameters={
            "direction": MusicParameterSpec(
                "select",
                direction,
                options=directions,
                writes=flow,
                labels=direction_labels,
                allow_none=False,
                label=setting_label,
            )
        },
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=sensitivity_alone,
        upload=upload,
        starts=starts,
    )


def _segment_count(count: int) -> Mapping[str, int]:
    return {"piece_count": count}


def day_and_night(
    pieces: int,
    *,
    code: IntEnum,
    label: str,
    count_label: str,
    speed_label: str,
    gradient_label: str,
    palette: tuple[Rgb, ...],
    count: Span | None,
    speed: Span,
    gradient: bool,
    colours: tuple[int, int],
    sensitivity_alone: bool,
    upload: MusicUpload,
    starts: MusicStart,
) -> MusicMode:
    """`count` limits a chosen number of pieces; without it the number stays as it starts."""
    counted = (
        {}
        if count is None
        else {"segment_count": MusicParameterSpec.number(count, _segment_count, counted=True, label=count_label)}
    )
    return MusicMode(
        "day_and_night",
        code,
        MusicPreset(palette, {"piece_count": pieces, "speed": speed.start, "gradient": int(gradient)}),
        parameters={
            **counted,
            "speed": MusicParameterSpec.number(speed, counted=False, label=speed_label),
            "gradient": MusicParameterSpec(
                "switch",
                gradient,
                allow_none=False,
                label=gradient_label,
            ),
        },
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=sensitivity_alone,
        upload=upload,
        starts=starts,
    )


def panel_effect(
    slug: str,
    label: str,
    *,
    palette: tuple[Rgb, ...],
    colours: tuple[int, int],
    sensitivity_alone: bool,
) -> MusicMode:
    code = CountedPaletteMusic.PanelMode[slug]
    return MusicMode(
        slug,
        code,
        MusicPreset(palette, {}),
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=sensitivity_alone,
        upload=UNSTATED,
        starts=UNSTATED,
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
            or (
                spec.minimum is not None
                and spec.maximum is not None
                and not 0 <= spec.minimum <= spec.maximum <= _CHANNEL_MAX
            )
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
    return tuple(replace(mode, upload=upload if mode.preset else None, starts=starts) for mode in modes)
