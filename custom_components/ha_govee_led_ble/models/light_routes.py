"""Bind light and part controls to existing BLE writers."""

from typing import TYPE_CHECKING

from ..protocol.converters import (
    RGB_WHITE,
    brightness_percent,
)
from ..protocol.writers import (
    early_commands,
    parts,
    standard_commands,
)
from .vocab import StandardCommands, Writers

if TYPE_CHECKING:
    from .product import Resolved


def bind_commands(model: Resolved) -> StandardCommands:
    light, sections = model.light, model.sections
    register = light.brightness.register if light.brightness else None
    switches = {part.controls.power.name for part in model.parts if part.controls.power}
    gradual = any(setting.name == "early_gradual" for setting in model.setting_operations)
    writers = Writers(
        power=light.power or standard_commands.power,
        brightness=early_commands.brightness if register else standard_commands.brightness,
        gradual=standard_commands.gradual_early if gradual else standard_commands.gradual,
        music_selector=(spec.start if (spec := model.music_spec) else None) or standard_commands.music_selector,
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
        boolean_power_on=bool(model.power_return.get("switch")),
        kelvin_direct_rgb=white.direct_rgb if white and white.direct_rgb else RGB_WHITE,
        brightness_groups=groups if isinstance(groups, tuple) else (),
        kelvin_groups=tuple(bars.members.values()) if bars else (),
    )
