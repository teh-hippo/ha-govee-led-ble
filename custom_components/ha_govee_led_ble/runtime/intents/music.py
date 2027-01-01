"""Build music modes and apply preset edits."""

from collections.abc import Mapping
from typing import Any, cast

from ...models.music import (
    NO_MUSIC,
    Repeated,
    check_music_palette,
    check_music_parameters,
)
from ...models.product import Resolved
from ...models.vocab import (
    MusicMode,
    MusicPreset,
)
from ...protocol.converters import Rgb
from ...protocol.writers import counted_palette_music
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
    target_mask = _music_colour_target(mode, intent.colour_target, colour)
    if target_mask is not None and intent.sensitivity_only:
        raise ValueError("this music selector cannot target a fixed colour")
    if intent.sensitivity_only and not mode.sensitivity_alone:
        raise ValueError("this music format has no sensitivity-only selector")
    if not isinstance(mode.starts, str):
        selector = mode.starts(mode.code, value, preset.settings if preset else {})
    else:
        assert m.music is not None
        options: dict[str, Any] = {"mask": target_mask} if target_mask is not None else {}
        if isinstance(repeated := m.music.carry.sensitivity, Repeated):
            level = repeated.unreported if intent.retained is None else intent.retained
        else:
            level = value
        if intent.calm is None and intent.kept_calm is not None:
            calm = intent.kept_calm
        if intent.unshown_colour is not None:
            colour = intent.unshown_colour
        if intent.kept_colour is not None:
            options["kept_colour"] = intent.kept_colour
        assert m.commands.writers.music_selector is not None
        selector = m.commands.writers.music_selector(mode.code, level, calm=calm, colour=colour, **options)
    if intent.sensitivity_only:
        return [selector]
    if preset and mode.parts:
        upload = _part_music(mode, preset.settings, intent.palette, dict(intent.part_palettes))
    elif intent.part_palettes:
        raise ValueError("part palettes require music with separate parts")
    else:
        upload = mode.upload(mode.code, preset.palette, preset.settings) if preset and callable(mode.upload) else []
    return [*upload, selector]


def _music_colour_target(mode: MusicMode, target: str | None, colour: Rgb | None) -> int | None:
    if target is None:
        return None
    if target not in mode.colour_targets:
        raise ValueError(f"music mode {mode.slug} has no colour target {target!r}")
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
) -> tuple[MusicMode, int, MusicPreset | None, bool, Rgb | None]:
    """The mode, the sensitivity to send and its edited preset."""
    assert m.music is not None
    mode = m.music.mode(slug)
    if mode is None:
        raise ValueError(f"{m.sku} does not support music mode {slug}")
    sensitivity = m.music.effective_sensitivity(sensitivity)
    if calm is not None and not mode.supports_calm:
        raise ValueError(f"music mode {slug} has no calm style")
    if calm is None and mode.default_calm:
        calm = True
    if colour is None and not auto_colour:
        colour = mode.starting_colour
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
    return mode, sensitivity, preset, calm is True, colour
