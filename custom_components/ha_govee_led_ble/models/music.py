"""Music mode data and shared music behaviour."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import IntEnum
from typing import Any, Literal, cast

from ..protocol.writers import counted_palette_music
from ..protocol.writers.counted_palette_music import CountedPaletteMusic
from ..protocol.writers.early_commands import Early
from ..protocol.writers.masked_music import Music as MaskedMusic
from ..protocol.writers.paired_colour import Music as PairedMusic
from ..protocol.writers.plain_music import Music as PlainMusic
from ..protocol.writers.standard_commands import Selectors
from .geometry import Recipe

MusicCode = Selectors.MusicMode
EarlyMusicCode = Early.MusicMode
EarlyBarCode = PairedMusic.EarlyMode

type Rgb = tuple[int, int, int]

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
MUSIC_PALETTE_MAX = 8
_DEFAULT_PERCENT = 100
_SCALED_SPEED_MAX = 50
_CHANNEL_MAX = 0xFF
_RGB_CHANNELS = 3
RGBIC_LONG_STRIP_LIGHTS = 30
_SEPARATION_POINT_MAX = 5
_HOPPING_BRIGHTNESS_MAX = 50
_PIANO_LONG_KEYS_MIN = 9


@dataclass(frozen=True)
class MusicParameterSpec:
    kind: Literal["number", "switch", "select", "colour"]
    default: int | bool | str | Rgb | None
    minimum: int = 0
    maximum: int = 0
    options: tuple[str, ...] = ()
    allow_none: bool = False
    wire_values: tuple[int, ...] = ()

    @classmethod
    def choice(cls, default: IntEnum, *options: IntEnum) -> MusicParameterSpec:
        choices = options or tuple(type(default))
        return cls("select", default.name, options=tuple(item.name for item in choices), wire_values=choices)

    def __post_init__(self) -> None:
        if self.wire_values and (
            self.kind != "select"
            or len(self.wire_values) != len(self.options)
            or any(not 0 <= value <= _CHANNEL_MAX for value in self.wire_values)
        ):
            raise ValueError("music parameter wire values must match the select options and fit in a byte")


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
    default_sensitivity: int | None = None  # None: Music.sensitivity
    colour_modes: tuple[Literal["auto", "specified"], ...] = ("auto", "specified")
    default_colour_mode: Literal["auto", "specified"] | None = "auto"
    default_colour: Rgb | None = None  # None: automatic, unless a fixed colour is asked for
    supports_calm: bool = False
    default_calm: bool = False
    parameters: Mapping[str, MusicParameterSpec] = field(default_factory=dict)
    palette_range: tuple[int, int] = (1, MUSIC_PALETTE_MAX)
    colour_targets: Mapping[str, int] = field(default_factory=dict)
    counted_palette: bool = False
    parts: Mapping[str, tuple[MusicMode, ...]] = field(default_factory=dict)  # what each part can play in this mode

    def __post_init__(self) -> None:
        minimum, maximum = self.palette_range
        if not 1 <= minimum <= maximum <= MUSIC_PALETTE_MAX:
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
        if self.preset is not None:
            if not minimum <= len(self.preset.palette) <= maximum:
                raise ValueError("music preset palette is outside its mode's range")
            object.__setattr__(self, "colour_modes", ())
            object.__setattr__(self, "default_colour_mode", None)


def music_for_parts(slug: str, code: int, parts: Mapping[str, tuple[MusicMode, ...]], **defaults: str) -> MusicMode:
    """A mode that plays one effect on each named part."""
    selected = {part: next(mode for mode in modes if mode.slug == defaults[part]) for part, modes in parts.items()}
    return MusicMode(
        slug,
        code,
        MusicPreset(MUSIC_PALETTE, {part: mode.code for part, mode in selected.items()}),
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
    )


SPRAWL_MUSIC_MODE = MusicMode(
    "sprawl",
    MusicCode.sprawl,
    MusicPreset(MUSIC_PALETTE, {"start_point": "out"}),
    parameters={"start_point": MusicParameterSpec("select", "out", options=("up", "out", "down"))},
    palette_range=(2, 8),
)
GRAFFITI_MUSIC_MODE = MusicMode("graffiti", MusicCode.graffiti, MusicPreset(MUSIC_PALETTE, {}), palette_range=(2, 8))


PLAIN_MUSIC_MODES = (
    MusicMode("energetic", PlainMusic.MusicMode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", PlainMusic.MusicMode.rhythm, colour_modes=(), default_colour_mode=None),
    MusicMode(
        "spectrum",
        PlainMusic.MusicMode.spectrum,
        colour_modes=("specified",),
        default_colour_mode="specified",
        default_colour=RED,
    ),
    MusicMode(
        "rolling",
        PlainMusic.MusicMode.rolling,
        colour_modes=("specified",),
        default_colour_mode="specified",
        default_colour=RED,
    ),
)
MASKED_MUSIC_MODES = (
    MusicMode("energetic", MaskedMusic.MusicMode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", MaskedMusic.MusicMode.rhythm, supports_calm=True),
    MusicMode("spectrum", MaskedMusic.MusicMode.spectrum),
    MusicMode("rolling", MaskedMusic.MusicMode.rolling),
)
STANDARD_MUSIC_MODES = (
    MusicMode("energetic", MusicCode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", MusicCode.rhythm, supports_calm=True),
    MusicMode("spectrum", MusicCode.spectrum),
    MusicMode("rolling", MusicCode.rolling),
)


@dataclass(frozen=True)
class MusicModeOverride:
    code: int | None = None
    colour_modes: tuple[Literal["auto", "specified"], ...] | None = None
    default_colour_mode: Literal["auto", "specified"] | None = None

    def __post_init__(self) -> None:
        if self.default_colour_mode is not None and (
            self.colour_modes is None or self.default_colour_mode not in self.colour_modes
        ):
            raise ValueError("the default music colour mode must be among its colour modes")


@dataclass(frozen=True)
class RgbicMusicOptions:
    scaled_piano: bool = False
    scaled_day_and_night: bool = False
    count_sets_speed: bool = False
    zero_fountain_pieces: bool = False
    include_shiny: bool = True
    soft_start: bool = False
    energetic_companion: bool = False


@dataclass(frozen=True)
class Music:
    modes: tuple[MusicMode, ...] = ()
    recipe: Recipe | None = None
    sensitivity_max: int = 99
    sensitivity_default: int | None = None  # what a mode starts with when none is asked for; None: the maximum
    rgbic: RgbicMusicOptions = field(default_factory=RgbicMusicOptions)
    mode_overrides: Mapping[str, MusicModeOverride] = field(default_factory=dict)
    body_format: Literal["standard", "counted_palette"] = "standard"
    write_body: Callable[..., list[bytes]] = counted_palette_music.music_body  # for counted palettes
    companion_sensitivity_only: bool = False
    sensitivity_only_modes: tuple[str, ...] = ()

    def has_preset(self, slug: str) -> bool:
        return any(mode.slug == slug and mode.preset is not None for mode in self.modes)

    def can_update_sensitivity(self, slug: str) -> bool:
        return self.format_for(slug) != "standard" or (
            (self.companion_sensitivity_only or slug in self.sensitivity_only_modes) and self.has_preset(slug)
        )

    def __post_init__(self) -> None:
        for mode in self.modes:
            if not (mode.counted_palette or self.body_format == "counted_palette"):
                continue
            if mode.colour_modes or mode.default_colour_mode is not None or mode.supports_calm:
                raise ValueError(f"counted-palette music selector {mode.slug} supports only mode and sensitivity")
            if mode.preset is None and (mode.parameters or mode.palette_range != (1, MUSIC_PALETTE_MAX)):
                raise ValueError(f"counted-palette music mode {mode.slug} needs a preset for body settings")
            if mode.preset is None:
                continue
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
                default = (
                    spec.wire_values[spec.options.index(str(spec.default))] if spec.kind == "select" else spec.default
                )
                if mode.preset.settings[name] != default:
                    raise ValueError(f"counted-palette music parameter {name} must match its preset default")

    def format_for(self, slug: str) -> Literal["standard", "counted_palette"]:
        return (
            "counted_palette"
            if any(mode.slug == slug and mode.counted_palette for mode in self.modes)
            else self.body_format
        )

    @property
    def sensitivity(self) -> int:
        return self.sensitivity_max if self.sensitivity_default is None else self.sensitivity_default

    def effective_sensitivity(self, requested: int | None) -> int:
        if requested is None:
            requested = self.sensitivity
        if requested < 0:
            raise ValueError("music sensitivity is outside model limits")
        return min(requested, self.sensitivity_max)


RGB_MUSIC = Music(modes=(MusicMode("dynamic", MusicCode.dynamic), MusicMode("soft", MusicCode.soft)))
_BLOOM_AND_SHINY = (
    MusicMode(
        "bloom",
        MusicCode.bloom,
        MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
        supports_calm=True,
    ),
    MusicMode(
        "shiny",
        MusicCode.shiny,
        MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
        supports_calm=True,
    ),
)
RGB_MUSIC_WITH_PALETTE = Music(modes=(*RGB_MUSIC.modes, *_BLOOM_AND_SHINY))


_ENERGETIC_COLOUR = MusicModeOverride(colour_modes=("auto", "specified"), default_colour_mode="auto")
PANEL_MUSIC = Music(
    modes=(
        MusicMode("splash", CountedPaletteMusic.PanelMode.splash, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode("orbit", CountedPaletteMusic.PanelMode.orbit, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode("ripple", CountedPaletteMusic.PanelMode.ripple, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode(
            "spring",
            CountedPaletteMusic.PanelMode.spring,
            MusicPreset(MUSIC_PALETTE, {}),
            counted_palette=True,
            palette_range=(2, 8),
        ),
        MusicMode(
            "meteor",
            CountedPaletteMusic.PanelMode.meteor,
            MusicPreset(MUSIC_PALETTE, {}),
            counted_palette=True,
            palette_range=(4, 8),
        ),
    ),
    recipe=Recipe.RGBIC,
    mode_overrides={
        "energetic": _ENERGETIC_COLOUR,
        "piano_keys": MusicModeOverride(code=MusicCode.piano_keys_alternate),
    },
    rgbic=RgbicMusicOptions(scaled_piano=True, scaled_day_and_night=True, zero_fountain_pieces=True),
)

FLOOR_LAMP_MUSIC = Music(
    modes=(
        MusicMode("energetic", Selectors.RhythmFlagMusicMode.energetic),
        MusicMode("rhythm", Selectors.RhythmFlagMusicMode.rhythm, supports_calm=True),
        MusicMode("bounce", Selectors.RhythmFlagMusicMode.bounce),
        MusicMode("hopping", Selectors.RhythmFlagMusicMode.hopping),
        MusicMode("beat", Selectors.RhythmFlagMusicMode.beat),
        MusicMode("spray", Selectors.RhythmFlagMusicMode.spray),
    )
)


def floor_lamp_music_with_presets(*, separation_speed: int) -> Music:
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
                MusicPreset(MUSIC_PALETTE, {"point": 2, "gradient": 0, "speed": separation_speed}),
                parameters={
                    "point": MusicParameterSpec("number", 2, 1, 3),
                    "gradient": MusicParameterSpec("switch", False),
                },
                palette_range=(2, 8),
            ),
        )
    )


def fountain_pieces(lights: int, *, two_way: bool, allow_zero: bool = False) -> tuple[int, int]:
    if lights < RGBIC_LONG_STRIP_LIGHTS:
        return 1, max(int(not allow_zero), lights // (4 if two_way else 3))
    if two_way:
        return 2, (lights + 9) // 10
    return 3, (lights * 8 + 49) // 50


def separation_speed(*, long: bool, gradient: bool) -> int:
    return (98 if gradient else 99) if long else (94 if gradient else 97)


def piano_off_minimum(lights: int) -> int:
    return 1 if lights >= RGBIC_LONG_STRIP_LIGHTS else max(1, (lights + 3) // 4)


def piano_off_maximum(minimum: int, keys: int) -> int:
    return max(minimum, keys // 2)


def piano_speed(lights: int, *, scaled: bool) -> int:
    fast = lights >= RGBIC_LONG_STRIP_LIGHTS if scaled else lights > RGBIC_LONG_STRIP_LIGHTS
    return 35 if fast else 10


def _day_and_night_count_max(lights: int) -> int:
    return max(1, lights // 2 if lights < RGBIC_LONG_STRIP_LIGHTS else (lights + 4) // 5)


def day_and_night_speed(lights: int, *, scaled: bool) -> int:
    return 10 if scaled and lights < RGBIC_LONG_STRIP_LIGHTS else 20


def bulb_music(modes: tuple[MusicMode, ...], lights: int) -> tuple[MusicMode, ...]:
    """Bulb-string piano keys and day and night presets, scaled to the installed bulbs."""

    def scaled(slug: str, settings: Mapping[str, int | str | Rgb]) -> dict[str, int]:
        if slug == "piano_keys":
            minimum = piano_off_minimum(lights)
            return {
                "speed": piano_speed(lights, scaled=True),
                "minimum_off": minimum,
                "maximum_off": piano_off_maximum(minimum, cast(int, settings["pieces"])),
            }
        return {"speed": day_and_night_speed(lights, scaled=True)} if slug == "day_and_night" else {}

    return tuple(
        replace(mode, preset=replace(mode.preset, settings={**mode.preset.settings, **changes}))
        if mode.preset is not None and (changes := scaled(mode.slug, mode.preset.settings))
        else mode
        for mode in modes
    )


def rgbic_music(lights: int, options: RgbicMusicOptions = RgbicMusicOptions()) -> Music:
    """The standard and companion music modes of the unified RGBIC strip screen, scaled to its IC count."""
    long = lights >= RGBIC_LONG_STRIP_LIGHTS
    if options.scaled_piano:
        piano_keys = (lights * 3 + (9 if long else 3)) // (10 if long else 4)
    else:
        piano_keys = 15 if long else (lights * 3) // 4
    piano_keys = max(1, piano_keys)
    piano_off_min = piano_off_minimum(lights)
    day_and_night_count = max(1, lights // 2)
    if long:
        day_and_night_count = (lights * 7 + 49) // 50 if options.scaled_day_and_night else 7
    day_and_night_max = _day_and_night_count_max(lights)
    day_and_night = day_and_night_speed(lights, scaled=options.scaled_day_and_night)
    if options.count_sets_speed:
        day_and_night_max = min(day_and_night_max, _SCALED_SPEED_MAX)
        day_and_night = min(day_and_night_count, day_and_night_max)
    fountain_length, fountain_count = fountain_pieces(lights, two_way=True, allow_zero=options.zero_fountain_pieces)
    energetic, *inline = STANDARD_MUSIC_MODES
    if options.energetic_companion:
        energetic = replace(
            energetic,
            preset=MusicPreset(MUSIC_PALETTE, {"fixed_colour": 1, "colour_low_byte": RED[2]}),
        )
    modes = (
        energetic,
        *inline,
        MusicMode(
            "separation",
            MusicCode.separation,
            MusicPreset(
                MUSIC_PALETTE, {"point": 3, "gradient": 0, "speed": separation_speed(long=long, gradient=False)}
            ),
        ),
        MusicMode(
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
        ),
        MusicMode(
            "piano_keys",
            MusicCode.piano_keys,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "gradient": 0,
                    "key_count": piano_keys,
                    "speed": piano_speed(lights, scaled=options.scaled_piano),
                    "off_minimum": piano_off_min,
                    "off_maximum": piano_off_maximum(piano_off_min, piano_keys),
                },
            ),
        ),
        MusicMode(
            "fountain",
            MusicCode.fountain,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "start_point": 1,
                    "piece_len": fountain_length,
                    "piece_num": fountain_count,
                    "speed": 85 if long else 80,
                },
            ),
        ),
        MusicMode(
            "day_and_night",
            MusicCode.day_and_night,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "piece_count": day_and_night_count,
                    "speed": day_and_night,
                    "gradient": 0,
                },
            ),
        ),
        *_BLOOM_AND_SHINY,
    )
    return Music(
        modes=tuple(
            replace(
                mode,
                default_calm=options.soft_start and mode.supports_calm,
                parameters=_rgbic_parameter_specs(mode.slug, lights, mode.preset.settings, options)
                if mode.preset is not None
                else {},
            )
            for mode in modes
            if options.include_shiny or mode.slug != "shiny"
        ),
        rgbic=options,
    )


def _rgbic_parameter_specs(
    slug: str, lights: int, preset: Mapping[str, Any], options: RgbicMusicOptions
) -> dict[str, MusicParameterSpec]:
    if slug in {"bloom", "shiny"}:
        return {}
    if slug == "separation":
        default = min(max(1, int(preset["point"])), _SEPARATION_POINT_MAX)
        return {
            "point": MusicParameterSpec("number", default, 1, _SEPARATION_POINT_MAX),
            "gradient": MusicParameterSpec("switch", bool(preset["gradient"])),
        }
    if slug == "hopping":
        background = None if tuple(preset["background"]) == NO_COLOUR else tuple(preset["background"])
        return {
            "background": MusicParameterSpec("colour", background, allow_none=True),
            "relative_brightness": MusicParameterSpec(
                "number", int(preset["rel_brightness"]), 0, _HOPPING_BRIGHTNESS_MAX
            ),
        }
    if slug == "piano_keys":
        key_min, key_max = (
            (max(1, (lights + 1) // 2), max(1, lights))
            if lights < RGBIC_LONG_STRIP_LIGHTS
            else (_PIANO_LONG_KEYS_MIN, max(_PIANO_LONG_KEYS_MIN, (lights * 3 + 4) // 5))
        )
        default = min(max(int(preset["key_count"]), key_min), key_max)
        return {
            "gradient": MusicParameterSpec("switch", bool(preset["gradient"])),
            "key_count": MusicParameterSpec("number", default, key_min, key_max),
        }
    if slug == "fountain":
        directions = ("clockwise", "counterclockwise", "two_way")
        selected = ("clockwise", "two_way", "counterclockwise")[int(preset["start_point"])]
        return {"direction": MusicParameterSpec("select", selected, options=directions)}
    if slug == "day_and_night":
        count_max = _day_and_night_count_max(lights)
        speed_max = _SCALED_SPEED_MAX if options.scaled_day_and_night else _DEFAULT_PERCENT
        if options.count_sets_speed:
            speed_max = min(count_max, speed_max)
        count = MusicParameterSpec("number", min(max(1, int(preset["piece_count"])), count_max), 1, count_max)
        return {
            **({} if options.count_sets_speed else {"segment_count": count}),
            "speed": MusicParameterSpec("number", int(preset["speed"]), 1, speed_max),
            "gradient": MusicParameterSpec("switch", bool(preset["gradient"])),
        }
    return {}


RGBIC_SLUGS: frozenset[str] = frozenset(mode.slug for mode in rgbic_music(1).modes)


def check_music_palette(mode: MusicMode, palette: Sequence[object]) -> None:
    minimum, maximum = mode.palette_range
    if mode.preset is None:
        raise ValueError(f"music mode {mode.slug} has no editable palette")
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
            if not isinstance(value, int) or isinstance(value, bool) or not spec.minimum <= value <= spec.maximum:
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
