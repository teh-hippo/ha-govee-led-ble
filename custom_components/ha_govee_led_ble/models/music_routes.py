"""Bind declared onboard music programmes to their selectors and settings."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from inspect import isfunction
from typing import TYPE_CHECKING, cast

from ..protocol.writers import (
    counted_palette_music,
    early_commands,
    masked_music,
    paired_music,
    plain_music,
    standard_commands,
    whole_music,
)
from . import music, music_effects
from .geometry import Recipe
from .music import (
    Music,
    MusicCode,
    MusicMode,
    RgbicMusicOptions,
)

if TYPE_CHECKING:
    from .product import Menu, Resolved
    from .product import Music as Specification


_SELECTORS: dict[str, Callable[..., bytes]] = {
    "music": standard_commands.music_selector,
    "scaled_music": standard_commands.music_selector,
    "counted_palette": counted_palette_music.selector,
    "early_music": early_commands.music_selector,
    "plain_music": plain_music.music_selector,
    "masked_music": masked_music.music_selector,
    "styled_music": whole_music.music_selector,
    "single_music": whole_music.single_music_selector,
    "rhythm_flag": standard_commands.rhythm_flag_music_selector,
    "paired_music": paired_music.music,
}


def music_selector(model: Resolved) -> Callable[..., bytes]:
    """Select the writer for the declared start operation."""
    spec = model.music_spec
    if spec is None:
        return standard_commands.music_selector
    return spec.start.writer or _SELECTORS[spec.start.name]


def _rgbic(spec: Specification, options: Mapping[str, object]) -> Music:
    scaled = spec.start.name == "scaled_music"
    extras = {"sprawl": music_effects.SPRAWL, "graffiti": music_effects.GRAFFITI}
    extra = cast(tuple[str, ...], options.get("extra", ()))
    return Music(
        modes=tuple(extras[name] for name in extra),
        recipe=Recipe.RGBIC,
        companion_sensitivity_only=bool(options.get("companion_sensitivity_only")),
        sensitivity_only_modes=cast(tuple[str, ...], options.get("sensitivity_only", ())),
        rgbic=RgbicMusicOptions(
            scaled_piano=scaled,
            scaled_day_and_night=scaled,
            count_sets_speed=bool(options.get("count_sets_speed")),
            zero_fountain_pieces=spec.start.options.get("fountain_pieces") == 0,
            energetic_companion=bool(options.get("energetic_companion")),
        ),
    )


def _strip(spec: Specification, *, uploaded: bool) -> Music:
    match spec.start.name:
        case "plain_music":
            modes = music.PLAIN_MUSIC_MODES
        case "masked_music":
            modes = music.MASKED_MUSIC_MODES
        case _:
            modes = music.STANDARD_MUSIC_MODES
    return Music(modes=modes, recipe=Recipe.RGBIC if uploaded else None)


def _programmes(spec: Specification, lights: int | None) -> Music:
    menu = spec.programmes
    if isinstance(menu, Music):
        return menu
    if isfunction(menu):
        return Music(modes=menu(lights) if lights else ())
    menu = cast("Menu", menu)
    options = menu.options
    match menu.name:
        case "floor_programmes":
            if not options.get("extended"):
                return music.FLOOR_LAMP_MUSIC
            assert lights is not None
            return replace(
                music_effects.floor_lamp_music_with_presets(lights),
                companion_sensitivity_only=bool(options.get("sensitivity_only")),
            )
        case "rgbic":
            return _rgbic(spec, options)
        case "strip_programmes":
            return _strip(spec, uploaded=bool(options.get("uploaded")))
        case "dynamic":
            return Music(modes=(MusicMode(str(options.get("single", "dynamic")), MusicCode.dynamic),))
        case "dynamic_and_soft":
            if not options.get("palettes"):
                return music.RGB_MUSIC
            return Music(modes=(*music.RGB_MUSIC.modes, music_effects.BLOOM, music_effects.SHINY))
        case _:
            raise ValueError(f"Unknown music programmes: {menu.name}")


def bind_music(model: Resolved, *, lights: int | None = None) -> music.Music | None:
    """Compose the selected programmes for the installed light count."""
    spec = model.music_spec
    if spec is None:
        return None
    if lights is None:
        lights = model.lights
    selected = _programmes(spec, lights)
    modes = selected.modes
    if lights and selected.scaled is not None:
        modes = tuple(selected.scaled(mode, lights) for mode in modes)
    elif lights and selected.recipe is Recipe.RGBIC:
        codes = {mode.slug: mode.code for mode in modes}
        generated = music_effects.rgbic_music(lights, selected.rgbic).modes
        modes = tuple(
            replace(mode, code=codes[mode.slug]) if mode.slug in codes else mode for mode in generated
        ) + tuple(mode for mode in modes if mode.slug not in music_effects.RGBIC_SLUGS)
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
        if mode.preset is not None and (
            selected.companion_sensitivity_only or mode.slug in selected.sensitivity_only_modes
        ):
            mode = replace(mode, sensitivity_alone=True)
        resolved.append(mode)
    if len({mode.slug for mode in resolved}) != len(resolved) or len({mode.code for mode in resolved}) != len(resolved):
        raise ValueError("music slugs and codes must be unique")
    return replace(
        selected,
        modes=tuple(resolved),
        sensitivity_max=spec.sensitivity[1] if spec.sensitivity else selected.sensitivity_max,
    )
