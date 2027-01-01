"""Music mode data and shared music behaviour."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import IntEnum
from typing import TYPE_CHECKING, Any, Final, Literal, NamedTuple

from ..protocol.writers.register_brightness_commands import Commands
from ..protocol.writers.standard_commands import Selectors

if TYPE_CHECKING:
    from .music_replies import InlineMusicObservation
    from .product import Resolved
    from .upload_terms import LayeredReply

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


@dataclass(frozen=True)
class Repeated:
    """The lamp takes no new sensitivity: a start repeats the one it reported, or sends this before any report."""

    unreported: int

    def __post_init__(self) -> None:
        if not 0 <= self.unreported <= _CHANNEL_MAX:
            raise ValueError("the sensitivity sent for an unreported one must fit in a byte")


KEPT: Final = "kept"  # the next effect takes the sensitivity in force
EVERY_EFFECT: Final = "every effect"
NO_EFFECT: Final[frozenset[str]] = frozenset()
type Passes = frozenset[str] | Literal["every effect"]  # the effects a value in force passes between


def passes(among: Passes, slug: str) -> bool:
    return among == EVERY_EFFECT or slug in among


@dataclass(frozen=True, kw_only=True)
class CarryOver:
    """What the next effect picked keeps of the values in force."""

    sensitivity: Literal["kept"] | Repeated
    style: Passes
    colour_mode: Passes  # automatic or fixed
    colour: Passes  # the fixed colour and, on a lamp that picks them, the lights it is on
    colour_under_automatic: bool  # automatic colour is sent with the colour kept

    def named(self) -> frozenset[str]:
        return frozenset().union(
            *(each for each in (self.style, self.colour_mode, self.colour) if each != EVERY_EFFECT)
        )


@dataclass(frozen=True)
class MusicInForce:
    """The values last sent or reported; None: neither yet."""

    sensitivity: int | None = None
    calm: bool | None = None
    automatic: bool | None = None
    colour: Rgb | None = None
    target: str | None = None  # None: the whole light


NO_MUSIC = 0  # the code for a part that stays dark
BLACK: Rgb = (0x00, 0x00, 0x00)
NO_COLOUR: Rgb = (0x01, 0x01, 0x01)  # how a section or a music preset says it carries no colour
_CHANNEL_MAX = 0xFF
_COUNT_MAX = 0xFF  # a palette's colour count travels as one byte
_RGB_CHANNELS = 3


@dataclass(frozen=True)
class MusicParameterSpec:
    kind: Literal["number", "switch", "select", "colour"]
    default: int | bool | str | Rgb | None
    minimum: int | None = None  # a number's bounds; no other kind has any
    maximum: int | None = None
    options: tuple[str, ...] = ()
    allow_none: bool = field(kw_only=True)
    wire_values: tuple[int, ...] = ()
    writes: Callable[[Any], Mapping[str, int | str | Rgb]] | None = None  # None: the preset setting of the same name
    counted: bool | None = field(default=None, kw_only=True)  # a number: a count, not a percentage
    labels: Mapping[str, str] = field(default_factory=dict)  # the name of each option; a part's effects name themselves
    label: str = field(kw_only=True)  # the name of the setting

    @classmethod
    def number(
        cls,
        span: Span,
        writes: Callable[[Any], Mapping[str, int | str | Rgb]] | None = None,
        *,
        counted: bool,
        label: str,
    ) -> MusicParameterSpec:
        return cls(
            "number",
            span.start,
            span.low,
            span.high,
            writes=writes,
            counted=counted,
            allow_none=False,
            label=label,
        )

    @classmethod
    def choice(cls, default: IntEnum, *options: IntEnum, labels: Mapping[str, str], label: str) -> MusicParameterSpec:
        if default not in options:
            raise ValueError(f"the choice starts on {default.name}, which is not offered")
        names = tuple(item.name for item in options)
        return cls(
            "select",
            default.name,
            options=names,
            wire_values=options,
            labels=labels,
            allow_none=False,
            label=label,
        )

    def __post_init__(self) -> None:
        if not self.label:
            raise ValueError("a music parameter states its name")
        if (self.kind == "number") is (self.counted is None):
            raise ValueError("a number parameter, and no other, states whether it is a count")
        if (self.kind == "number") is (self.minimum is None) or (self.minimum is None) is not (self.maximum is None):
            raise ValueError("a number parameter, and no other, states its bounds")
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


BY_LAMP: Final = "by the lamp"  # started by the command the lamp's music states
UNSTATED: Final = "unstated"  # for the wrapper around an effect to state
type MusicUpload = Callable[[int, Sequence[Rgb], Mapping[str, int | str | Rgb]], list[bytes]] | Literal["unstated"]
type MusicStart = Callable[[int, int, Mapping[str, int | str | Rgb]], bytes] | Literal["by the lamp", "unstated"]


@dataclass(frozen=True)
class MusicMode:
    slug: str
    code: int
    preset: MusicPreset | None = None
    default_colour: Rgb | None = None  # what a fixed colour starts as; None without one
    default_calm: bool = field(kw_only=True)
    calm_settings: Mapping[bool, Mapping[str, int]] = field(default_factory=dict)  # what each style uploads
    sensitivity_alone: bool = field(kw_only=True)  # the reference changes it without a new upload
    parameters: Mapping[str, MusicParameterSpec] = field(default_factory=dict)
    palette_range: tuple[int, int] | None = None  # how many colours the preset may hold; None without one
    colour_targets: Mapping[str, int] = field(default_factory=dict)
    colour_target_labels: Mapping[str, str] = field(default_factory=dict)  # the name of each target
    upload: MusicUpload | None = None  # sends the preset; None without one
    starts: MusicStart = field(kw_only=True)
    parts: Mapping[str, tuple[MusicMode, ...]] = field(default_factory=dict)  # what each part can play in this mode
    label: str = field(kw_only=True)  # the name shown for it
    colour_modes: tuple[Literal["auto", "specified"], ...] = field(kw_only=True)  # () with a preset
    default_colour_mode: Literal["auto", "specified"] | None = field(kw_only=True)
    style_labels: tuple[str, str] | None = field(kw_only=True)  # its two responses, of a lamp that offers the pair

    @property
    def supports_calm(self) -> bool:
        return self.style_labels is not None

    def __post_init__(self) -> None:
        if (self.preset is None) is not (self.palette_range is None):
            raise ValueError("a music mode states a palette range when it has a preset, and only then")
        if self.palette_range and not 1 <= self.palette_range[0] <= self.palette_range[1] <= _COUNT_MAX:
            raise ValueError("invalid music palette range")
        if ("specified" in self.colour_modes) is (self.default_colour is None):
            raise ValueError("a music mode states a default colour when it takes a fixed colour, and only then")
        for name, spec in self.parameters.items():
            if spec.kind == "select" and name not in self.parts and not set(spec.options) <= spec.labels.keys():
                raise ValueError(f"music parameter {name} states a name for each option")
        if self.colour_targets.keys() != self.colour_target_labels.keys():
            raise ValueError("a music mode names each of its colour targets")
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
        if (self.preset is None) is not (self.upload is None):
            raise ValueError("a music mode states how its preset is uploaded when it has one, and only then")
        if self.preset is not None and self.palette_range is not None:
            minimum, maximum = self.palette_range
            if not minimum <= len(self.preset.palette) <= maximum:
                raise ValueError("music preset palette is outside its mode's range")
            if self.colour_modes or self.default_colour_mode is not None:
                raise ValueError("a music preset carries its colours, so the mode offers no colour choice")

    @property
    def starting_colour(self) -> Rgb | None:
        """The colour sent when none is asked for; None leaves it automatic."""
        return self.default_colour if self.default_colour_mode == "specified" else None


def calm_by_default(modes: Sequence[MusicMode]) -> tuple[MusicMode, ...]:
    """The modes of an editor that starts them in the soft style."""
    return tuple(replace(mode, default_calm=True) for mode in modes)


def music_for_parts(
    slug: str,
    code: int,
    parts: Mapping[str, tuple[MusicMode, ...]],
    *,
    label: str,
    part_labels: Mapping[str, str],
    palette: tuple[Rgb, ...],
    colours: tuple[int, int],
    sensitivity_alone: bool,
    upload: MusicUpload,
    starts: MusicStart,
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
                allow_none=False,
                label=part_labels[part],
            )
            for part, modes in parts.items()
        },
        parts=parts,
        palette_range=colours,
        upload=upload,
        starts=starts,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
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
    carry: CarryOver
    upload_reply: LayeredReply | None
    start_mode: str

    def __post_init__(self) -> None:
        count = len(self.modes)
        if len({mode.slug for mode in self.modes}) != count or len({mode.code for mode in self.modes}) != count:
            raise ValueError("music slugs and codes must be unique")
        if self.modes and self.mode(self.start_mode) is None:
            raise ValueError("the starting music mode is not offered")
        if not self.sensitivity_min <= self.sensitivity_start <= self.sensitivity_max:
            raise ValueError("the starting music sensitivity is outside the lamp's limits")
        if self.modes and not self.carry.named() <= {mode.slug for mode in self.modes}:
            raise ValueError("values carry between effects the lamp offers")

    def mode(self, slug: str) -> MusicMode | None:
        return next((mode for mode in self.modes if mode.slug == slug), None)

    def has_preset(self, slug: str) -> bool:
        return (mode := self.mode(slug)) is not None and mode.preset is not None

    def sent(
        self,
        kept: MusicInForce,
        slug: str,
        *,
        sensitivity: int | None,
        calm: bool | None,
        colour: Rgb | None,
        auto_colour: bool,
        target: str | None,
    ) -> MusicInForce:
        """The values in force once this effect has been sent."""
        mode = self.mode(slug)
        assert mode is not None
        calm = mode.default_calm if calm is None else calm
        if colour is None and not auto_colour:
            colour = mode.starting_colour
        coloured = "specified" in mode.colour_modes
        kept = self._keep(
            kept,
            slug,
            self.effective_sensitivity(sensitivity),
            calm if mode.supports_calm else None,
            colour is None if coloured else None,
            colour if coloured else None,
        )
        if colour is not None and passes(self.carry.colour, slug):
            kept = replace(kept, target=target)
        return kept

    def reported(self, kept: MusicInForce, code: int, detail: InlineMusicObservation) -> MusicInForce:
        """The values in force after the lamp's reply about the effect it plays."""
        mode = next((each for each in self.modes if each.code == code), None)
        if mode is None:
            return kept
        colour = detail.colour
        if detail.colours_by_target is not None:
            lights = None if kept.target is None else mode.colour_targets.get(kept.target)
            colour = detail.colours_by_target[lights]
        if detail.forgets_colour:
            kept = replace(kept, colour=None)
        automatic = False if colour is not None else True if detail.complete else None
        calm = None if detail.style is None else bool(detail.style) != detail.zero_is_calm
        return self._keep(kept, mode.slug, detail.sensitivity, calm, automatic, colour)

    def _keep(
        self,
        kept: MusicInForce,
        slug: str,
        sensitivity: int,
        calm: bool | None,
        automatic: bool | None,
        colour: Rgb | None,
    ) -> MusicInForce:
        """Take the values this effect passes on; one not given stays as it was."""
        carry = self.carry
        if carry.sensitivity == KEPT:
            kept = replace(kept, sensitivity=sensitivity)
        if calm is not None and passes(carry.style, slug):
            kept = replace(kept, calm=calm)
        if automatic is not None and passes(carry.colour_mode, slug):
            kept = replace(kept, automatic=automatic)
        if colour is not None and passes(carry.colour, slug):
            kept = replace(kept, colour=colour)
        return kept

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
        lights = model.lights if lights is None else lights
        modes = () if lights is None else modes(lights)
    if any(UNSTATED in (mode.starts, mode.upload) for mode in modes):
        raise ValueError("every music effect states its upload and its start")
    if modes and (spec.start is None) is any(mode.starts == BY_LAMP for mode in modes):
        raise ValueError("music states a start command when one of its effects uses it, and only then")
    return Music(
        modes,
        carry=spec.carry,
        upload_reply=spec.upload_reply,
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
            assert spec.minimum is not None and spec.maximum is not None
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
