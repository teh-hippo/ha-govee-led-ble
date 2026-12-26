"""Build music modes and apply preset edits."""

from collections.abc import Mapping
from typing import Any, cast

from ...models.music import (
    NO_MUSIC,
    check_music_palette,
    check_music_parameters,
)
from ...models.product import Resolved
from ...models.vocab import (
    MusicMode,
    MusicPreset,
)
from ...protocol.converters import Rgb
from ...protocol.writers import (
    counted_palette_music,
    effect_bodies,
)
from .requests import MusicIntent


def _part_music(
    mode: MusicMode,
    settings: Mapping[str, int | str | Rgb],
    shared: tuple[Rgb, ...] | None,
    palettes: Mapping[str, tuple[Rgb, ...]],
) -> list[bytes]:
    if palettes.keys() - mode.parts.keys():
        raise ValueError("unknown music palette target")
    selected = {}
    for target, choices in mode.parts.items():
        part = next((choice for choice in choices if choice.code == settings[target]), None)
        if part is None or part.preset is None:
            raise ValueError(f"unknown {target} music mode")
        palette = palettes.get(target, shared or part.preset.palette)
        check_music_palette(part, palette)
        selected[target] = (part.code, palette, cast(Mapping[str, int | Rgb], part.preset.settings))
    if all(code == NO_MUSIC for code, _, _ in selected.values()):
        raise ValueError("at least one part must play a music effect")
    return counted_palette_music.dual_body(mode.code, selected)


def _music_frames(m: Resolved, intent: MusicIntent) -> list[bytes]:
    if intent.colour_target is not None and (intent.auto_colour or intent.whole_colour):
        raise ValueError("a music colour target cannot be combined with automatic or whole-light colour")
    mode, value, preset, calm, colour = _music(
        m,
        intent.mode,
        intent.sensitivity,
        intent.calm,
        intent.colour,
        intent.auto_colour,
        intent.palette,
        dict(intent.parameters),
    )
    assert m.music is not None
    target_mask = _music_colour_target(m, intent.mode, intent.colour_target, colour)
    body_format = m.music.format_for(intent.mode)
    sensitivity_selector = body_format != "standard"
    if target_mask is not None and intent.sensitivity_only:
        raise ValueError("this music selector cannot target a fixed colour")
    if sensitivity_selector:
        settings = preset.settings if preset else {}
        own = m.music.body_format == body_format
        selector = (m.commands.writers.music_selector if own else counted_palette_music.selector)(mode, value, settings)
        if intent.sensitivity_only:
            return [selector]
        writer = m.music.write_body
    else:
        if intent.sensitivity_only:
            if m.music.can_update_sensitivity(intent.mode):
                if m.music_spec and m.music_spec.start.name == "rhythm_flag":
                    return [m.commands.writers.music_selector(mode, value)]
                return [counted_palette_music.selector(mode, value)]
            raise ValueError("this music format has no sensitivity-only selector")
        options = {"mask": target_mask} if target_mask is not None else {}
        if m.status.reuse_music_colour:
            value = intent.retained
        selector = m.commands.writers.music_selector(mode, value, calm=calm, colour=colour, **options)
        writer = effect_bodies.music_body
    programme = next(option for option in m.music.modes if option.slug == intent.mode)
    if preset and programme.parts:
        upload = _part_music(programme, preset.settings, intent.palette, dict(intent.part_palettes))
    elif intent.part_palettes:
        raise ValueError("part palettes require music with separate parts")
    else:
        upload = writer(mode, preset.palette, preset.settings) if preset else []
    return [*([m.commands.writers.power(True)] if intent.power_on else []), *upload, selector]


def _music_colour_target(m: Resolved, slug: str, target: str | None, colour: Rgb | None) -> int | None:
    if target is None:
        return None
    assert m.music is not None
    mode = next((mode for mode in m.music.modes if mode.slug == slug), None)
    if mode is None or target not in mode.colour_targets:
        raise ValueError(f"{m.sku} music mode {slug} has no colour target {target!r}")
    if colour is None:
        raise ValueError("a music colour target needs a fixed colour")
    return mode.colour_targets[target]


def _music(
    m: Resolved,
    slug: str,
    sensitivity: int | None,
    calm: bool | None,
    colour: Rgb | None,
    auto_colour: bool,
    palette: tuple[Rgb, ...] | None,
    parameters: Mapping[str, Any],
) -> tuple[int, int, MusicPreset | None, bool, Rgb | None]:
    """The mode's code, the sensitivity to send and its preset."""
    assert m.music is not None
    mode = next((mode for mode in m.music.modes if mode.slug == slug), None)
    if mode is None:
        raise ValueError(f"{m.sku} does not support music mode {slug}")
    sensitivity = m.music.effective_sensitivity(sensitivity)
    if calm is not None and not mode.supports_calm:
        raise ValueError(f"music mode {slug} has no calm style")
    body_format = m.music.format_for(slug)
    if calm is not None and body_format != "standard":
        raise ValueError("music styles must use mode parameters")
    if calm is None and mode.default_calm:
        calm = True
    if colour is None and not auto_colour:
        colour = mode.default_colour
    if colour is not None and "specified" not in mode.colour_modes:
        raise ValueError(f"music mode {slug} has no fixed colour")
    if palette is not None:
        check_music_palette(mode, palette)
    checked = check_music_parameters(slug, mode.parameters, parameters)
    preset = mode.preset
    if preset is not None:
        settings = dict(preset.settings)
        if calm is not None:
            settings |= mode.calm_settings.get(calm, {})
        for name, value in checked.items():
            settings |= mode.parameters[name].settings(name, value)
        preset = MusicPreset(palette or preset.palette, settings)
    return mode.code, sensitivity, preset, calm is True, colour
