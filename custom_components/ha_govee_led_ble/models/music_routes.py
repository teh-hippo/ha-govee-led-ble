"""Bind declared onboard music programmes to their selectors and settings."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import TYPE_CHECKING, Literal

from ..protocol.converters import BarMask
from ..protocol.writers import early_commands, masked_music, paired_colour, plain_music, standard_commands, whole_music
from ..protocol.writers.compact_music import CompactMusic
from ..protocol.writers.counted_palette_music import BulbMusic, ChromaticMusic, CountedPaletteMusic
from . import music
from .geometry import Recipe
from .music import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    MUSIC_PALETTE_MAX,
    NO_COLOUR,
    RED,
    STANDARD_MUSIC_MODES,
    EarlyBarCode,
    EarlyMusicCode,
    Music,
    MusicCode,
    MusicMode,
    MusicModeOverride,
    MusicParameterSpec,
    MusicPreset,
    RgbicMusicOptions,
)

if TYPE_CHECKING:
    from .product import Music as Specification
    from .product import Resolved


_BACKLIGHT_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_BACKLIGHT_STYLE = {
    "style": MusicParameterSpec.choice(
        CountedPaletteMusic.BacklightStyle.soft,
        CountedPaletteMusic.BacklightStyle.dynamic,
        CountedPaletteMusic.BacklightStyle.soft,
    )
}

_BACKLIGHT = Music(
    body_format="counted_palette",
    modes=(
        MusicMode(
            "rhythm",
            CountedPaletteMusic.BacklightMode.rhythm,
            MusicPreset(MUSIC_PALETTE, {"style": CountedPaletteMusic.BacklightStyle.soft}),
            parameters=_BACKLIGHT_STYLE,
        ),
        MusicMode("expansion", CountedPaletteMusic.BacklightMode.expansion, _BACKLIGHT_PALETTE),
        MusicMode("piano", CountedPaletteMusic.BacklightMode.piano, _BACKLIGHT_PALETTE, palette_range=(2, 8)),
        MusicMode("pulse", CountedPaletteMusic.BacklightMode.pulse, _BACKLIGHT_PALETTE),
        MusicMode("flowing", CountedPaletteMusic.BacklightMode.flowing, _BACKLIGHT_PALETTE, palette_range=(2, 8)),
        MusicMode("rolling", CountedPaletteMusic.BacklightMode.rolling, _BACKLIGHT_PALETTE),
    ),
)

_POLE_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_POLE_SOFT_PALETTE = MusicPreset(
    (
        (255, 100, 100),
        (255, 125, 10),
        (255, 255, 10),
        (30, 255, 30),
        (10, 255, 255),
        (5, 10, 255),
        (200, 20, 255),
    ),
    {},
)

_POLE_PART_MODES = ("touching", "rhythm", "hopping", "fusion", "luminous", "fantasy", "stippling", "splash", "spring")

_POLE_PART_CODES = tuple(CountedPaletteMusic.PoleMode[slug] for slug in _POLE_PART_MODES)

_POLE = Music(
    body_format="counted_palette",
    modes=(
        MusicMode(
            "paired",
            CountedPaletteMusic.PoleMode.paired,
            MusicPreset(
                MUSIC_PALETTE,
                {"pole": CountedPaletteMusic.PoleMode.hopping, "base": CountedPaletteMusic.PoleMode.rhythm},
            ),
            paired=True,
            parameters={
                "pole": MusicParameterSpec.choice(CountedPaletteMusic.PoleMode.hopping, *_POLE_PART_CODES),
                "base": MusicParameterSpec.choice(CountedPaletteMusic.PoleMode.rhythm, *_POLE_PART_CODES),
            },
        ),
        MusicMode(
            "touching",
            CountedPaletteMusic.PoleMode.touching,
            MusicPreset(MUSIC_PALETTE, {"style": 1}),
            palette_range=(2, 8),
        ),
        MusicMode(
            "rhythm",
            CountedPaletteMusic.PoleMode.rhythm,
            MusicPreset(MUSIC_PALETTE, {"style": 0, "gradient": 1, "colour": 0}),
            paired_preset=MusicPreset(MUSIC_PALETTE, {"style": 0, "gradient": 0, "colour": 0}),
            palette_range=(2, 8),
        ),
        MusicMode(
            "hopping",
            CountedPaletteMusic.PoleMode.hopping,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "base_colour": NO_COLOUR,
                    "relative_brightness": 25,
                    "speed": 98,
                    "length_min": 1,
                    "length_max": 3,
                    "count_min": 18,
                    "count_max": 58,
                },
            ),
            parameters={
                "base_colour": MusicParameterSpec("colour", NO_COLOUR),
                "relative_brightness": MusicParameterSpec("number", 25, minimum=0, maximum=50),
            },
        ),
        MusicMode("fusion", CountedPaletteMusic.PoleMode.fusion, _POLE_PALETTE, palette_range=(2, 8)),
        MusicMode(
            "luminous",
            CountedPaletteMusic.PoleMode.luminous,
            MusicPreset(MUSIC_PALETTE, {"point": 3, "gradient": 0}),
            palette_range=(4, 8),
        ),
        MusicMode("fantasy", CountedPaletteMusic.PoleMode.fantasy, _POLE_PALETTE),
        MusicMode("stippling", CountedPaletteMusic.PoleMode.stippling, _POLE_SOFT_PALETTE),
        MusicMode("splash", CountedPaletteMusic.PoleMode.splash, _POLE_SOFT_PALETTE),
        MusicMode("spring", CountedPaletteMusic.PoleMode.spring, _POLE_PALETTE, palette_range=(2, 8)),
    ),
)

_BASS_BASS = {"heavy_bass": MusicParameterSpec("switch", False)}

_BASS_PALETTE = MusicPreset(MUSIC_PALETTE, {"heavy_bass": 0})

_BASS_DYNAMIC = CountedPaletteMusic.MusicStyle.dynamic

_BASS_MODES = CountedPaletteMusic.BarMode

_BASS = Music(
    body_format="counted_palette",
    modes=(
        MusicMode("energetic", _BASS_MODES.energetic, _BASS_PALETTE, parameters=_BASS_BASS),
        MusicMode(
            "rhythm",
            _BASS_MODES.rhythm,
            MusicPreset(MUSIC_PALETTE, {"style": _BASS_DYNAMIC, "heavy_bass": 0}),
            parameters={"style": MusicParameterSpec.choice(_BASS_DYNAMIC), **_BASS_BASS},
        ),
        MusicMode("jumping_ball", _BASS_MODES.jumping_ball, _BASS_PALETTE, parameters=_BASS_BASS, palette_range=(3, 8)),
        MusicMode("luminous", _BASS_MODES.luminous, _BASS_PALETTE, parameters=_BASS_BASS),
        MusicMode("beat", _BASS_MODES.beat, MusicPreset((RED, GREEN, BLUE), {"heavy_bass": 0}), parameters=_BASS_BASS),
        MusicMode("torch", _BASS_MODES.torch, _BASS_PALETTE, parameters=_BASS_BASS),
        MusicMode("rainbow_ring", _BASS_MODES.rainbow_ring, _BASS_PALETTE, parameters=_BASS_BASS),
        MusicMode("glitter", _BASS_MODES.glitter, _BASS_PALETTE, parameters=_BASS_BASS),
    ),
)

_HEADS_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_HEADS_STYLE = MusicPreset(MUSIC_PALETTE, {"style": CountedPaletteMusic.MusicStyle.dynamic})

_HEADS_STYLE_PARAMETERS = {"style": MusicParameterSpec.choice(CountedPaletteMusic.MusicStyle.dynamic)}

_HEADS = Music(
    body_format="counted_palette",
    modes=(
        MusicMode("stippling", CountedPaletteMusic.HeadsMode.stippling, _HEADS_PALETTE),
        MusicMode("rhythm", CountedPaletteMusic.HeadsMode.rhythm, _HEADS_STYLE, parameters=_HEADS_STYLE_PARAMETERS),
        MusicMode(
            "hopping",
            CountedPaletteMusic.HeadsMode.hopping,
            MusicPreset(MUSIC_PALETTE, {"base_colour": NO_COLOUR, "relative_brightness": 25}),
            parameters={
                "base_colour": MusicParameterSpec("colour", NO_COLOUR),
                "relative_brightness": MusicParameterSpec("number", 25, minimum=1, maximum=100),
            },
        ),
        MusicMode("colourful", CountedPaletteMusic.HeadsMode.colourful, _HEADS_PALETTE, palette_range=(2, 8)),
        MusicMode("luminous", CountedPaletteMusic.HeadsMode.luminous, _HEADS_PALETTE, palette_range=(4, 8)),
        MusicMode("rolling", CountedPaletteMusic.HeadsMode.rolling, _HEADS_PALETTE),
        MusicMode(
            "bloom",
            CountedPaletteMusic.HeadsMode.bloom,
            _HEADS_STYLE,
            parameters=_HEADS_STYLE_PARAMETERS,
            palette_range=(2, 8),
        ),
    ),
)

_SIDE_PALETTE = MusicPreset(MUSIC_PALETTE, {})

_SIDE_CALM = MusicPreset(MUSIC_PALETTE, {"style": CountedPaletteMusic.MusicStyle.soft})

_SIDE_STYLE = {"style": MusicParameterSpec.choice(CountedPaletteMusic.MusicStyle.soft)}

_SIDE = Music(
    body_format="counted_palette",
    modes=(
        MusicMode("stippling", CountedPaletteMusic.SideMode.stippling, _SIDE_PALETTE),
        MusicMode(
            "bloom", CountedPaletteMusic.SideMode.bloom, _SIDE_CALM, parameters=_SIDE_STYLE, palette_range=(2, 8)
        ),
        MusicMode("shiny", CountedPaletteMusic.SideMode.shiny, _SIDE_CALM, parameters=_SIDE_STYLE),
        MusicMode("rhythm", CountedPaletteMusic.SideMode.rhythm, MusicPreset(MUSIC_PALETTE, {"gradient": 1})),
        MusicMode("flowing_light", CountedPaletteMusic.SideMode.flowing_light, _SIDE_PALETTE, palette_range=(2, 8)),
        MusicMode("luminous", CountedPaletteMusic.SideMode.luminous, _SIDE_PALETTE, palette_range=(4, 8)),
        MusicMode(
            "hopping",
            CountedPaletteMusic.SideMode.hopping,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "base_colour": (0, 0, 0),
                    "relative_brightness": 25,
                    "speed": 98,
                    "length_min": 1,
                    "length_max": 3,
                    "count_min": 2,
                    "count_max": 4,
                },
            ),
        ),
        MusicMode(
            "combined",
            CountedPaletteMusic.SideMode.combined,
            MusicPreset(
                MUSIC_PALETTE,
                {"side": CountedPaletteMusic.SideMode.bloom, "top": CountedPaletteMusic.SideMode.stippling},
            ),
            paired=True,
        ),
    ),
)

_CHROMATIC_PRIMARY = (RED, GREEN, BLUE)

_CHROMATIC_VERTICAL = MusicParameterSpec.choice(ChromaticMusic.Direction.down)


def _chromatic_vertical(slug: str) -> MusicMode:
    return MusicMode(
        slug,
        ChromaticMusic.ModeCode[slug],
        MusicPreset(_CHROMATIC_PRIMARY, {"direction": ChromaticMusic.Direction.down}),
        palette_range=(2, 8),
        parameters={"direction": _CHROMATIC_VERTICAL},
    )


def _chromatic_switched(slug: str, setting: str) -> MusicMode:
    return MusicMode(
        slug,
        ChromaticMusic.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE, {setting: 0}),
        parameters={setting: MusicParameterSpec("switch", False)},
    )


_CHROMATIC = Music(
    body_format="counted_palette",
    modes=(
        MusicMode("cover", ChromaticMusic.ModeCode.cover, MusicPreset(_CHROMATIC_PRIMARY, {}), palette_range=(2, 8)),
        _chromatic_vertical("flowing_light"),
        _chromatic_switched("color_painting", "scatter"),
        MusicMode("fire", ChromaticMusic.ModeCode.fire, MusicPreset(MUSIC_PALETTE, {})),
        _chromatic_switched("light_waves", "sync"),
        _chromatic_vertical("smudge"),
        _chromatic_switched("rhythm", "soft"),
        MusicMode("sway", ChromaticMusic.ModeCode.sway, MusicPreset(MUSIC_PALETTE, {})),
        MusicMode(
            "hopping",
            ChromaticMusic.ModeCode.hopping,
            MusicPreset(MUSIC_PALETTE, {"background": NO_COLOUR}),
            palette_range=(4, 8),
            parameters={"background": MusicParameterSpec("colour", NO_COLOUR)},
        ),
        MusicMode(
            "flow",
            ChromaticMusic.ModeCode.flow,
            MusicPreset(MUSIC_PALETTE, {"direction": BulbMusic.FlowDirection.forward, "groups": 2}),
            parameters={
                "direction": MusicParameterSpec.choice(BulbMusic.FlowDirection.forward),
                "groups": MusicParameterSpec("number", 2, minimum=1, maximum=3),
            },
        ),
        MusicMode(
            "separation",
            ChromaticMusic.ModeCode.separation,
            MusicPreset(MUSIC_PALETTE, {"direction": BulbMusic.Direction.spread}),
            palette_range=(2, 8),
            parameters={"direction": MusicParameterSpec.choice(BulbMusic.Direction.spread)},
        ),
        MusicMode("luminous", ChromaticMusic.ModeCode.luminous, MusicPreset(MUSIC_PALETTE, {}), palette_range=(4, 8)),
    ),
)

_COMPACT_SOFT = CompactMusic.Style.soft

_COMPACT_UP = CompactMusic.VerticalDirection.up

_COMPACT_LEFT = CompactMusic.HorizontalDirection.left

_COMPACT_STYLE = {"style": MusicParameterSpec.choice(_COMPACT_SOFT)}

_COMPACT_GRADIENT = {"gradient": MusicParameterSpec("switch", True)}

_COMPACT_VERTICAL_GRADIENT = {**_COMPACT_GRADIENT, "direction": MusicParameterSpec.choice(_COMPACT_UP)}


def _compact_preset(
    slug: str, parameters: dict[str, MusicParameterSpec], minimum_colours: int = 1, **settings: int
) -> MusicMode:
    return MusicMode(
        slug,
        CompactMusic.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE, settings),
        colour_modes=(),
        default_colour_mode=None,
        parameters=parameters,
        palette_range=(minimum_colours, MUSIC_PALETTE_MAX),
    )


_COMPACT = Music(
    body_format="compact",
    modes=(
        _compact_preset("energetic", _COMPACT_STYLE, style=_COMPACT_SOFT),
        _compact_preset("rhythm", _COMPACT_STYLE, style=_COMPACT_SOFT),
        _compact_preset("spectrum", _COMPACT_GRADIENT, 3, gradient=1),
        _compact_preset("rolling", _COMPACT_VERTICAL_GRADIENT, 2, gradient=1, direction=_COMPACT_UP),
        _compact_preset("separation", _COMPACT_GRADIENT, 2, gradient=1),
        _compact_preset("hopping", {"gradient": MusicParameterSpec("switch", False)}, gradient=0, companion=25),
        _compact_preset("fountain", _COMPACT_VERTICAL_GRADIENT, 2, gradient=1, direction=_COMPACT_UP),
        _compact_preset("meteor", {"direction": MusicParameterSpec.choice(_COMPACT_LEFT)}, direction=_COMPACT_LEFT),
    ),
)


def _bulb_mode(slug: str, limits: tuple[int, int] = (1, 8), **settings: int | tuple[int, int, int]) -> MusicMode:
    return MusicMode(
        slug,
        BulbMusic.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE[: limits[1]], settings),
        counted_palette=True,
        palette_range=limits,
        colour_modes=(),
        default_colour_mode=None,
    )


_BULB_ROLLING = MusicParameterSpec.choice(
    BulbMusic.Direction.spread, BulbMusic.Direction.left, BulbMusic.Direction.right, BulbMusic.Direction.spread
)

_BULB_SEPARATION = MusicParameterSpec.choice(BulbMusic.Direction.spread)

_BULB = Music(
    modes=(
        *(mode for mode in STANDARD_MUSIC_MODES if mode.slug == "rhythm"),
        _bulb_mode("sway"),
        replace(
            _bulb_mode("flow", direction=BulbMusic.FlowDirection.forward, groups=2, lights_per_group=5),
            parameters={
                "direction": MusicParameterSpec.choice(BulbMusic.FlowDirection.forward),
                "groups": MusicParameterSpec("number", 2, 1, 3),
            },
        ),
        replace(
            _bulb_mode("star", base_colour=(0, 0, 255), distance=3),
            parameters={"base_colour": MusicParameterSpec("colour", (0, 0, 255))},
        ),
        _bulb_mode("twinkle"),
        replace(
            _bulb_mode("hopping", background=NO_COLOUR, brightness=3),
            parameters={"background": MusicParameterSpec("colour", NO_COLOUR)},
        ),
        replace(_bulb_mode("rolling", direction=BulbMusic.Direction.spread), parameters={"direction": _BULB_ROLLING}),
        replace(
            _bulb_mode("day_and_night", pieces=3, speed=10),
            parameters={"pieces": MusicParameterSpec("number", 3, 1, 3)},
        ),
        _bulb_mode("piano_keys", (1, 5), fade=0, pieces=5, speed=10, minimum_off=4, maximum_off=4),
        replace(
            _bulb_mode("separation", (2, 8), direction=BulbMusic.Direction.spread),
            parameters={"direction": _BULB_SEPARATION},
        ),
    ),
    recipe=Recipe.BULB,
)


def bar_music(
    *,
    colour_targets: tuple[str, ...],
    rhythm_calm: bool,
    beat_colours: tuple[int, int],
    rainbow_ring_colours: tuple[int, int],
) -> Music:
    targets = {name: BarMask[name] for name in colour_targets}
    return Music(
        modes=(
            MusicMode("energetic", MusicCode.energetic, colour_targets=targets),
            MusicMode("rhythm", MusicCode.rhythm, supports_calm=rhythm_calm, colour_targets=targets),
            MusicMode("impact", MusicCode.impact, colour_targets=targets),
            MusicMode("spray", MusicCode.spray, colour_targets=targets),
            MusicMode("beat", MusicCode.beat_palette, MusicPreset((RED, GREEN, BLUE), {}), palette_range=beat_colours),
            MusicMode("torch", MusicCode.torch, MusicPreset(MUSIC_PALETTE, {})),
            MusicMode(
                "rainbow_ring",
                MusicCode.shiny_palette,
                MusicPreset(MUSIC_PALETTE, {}),
                palette_range=rainbow_ring_colours,
            ),
            MusicMode("glitter", MusicCode.glitter_palette, MusicPreset(MUSIC_PALETTE, {})),
        )
    )


def camera_music(
    *,
    energetic: tuple[Literal["auto", "specified"], ...],
    painting: tuple[Literal["single", "multi"], ...],
    companion_sensitivity_only: bool,
) -> Music:
    changes = tuple(CountedPaletteMusic.ColourChange[name] for name in painting)
    default = changes[-1]
    return Music(
        companion_sensitivity_only=companion_sensitivity_only,
        modes=(
            *STANDARD_MUSIC_MODES,
            MusicMode(
                "splash", CountedPaletteMusic.CameraMode.splash, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "spring", CountedPaletteMusic.CameraMode.spring, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "painting",
                CountedPaletteMusic.CameraMode.painting,
                MusicPreset(MUSIC_PALETTE, {"colour_change": default}),
                parameters={"colour_change": MusicParameterSpec.choice(default, *changes)},
                counted_palette=True,
            ),
            MusicMode(
                "beat",
                CountedPaletteMusic.CameraMode.beat,
                MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.BeatDirection.clockwise}),
                parameters={"direction": MusicParameterSpec.choice(CountedPaletteMusic.BeatDirection.clockwise)},
                counted_palette=True,
            ),
            MusicMode(
                "windmill",
                CountedPaletteMusic.CameraMode.windmill,
                MusicPreset(MUSIC_PALETTE, {}),
                palette_range=(2, 8),
                counted_palette=True,
            ),
            MusicMode(
                "flowing_light",
                CountedPaletteMusic.CameraMode.flowing_light,
                MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.FlowDirection.right}),
                parameters={"direction": MusicParameterSpec.choice(CountedPaletteMusic.FlowDirection.right)},
                counted_palette=True,
            ),
        ),
        recipe=Recipe.RGBIC,
        rgbic=RgbicMusicOptions(
            scaled_piano=True,
            scaled_day_and_night=True,
            zero_fountain_pieces=True,
            include_shiny=False,
            soft_start=True,
        ),
        mode_overrides={"energetic": MusicModeOverride(colour_modes=energetic, default_colour_mode=energetic[0])},
    )


_ENERGETIC_COLOUR = MusicModeOverride(colour_modes=("auto", "specified"), default_colour_mode="auto")

_PANEL = Music(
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

_SPLASH = Music(
    modes=(
        MusicMode("splash", CountedPaletteMusic.StripMode.splash, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode("orbit", CountedPaletteMusic.StripMode.orbit, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode("ripple", CountedPaletteMusic.StripMode.ripple, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True),
        MusicMode(
            "spring",
            CountedPaletteMusic.StripMode.spring,
            MusicPreset(MUSIC_PALETTE, {}),
            counted_palette=True,
            palette_range=(2, 8),
        ),
        MusicMode(
            "meteor",
            CountedPaletteMusic.StripMode.meteor,
            MusicPreset(MUSIC_PALETTE, {}),
            counted_palette=True,
            palette_range=(4, 8),
        ),
    ),
    recipe=Recipe.RGBIC,
    mode_overrides={"energetic": _ENERGETIC_COLOUR},
    rgbic=RgbicMusicOptions(scaled_piano=True, scaled_day_and_night=True),
    companion_sensitivity_only=True,
)

_ORIGINAL = Music(
    modes=(
        MusicMode("energetic", EarlyMusicCode.energetic, colour_modes=(), default_colour_mode=None),
        MusicMode("rhythm", EarlyMusicCode.rhythm, supports_calm=True),
        MusicMode("spectrum", EarlyMusicCode.spectrum),
        MusicMode("rolling", EarlyMusicCode.rolling),
    )
)

_BUILTIN = (
    MusicMode("energetic", EarlyMusicCode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", EarlyMusicCode.rhythm_without_style),
    MusicMode("spectrum", EarlyMusicCode.spectrum),
    MusicMode("rolling", EarlyMusicCode.rolling),
)

_PAIRED_TARGETS = {target.name: target for target in BarMask}

_PAIRED_BASE_MODES = (
    MusicMode("energetic", MusicCode.energetic, colour_targets=_PAIRED_TARGETS),
    MusicMode("rhythm", MusicCode.rhythm, supports_calm=True, colour_targets=_PAIRED_TARGETS),
    MusicMode("impact", MusicCode.impact, colour_targets=_PAIRED_TARGETS),
    MusicMode("spray", MusicCode.spray, colour_targets=_PAIRED_TARGETS),
)

_PAIRED_EARLY_CODES = {
    "energetic": MusicModeOverride(code=EarlyBarCode.energetic),
    "rhythm": MusicModeOverride(code=EarlyBarCode.rhythm),
    "impact": MusicModeOverride(code=EarlyBarCode.impact),
    "spray": MusicModeOverride(code=EarlyBarCode.spray),
}

_PAIRED = (
    *_PAIRED_BASE_MODES,
    MusicMode("beat", MusicCode.beat_palette, MusicPreset((RED, GREEN, BLUE), {}), palette_range=(2, 8)),
    MusicMode("torch", MusicCode.torch, MusicPreset(MUSIC_PALETTE, {})),
    MusicMode("rainbow_ring", MusicCode.shiny_palette, MusicPreset(MUSIC_PALETTE, {}), palette_range=(6, 8)),
    MusicMode("glitter", MusicCode.glitter_palette, MusicPreset(MUSIC_PALETTE, {})),
)

_CURTAIN_MODE = CountedPaletteMusic.CurtainMode

_CURTAIN_LEFT = CountedPaletteMusic.FlowDirection.left

_CURTAIN_MIXED = CountedPaletteMusic.Outline.mixed

_CURTAIN_RANDOM = CountedPaletteMusic.MistPosition.random

_CURTAIN_UP = CountedPaletteMusic.VerticalDirection.up

_CURTAIN_MUSIC = (
    MusicMode(
        "meteor_shower",
        _CURTAIN_MODE.meteor_shower,
        MusicPreset(MUSIC_PALETTE, {"direction": _CURTAIN_LEFT}),
        parameters={"direction": MusicParameterSpec.choice(_CURTAIN_LEFT)},
    ),
    MusicMode("cross_star", _CURTAIN_MODE.cross_star, MusicPreset(MUSIC_PALETTE, {})),
    MusicMode(
        "dream_colour",
        _CURTAIN_MODE.dream_colour,
        MusicPreset(MUSIC_PALETTE, {"shape": _CURTAIN_MIXED}),
        parameters={"shape": MusicParameterSpec.choice(_CURTAIN_MIXED)},
    ),
    MusicMode(
        "floating_mist",
        _CURTAIN_MODE.floating_mist,
        MusicPreset(MUSIC_PALETTE, {"position": _CURTAIN_RANDOM}),
        parameters={"position": MusicParameterSpec.choice(_CURTAIN_RANDOM)},
    ),
    MusicMode(
        "spectrum",
        _CURTAIN_MODE.spectrum,
        MusicPreset(MUSIC_PALETTE, {"ball_colour": (255, 255, 255), "direction": _CURTAIN_UP, "colourful_effect": 1}),
        parameters={
            "direction": MusicParameterSpec.choice(_CURTAIN_UP),
            "colourful_effect": MusicParameterSpec("switch", True),
            "ball_colour": MusicParameterSpec("colour", (255, 255, 255)),
        },
    ),
    MusicMode("falling_sand", _CURTAIN_MODE.falling_sand, MusicPreset(MUSIC_PALETTE, {})),
)

_CURTAIN = (
    *_CURTAIN_MUSIC,
    MusicMode("colour_flip", _CURTAIN_MODE.colour_flip, MusicPreset(MUSIC_PALETTE, {})),
    MusicMode(
        "christmas_night",
        _CURTAIN_MODE.christmas_night,
        MusicPreset(MUSIC_PALETTE, {"base_colour": BLUE}),
        parameters={"base_colour": MusicParameterSpec("colour", BLUE)},
    ),
)

_OUTDOOR_DIRECTION = MusicParameterSpec.choice(CountedPaletteMusic.Rotation.clockwise)

_OUTDOOR = Music(
    body_format="counted_palette",
    modes=(
        *(mode for mode in STANDARD_MUSIC_MODES if mode.slug == "energetic"),
        MusicMode(
            "shiny",
            CountedPaletteMusic.OutdoorMode.shiny,
            MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 10, "maximum_brightness": 100, "speed": 8}),
        ),
        MusicMode(
            "jumping",
            CountedPaletteMusic.OutdoorMode.jumping,
            MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.Rotation.clockwise}),
            palette_range=(2, 8),
            parameters={"direction": _OUTDOOR_DIRECTION},
        ),
        MusicMode(
            "hopping",
            CountedPaletteMusic.OutdoorMode.hopping,
            MusicPreset(MUSIC_PALETTE, {"background": (0, 0, 0), "relative_brightness": 15}),
            parameters={
                "background": MusicParameterSpec("colour", (0, 0, 0)),
                "relative_brightness": MusicParameterSpec("number", 15, minimum=0, maximum=50),
            },
        ),
        MusicMode(
            "firefly", CountedPaletteMusic.OutdoorMode.firefly, MusicPreset(MUSIC_PALETTE, {}), palette_range=(4, 8)
        ),
        MusicMode(
            "rolling",
            CountedPaletteMusic.OutdoorMode.rolling,
            MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.Rotation.clockwise}),
            parameters={"direction": _OUTDOOR_DIRECTION},
        ),
    ),
)

_COUNTED = {
    "backlight": _BACKLIGHT,
    "pole": _POLE,
    "bass": _BASS,
    "heads": _HEADS,
    "side": _SIDE,
    "chromatic": _CHROMATIC,
    "outdoor": _OUTDOOR,
}

_SELECTORS: dict[str, Callable[..., bytes]] = {
    "music": standard_commands.music_selector,
    "scaled_music": standard_commands.music_selector,
    "compact_music": standard_commands.music_selector,
    "counted_palette": standard_commands.music_selector,
    "bulb_music": standard_commands.music_selector,
    "early_music": early_commands.music_selector,
    "keep_music_setting": plain_music.retained_selector,
    "plain_music": plain_music.music_selector,
    "masked_music": masked_music.music_selector,
    "short_energetic": masked_music.short_energetic_selector,
    "styled_music": whole_music.music_selector,
    "single_music": whole_music.single_music_selector,
    "rhythm_flag": standard_commands.rhythm_flag_music_selector,
    "legacy_bar_music": paired_colour.legacy_music,
    "paired_music": paired_colour.music,
}


def music_selector(model: Resolved) -> Callable[..., bytes]:
    """Select the writer for the declared start operation."""
    spec = model.music_spec
    if spec is None:
        return standard_commands.music_selector
    if spec.start.name == "early_video_music":
        from .h6199.music import early_selector  # noqa: PLC0415 - product packages import this binder.

        return early_selector
    if spec.start.name == "hdmi_music":
        from .h8604.music import selector  # noqa: PLC0415 - product packages import this binder.

        return selector
    return _SELECTORS[spec.start.name]


def _rgbic(spec: Specification, options: Mapping[str, object]) -> Music:
    scaled = spec.start.name == "scaled_music"
    companion = "companion" in options
    extras = {"sprawl": music.SPRAWL_MUSIC_MODE, "graffiti": music.GRAFFITI_MUSIC_MODE}
    extra = options.get("extra", ())
    if not isinstance(extra, tuple):
        raise ValueError("Expected a tuple of extra music programmes")
    sensitivity_only = options.get("sensitivity_only", ())
    if not isinstance(sensitivity_only, tuple):
        raise ValueError("Expected a tuple of sensitivity-only music programmes")
    return Music(
        modes=tuple(extras[name] for name in extra),
        recipe=Recipe.RGBIC,
        companion_sensitivity_only=companion,
        sensitivity_only_modes=sensitivity_only,
        rgbic=RgbicMusicOptions(
            scaled_piano=scaled,
            scaled_day_and_night=scaled,
            positional_day_and_night=companion or bool(options.get("positional")),
            zero_fountain_pieces=spec.start.options.get("fountain_pieces") == 0,
            energetic_companion=companion or "extra" in options or bool(options.get("energetic_companion")),
        ),
    )


def _strip(spec: Specification, *, uploaded: bool) -> Music:
    modes: tuple[MusicMode, ...]
    match spec.start.name:
        case "plain_music" | "keep_music_setting":
            modes = music.PLAIN_MUSIC_MODES
        case "masked_music" | "short_energetic":
            modes = music.MASKED_MUSIC_MODES
        case "early_music":
            modes = _BUILTIN
        case _:
            modes = STANDARD_MUSIC_MODES
    return Music(modes=modes, recipe=Recipe.RGBIC if uploaded else None)


def _programmes(model: Resolved, spec: Specification) -> Music:
    menu = spec.programmes
    if isinstance(menu, Music):
        return menu
    options = menu.options
    extended = options.get("extended")
    match menu.name:
        case "programmes":
            if spec.start.name == "compact_music":
                return _COMPACT
            return _COUNTED[str(options["family"])]
        case "curtain_programmes":
            return Music(body_format="counted_palette", modes=_CURTAIN if extended else _CURTAIN_MUSIC)
        case "floor_programmes":
            if not extended:
                return music.FLOOR_LAMP_MUSIC
            speed = options.get("separation_speed", 99)
            if not isinstance(speed, int):
                raise ValueError("Expected an integer separation speed")
            return replace(
                music.floor_lamp_music_with_presets(separation_speed=speed),
                companion_sensitivity_only=bool(options.get("sensitivity_only")),
            )
        case "bar_programmes":
            return Music(
                modes=_PAIRED if extended else _PAIRED_BASE_MODES,
                mode_overrides=_PAIRED_EARLY_CODES if spec.start.name == "legacy_bar_music" else {},
            )
        case "bulb_programmes":
            return _BULB
        case "rgbic_with_splash":
            if options.get("single_colour_palettes"):
                return replace(
                    _PANEL,
                    modes=tuple(replace(mode, palette_range=(1, MUSIC_PALETTE_MAX)) for mode in _PANEL.modes),
                )
            return _PANEL if spec.start.options.get("piano") == MusicCode.piano_keys_alternate else _SPLASH
        case "rgbic":
            return _rgbic(spec, options)
        case "strip_programmes":
            return _strip(spec, uploaded=bool(options.get("uploaded")))
        case "original_programmes":
            return _ORIGINAL
        case "dynamic":
            return Music(modes=(MusicMode(str(options.get("single", "dynamic")), MusicCode.dynamic),))
        case "dynamic_and_soft":
            return music.RGB_MUSIC_WITH_PALETTE if options.get("palettes") else music.RGB_MUSIC
        case _:
            raise ValueError(f"Unknown music programmes: {menu.name}")


def bind_music(model: Resolved, *, lights: int | None = None) -> music.Music | None:
    """Compose the selected programmes for the installed light count."""
    spec = model.music_spec
    if spec is None:
        return None
    selected = _programmes(model, spec)
    if lights is None:
        lights = model.lights
    modes = selected.modes
    if lights and selected.recipe is Recipe.BULB:
        modes = music.bulb_music(modes, lights)
    elif lights and selected.recipe is Recipe.RGBIC:
        codes = {mode.slug: mode.code for mode in modes}
        generated = music.rgbic_music(lights, selected.rgbic).modes
        modes = tuple(
            replace(mode, code=codes[mode.slug]) if mode.slug in codes else mode for mode in generated
        ) + tuple(mode for mode in modes if mode.slug not in music.RGBIC_SLUGS)
    unknown = selected.mode_overrides.keys() - {mode.slug for mode in modes}
    if unknown:
        raise ValueError(f"unknown music mode: {sorted(unknown)}")
    resolved = []
    for programme in modes:
        mode = programme
        override = selected.mode_overrides.get(mode.slug)
        if override is not None:
            if override.code is not None:
                mode = replace(mode, code=override.code)
            if override.colour_modes is not None:
                if selected.recipe is None:
                    raise ValueError("fixed music modes support code overrides only")
                if mode.preset is not None:
                    raise ValueError(f"{mode.slug} has no inline colour")
                mode = replace(
                    mode, colour_modes=override.colour_modes, default_colour_mode=override.default_colour_mode
                )
        resolved.append(mode)
    if len({mode.slug for mode in resolved}) != len(resolved) or len({mode.code for mode in resolved}) != len(resolved):
        raise ValueError("music slugs and codes must be unique")
    return replace(
        selected,
        modes=tuple(resolved),
        sensitivity_max=spec.sensitivity[1] if spec.sensitivity else selected.sensitivity_max,
    )
