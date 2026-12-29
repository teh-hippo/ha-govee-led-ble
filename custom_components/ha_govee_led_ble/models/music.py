"""Music mode data and shared music behaviour."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import IntEnum
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

from ..protocol.writers import effect_bodies
from ..protocol.writers.register_brightness_commands import Commands
from ..protocol.writers.standard_commands import Selectors

if TYPE_CHECKING:
    from .product import Resolved

MusicCode = Selectors.MusicMode
FloorMusicCode = Selectors.RhythmFlagMusicMode
Mode0cMusicCode = Commands.MusicMode

type Rgb = tuple[int, int, int]


class Span(NamedTuple):
    """What an effect's setting may be, and where it starts."""

    low: int
    high: int
    start: int


RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET = (
    (0xFF, 0x00, 0x00),
    (0xFF, 0x7F, 0x00),
    (0xFF, 0xFF, 0x00),
    (0x00, 0xFF, 0x00),
    (0x00, 0x00, 0xFF),
    (0x00, 0xFF, 0xFF),
    (0x8B, 0x00, 0xFF),
)
MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)
NO_MUSIC = 0  # the code for a part that stays dark
NO_COLOUR: Rgb = (0x01, 0x01, 0x01)  # how a music preset says a setting carries no colour
_CHANNEL_MAX = 0xFF
_COUNT_MAX = 0xFF  # a palette's colour count travels as one byte
_RGB_CHANNELS = 3


@dataclass(frozen=True)
class MusicParameterSpec:
    kind: Literal["number", "switch", "select", "colour"]
    default: int | bool | str | Rgb | None
    minimum: int = 0
    maximum: int = 0
    options: tuple[str, ...] = ()
    allow_none: bool = False
    wire_values: tuple[int, ...] = ()
    writes: Callable[[Any], Mapping[str, int | str | Rgb]] | None = None  # None: the preset setting of the same name
    counted: bool | None = field(default=None, kw_only=True)  # a number: a count, not a percentage
    labels: Mapping[str, str] = field(default_factory=dict)  # options whose names are not just their words

    @classmethod
    def number(
        cls, span: Span, writes: Callable[[Any], Mapping[str, int | str | Rgb]] | None = None, *, counted: bool
    ) -> MusicParameterSpec:
        return cls("number", span.start, span.low, span.high, writes=writes, counted=counted)

    @classmethod
    def choice(cls, default: IntEnum, *options: IntEnum) -> MusicParameterSpec:
        if default not in options:
            raise ValueError(f"the choice starts on {default.name}, which is not offered")
        return cls("select", default.name, options=tuple(item.name for item in options), wire_values=options)

    def __post_init__(self) -> None:
        if (self.kind == "number") is (self.counted is None):
            raise ValueError("a number parameter, and no other, states whether it is a count")
        if self.wire_values and (
            self.kind != "select"
            or len(self.wire_values) != len(self.options)
            or any(not 0 <= value <= _CHANNEL_MAX for value in self.wire_values)
        ):
            raise ValueError("music parameter wire values must match the select options and fit in a byte")

    def settings(self, name: str, value: Any) -> Mapping[str, int | str | Rgb]:
        """What choosing this value changes in the mode's preset."""
        if self.writes is not None:
            return self.writes(value)
        if self.wire_values:
            return {name: self.wire_values[self.options.index(value)]}
        return {name: int(value) if isinstance(value, bool) else value}


@dataclass(frozen=True)
class MusicPreset:
    """What a music mode is uploaded with before it starts: its palette and its settings, each named as the music
    body's schema names that mode's fields."""

    palette: tuple[Rgb, ...]
    settings: Mapping[str, int | str | Rgb]


@dataclass(frozen=True)
class MusicMode:
    slug: str
    code: int
    preset: MusicPreset | None = None
    default_colour: Rgb | None = None  # None: automatic, unless a fixed colour is asked for
    default_calm: bool = field(kw_only=True)
    calm_settings: Mapping[bool, Mapping[str, int]] = field(default_factory=dict)  # what each style uploads
    sensitivity_alone: bool = field(kw_only=True)  # the reference changes it without a new upload
    parameters: Mapping[str, MusicParameterSpec] = field(default_factory=dict)
    palette_range: tuple[int, int] | None = None  # how many colours the preset may hold; None without one
    colour_targets: Mapping[str, int] = field(default_factory=dict)
    upload: Callable[[int, Sequence[Rgb], Mapping[str, int | str | Rgb]], list[bytes]] = effect_bodies.music_body
    starts: Callable[[int, int, Mapping[str, int | str | Rgb]], bytes] | None = None  # None: the lamp's start command
    parts: Mapping[str, tuple[MusicMode, ...]] = field(default_factory=dict)  # what each part can play in this mode
    label: str = field(kw_only=True)  # the name shown for it
    colour_modes: tuple[Literal["auto", "specified"], ...] = field(kw_only=True)  # () with a preset
    default_colour_mode: Literal["auto", "specified"] | None = field(kw_only=True)
    supports_calm: bool = field(kw_only=True)

    def __post_init__(self) -> None:
        if (self.preset is None) is not (self.palette_range is None):
            raise ValueError("a music mode states a palette range when it has a preset, and only then")
        if self.palette_range and not 1 <= self.palette_range[0] <= self.palette_range[1] <= _COUNT_MAX:
            raise ValueError("invalid music palette range")
        if self.colour_targets and (
            self.preset is not None
            or "specified" not in self.colour_modes
            or any(
                not isinstance(key, str) or not key or not isinstance(mask, int) or isinstance(mask, bool) or mask <= 0
                for key, mask in self.colour_targets.items()
            )
            or len(set(self.colour_targets.values())) != len(self.colour_targets)
        ):
            raise ValueError("music colour targets need distinct positive masks and a fixed-colour selector")
        if self.preset is not None and self.palette_range is not None:
            minimum, maximum = self.palette_range
            if not minimum <= len(self.preset.palette) <= maximum:
                raise ValueError("music preset palette is outside its mode's range")
            if self.colour_modes or self.default_colour_mode is not None:
                raise ValueError("a music preset carries its colours, so the mode offers no colour choice")


def calm_by_default(modes: Sequence[MusicMode]) -> tuple[MusicMode, ...]:
    """The modes of an editor that starts them in the soft style."""
    return tuple(replace(mode, default_calm=True) for mode in modes)


def music_for_parts(
    slug: str,
    code: int,
    parts: Mapping[str, tuple[MusicMode, ...]],
    *,
    label: str,
    palette: tuple[Rgb, ...],
    colours: tuple[int, int],
    sensitivity_alone: bool,
    **defaults: str,
) -> MusicMode:
    """A mode that plays one effect on each named part."""
    selected = {part: next(mode for mode in modes if mode.slug == defaults[part]) for part, modes in parts.items()}
    return MusicMode(
        slug,
        code,
        MusicPreset(palette, {part: mode.code for part, mode in selected.items()}),
        parameters={
            part: MusicParameterSpec(
                "select",
                defaults[part],
                options=tuple(mode.slug for mode in modes),
                wire_values=tuple(mode.code for mode in modes),
            )
            for part, modes in parts.items()
        },
        parts=parts,
        palette_range=colours,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=label,
        default_calm=False,
        sensitivity_alone=sensitivity_alone,
    )


@dataclass(frozen=True)
class Music:
    """The effects a lamp plays at its light count."""

    modes: tuple[MusicMode, ...]
    sensitivity_min: int
    sensitivity_max: int
    sensitivity_start: int
    kept_sensitivity: int | None  # the lamp never takes a new one: repeat what it reported, or send this
    keeps_choices: bool  # an effect starts with the style, and colour, the lamp last reported
    keeps_colour: bool  # an effect starts in the fixed colour the lamp last reported, not in automatic colour
    start_mode: str

    def __post_init__(self) -> None:
        count = len(self.modes)
        if len({mode.slug for mode in self.modes}) != count or len({mode.code for mode in self.modes}) != count:
            raise ValueError("music slugs and codes must be unique")
        if self.modes and self.mode(self.start_mode) is None:
            raise ValueError("the starting music mode is not offered")
        if not self.sensitivity_min <= self.sensitivity_start <= self.sensitivity_max:
            raise ValueError("the starting music sensitivity is outside the lamp's limits")
        if self.kept_sensitivity is not None and not 0 <= self.kept_sensitivity <= _CHANNEL_MAX:
            raise ValueError("the sensitivity sent for an unreported one must fit in a byte")

    def mode(self, slug: str) -> MusicMode | None:
        return next((mode for mode in self.modes if mode.slug == slug), None)

    def has_preset(self, slug: str) -> bool:
        return (mode := self.mode(slug)) is not None and mode.preset is not None

    def can_update_sensitivity(self, slug: str) -> bool:
        return (mode := self.mode(slug)) is not None and mode.sensitivity_alone

    def effective_sensitivity(self, requested: int | None) -> int:
        if requested is None:
            return self.sensitivity_start
        if requested < self.sensitivity_min:
            raise ValueError("music sensitivity is outside model limits")
        return min(requested, self.sensitivity_max)


def bind_music(model: Resolved, *, lights: int | None = None) -> Music | None:
    """The lamp's effects for the installed light count."""
    spec = model.music_spec
    if spec is None:
        return None
    modes = spec.programmes
    if not isinstance(modes, tuple):
        lights = lights or model.lights
        modes = modes(lights) if lights else ()
    if spec.start is None and any(mode.starts is None for mode in modes):
        raise ValueError("music needs a start command")
    return Music(
        modes,
        kept_sensitivity=spec.kept_sensitivity,
        keeps_choices=spec.keeps_choices,
        keeps_colour=spec.keeps_colour,
        sensitivity_min=spec.sensitivity.low,
        sensitivity_max=spec.sensitivity.high,
        sensitivity_start=spec.sensitivity.start,
        start_mode=spec.start_mode,
    )


def check_music_palette(mode: MusicMode, palette: Sequence[object]) -> None:
    if mode.palette_range is None:
        raise ValueError(f"music mode {mode.slug} has no editable palette")
    minimum, maximum = mode.palette_range
    if not minimum <= len(palette) <= maximum:
        raise ValueError(f"music palette must contain {minimum} to {maximum} colours")


def check_music_parameters(
    slug: str,
    specs: Mapping[str, MusicParameterSpec],
    parameters: Mapping[str, Any],
) -> dict[str, Any]:
    unknown = set(parameters) - set(specs)
    if unknown:
        raise ValueError(f"{slug} has no music parameter {min(unknown)}")
    checked = dict(parameters)
    for name, value in parameters.items():
        spec = specs[name]
        if spec.kind == "switch":
            if not isinstance(value, bool):
                raise ValueError(f"music parameter {name} must be true or false")
        elif spec.kind == "number":
            if (
                not isinstance(value, int)
                or isinstance(value, bool)
                or not (value == spec.default or spec.minimum <= value <= spec.maximum)
            ):
                raise ValueError(f"music parameter {name} must be an integer from {spec.minimum} to {spec.maximum}")
        elif spec.kind == "select":
            if not isinstance(value, str) or value not in spec.options:
                raise ValueError(f"music parameter {name} must be one of {', '.join(spec.options)}")
        elif value is None:
            if not spec.allow_none:
                raise ValueError(f"music parameter {name} cannot be null")
        else:
            if isinstance(value, (str, bytes)) or not isinstance(value, Sequence) or len(value) != _RGB_CHANNELS:
                raise ValueError(f"music parameter {name} must be an RGB colour")
            if any(
                not isinstance(channel, int) or isinstance(channel, bool) or not 0 <= channel <= _CHANNEL_MAX
                for channel in value
            ):
                raise ValueError(f"music parameter {name} must be an RGB colour")
            checked[name] = (value[0], value[1], value[2])
    return checked
