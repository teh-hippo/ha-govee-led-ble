"""Build music modes and apply preset edits."""

from collections.abc import Mapping
from typing import Any, cast

from ...models.music import (
    RGBIC_LONG_STRIP_LIGHTS,
    check_music_palette,
    check_music_parameters,
    fountain_pieces,
    piano_off_maximum,
    piano_off_minimum,
    piano_speed,
    separation_speed,
)
from ...models.product import Resolved
from ...models.vocab import (
    NO_COLOUR,
    MusicPreset,
)
from ...protocol.converters import Rgb
from ...protocol.writers import (
    compact_music,
    counted_palette_music,
    effect_bodies,
)
from .requests import MusicIntent


def _dual_music(m: Resolved, code: int, preset: MusicPreset, palettes: Mapping[str, tuple[Rgb, ...]]) -> list[bytes]:
    assert m.music is not None
    if palettes.keys() - preset.settings.keys():
        raise ValueError("unknown music palette target")
    choices = {mode.code: mode for mode in m.music.modes if not mode.paired}
    selected = {}
    for target, value in preset.settings.items():
        mode = choices.get(value) if isinstance(value, int) else None
        if mode is None or (part := mode.paired_preset or mode.preset) is None:
            raise ValueError("unknown paired music mode")
        palette = palettes.get(target, preset.palette)
        check_music_palette(mode, palette)
        selected[target] = (mode.code, palette, cast(Mapping[str, int | Rgb], part.settings))
    return counted_palette_music.dual_body(code, selected)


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
    if target_mask is not None and (intent.sensitivity_only or sensitivity_selector):
        raise ValueError("this music selector cannot target a fixed colour")
    if sensitivity_selector:
        codec = compact_music if body_format == "compact" else counted_palette_music
        if isinstance(mode, counted_palette_music.CountedPaletteMusic.BarMode):
            assert preset is not None
            selector = counted_palette_music.bar_selector(mode, value, preset.settings)
        else:
            selector = codec.selector(mode, value)
        if intent.sensitivity_only:
            return [selector]
        writer = codec.music_body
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
    if preset and any(option.code == mode and option.paired for option in m.music.modes):
        upload = _dual_music(m, mode, preset, dict(intent.part_palettes))
    elif intent.part_palettes:
        raise ValueError("part palettes require paired music")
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
    if slug == "day_and_night" and m.music.rgbic.positional_day_and_night:
        # The first two editor positions feed speed and fade; neither piece count nor the fade picker is written.
        speed = mode.parameters["speed"]
        pieces = checked.get("segment_count", mode.parameters["segment_count"].default)
        assert isinstance(pieces, int)
        checked = {
            "speed": min(speed.maximum, max(speed.minimum, pieces)),
            "gradient": checked.get("speed", speed.default) == 1,
        }
    changed_parameters = {
        name: value
        for name, value in checked.items()
        if body_format == "counted_palette"
        or preset is None
        or value != _preset_parameter(name, preset.settings, mode.parameters[name].default)
    }
    changed_palette = palette if palette != (preset.palette if preset is not None else None) else None
    if preset is not None and (calm is not None or changed_palette is not None or changed_parameters):
        if body_format != "standard":
            settings = dict(preset.settings)
            for name, value in changed_parameters.items():
                spec = mode.parameters[name]
                if spec.kind == "select":
                    if len(spec.wire_values) != len(spec.options):
                        raise ValueError(f"music parameter {name} has no wire values")
                    settings[name] = spec.wire_values[spec.options.index(value)]
                else:
                    settings[name] = int(value) if isinstance(value, bool) else value
            preset = MusicPreset(changed_palette if changed_palette is not None else preset.palette, settings)
        else:
            preset = _edited_music_preset(
                mode.slug,
                preset,
                calm,
                changed_palette,
                changed_parameters,
                m.lights,
                m.music.rgbic.scaled_piano,
                m.music.rgbic.zero_fountain_pieces,
            )
    return mode.code, sensitivity, preset, calm is True, colour


def _preset_parameter(name: str, settings: Mapping[str, int | str | Rgb], default: object) -> object:
    if name == "relative_brightness" and "rel_brightness" in settings:
        return settings["rel_brightness"]
    if name == "segment_count" and "piece_count" in settings:
        return settings["piece_count"]
    if name == "direction" and isinstance(point := settings.get("start_point"), int):
        return ("clockwise", "two_way", "counterclockwise")[point]
    if name == "start_point" and isinstance(point := settings.get("start_point"), int):
        return ("up", "out", "down")[point]
    if name == "background" and "background" in settings:
        return None if settings["background"] == NO_COLOUR else settings["background"]
    if name == "gradient" and "gradient" in settings:
        return bool(settings["gradient"])
    return settings.get(name, default)


def _edited_music_preset(
    slug: str,
    preset: MusicPreset,
    calm: bool | None,
    palette: tuple[Rgb, ...] | None,
    parameters: Mapping[str, Any],
    lights: int | None,
    preserve_piano_speed: bool,
    zero_fountain_pieces: bool,
) -> MusicPreset:
    settings = dict(preset.settings)
    values = dict(parameters)
    settings |= {name: value for name, value in values.items() if name != "direction"}
    long = (lights or 0) >= RGBIC_LONG_STRIP_LIGHTS
    if slug == "bloom":
        if calm is not None:
            settings |= {"no_rhythm_speed": 10, "rhythm_speed": 20 if calm else 80}
    elif slug == "shiny":
        if calm is not None:
            minimum, maximum = (20, 70) if calm else (5, 100)
            settings |= {"minimum_brightness": minimum, "maximum_brightness": maximum, "speed": 10}
    elif slug == "separation":
        if "gradient" in values:
            settings["speed"] = separation_speed(long=long, gradient=bool(settings["gradient"]))
    elif slug == "hopping":
        if "background" in values:
            settings["background"] = NO_COLOUR if values["background"] is None else values["background"]
        if "relative_brightness" in values:
            settings["rel_brightness"] = settings.pop("relative_brightness")
    elif slug == "piano_keys":
        if {"off_minimum", "key_count"} & values.keys():
            if lights is not None and "off_minimum" not in values:
                if not preserve_piano_speed:
                    settings["speed"] = piano_speed(lights, scaled=False)
                settings["off_minimum"] = piano_off_minimum(lights)
            settings["off_maximum"] = piano_off_maximum(
                _music_number(settings, "off_minimum"),
                _music_number(settings, "key_count"),
            )
    elif slug == "fountain":
        if (direction := values.get("direction")) is not None:
            if not isinstance(direction, str):
                raise ValueError("music direction must be a string")
            start = {"clockwise": 0, "counterclockwise": 2, "two_way": 1}[direction]
            settings["start_point"] = start
            settings["piece_len"], settings["piece_num"] = fountain_pieces(
                lights or 1, two_way=start == 1, allow_zero=zero_fountain_pieces
            )
            if lights is not None:
                settings["speed"] = 85 if long else 80
    elif slug == "day_and_night":
        settings["piece_count"] = settings.pop("segment_count", settings["piece_count"])
    return MusicPreset(palette or preset.palette, settings)


def _music_number(settings: Mapping[str, int | str | Rgb], key: str) -> int:
    value = settings[key]
    if not isinstance(value, int):
        raise ValueError(f"music parameter {key} must be an integer")
    return value
