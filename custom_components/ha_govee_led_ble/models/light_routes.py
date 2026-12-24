"""Bind light and part controls to existing BLE writers."""

from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING

from ..protocol.converters import (
    RGB_WHITE,
    Rgb,
    brightness_percent,
    segment_mask_lsb,
    segment_mask_pair,
)
from ..protocol.writers import (
    big_endian_colour,
    early_commands,
    early_whole_colour,
    masked_colour,
    paired_colour,
    parts,
    standard_commands,
    whole_colour,
)
from .music_routes import music_selector
from .vocab import StandardCommands, Writers

if TYPE_CHECKING:
    from .product import Resolved

_COLOURS: dict[str, Callable[[Rgb, int, Rgb, int], bytes]] = {
    "rgb": standard_commands.static_colour,
    "bulb_colour": standard_commands.static_colour,
    "early_rgb": early_commands.static_colour,
    "early_colour": early_whole_colour.static_colour,
    "masked_rgb": masked_colour.static_colour,
    "repeat_tint": whole_colour.companion_static_colour,
    "whole_colour": whole_colour.static_colour,
    "paired_rgb": paired_colour.static_colour,
    "big_endian_rgb": big_endian_colour.direct_colour,
}


def bind_commands(model: Resolved) -> StandardCommands:
    light, sections = model.light, model.sections
    rgb = light.rgb.name if light.rgb else "rgb"
    swatches = replace(model.kelvin, palette_aliases=True) if rgb not in _COLOURS else None
    static_colour: Callable[[Rgb, int, Rgb, int], bytes]
    if swatches is None:
        static_colour = _COLOURS[rgb]
    elif rgb == "swatch_or_rgb":
        repeat = bool(light.rgb and light.rgb.options.get("repeat_tint"))
        static_colour = partial(whole_colour.picker_static_colour, swatches=swatches, repeat_tint=repeat)
    elif rgb in {"section_swatch", "early_swatch"}:
        writer = early_whole_colour.static_colour if rgb == "early_swatch" else standard_commands.static_colour
        static_colour = partial(standard_commands.swatch_colour, swatches=swatches, writer=writer)
    else:
        raise ValueError(f"Unknown colour route {rgb}")
    register = light.brightness.register if light.brightness else None
    switches = {part.controls.power.name for part in model.parts if part.controls.power}
    gradual = any(setting.name == "early_gradual" for setting in model.setting_operations)
    writers = Writers(
        power=light.power or standard_commands.power,
        brightness=early_commands.brightness if register else standard_commands.brightness,
        static_colour=static_colour,
        gradual=standard_commands.gradual_early if gradual else standard_commands.gradual,
        music_selector=music_selector(model),
        part_enable=parts.indexed_enable if "indexed_switch" in switches else parts.enable,
        part_mask=parts.combined if "bar_switch" in switches else None,
        swap_parts=parts.swap if any(action.name == "swap_bars" for action in model.actions) else None,
    )
    white = light.white or (sections.white if sections else None)
    bars = sections.white.groups if sections and sections.white else None
    groups = sections.brightness.options.get("groups") if sections and sections.brightness else None
    return StandardCommands(
        kelvin=model.kelvin,
        brightness=register.to_wire if register else brightness_percent,
        writers=writers,
        mask=segment_mask_pair if rgb == "paired_rgb" else segment_mask_lsb,
        boolean_power_on=any(setting.name == "restore_power" for setting in model.setting_operations),
        kelvin_direct_rgb=white.direct_rgb if white and white.direct_rgb else RGB_WHITE,
        swatch_kelvin=swatches.kelvin_of if swatches else None,
        bulb_colours=rgb == "bulb_colour",
        brightness_groups=groups if isinstance(groups, tuple) else (),
        kelvin_groups=tuple(bars.members.values()) if bars else (),
    )
