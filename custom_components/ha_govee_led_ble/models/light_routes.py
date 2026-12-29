"""Bind light and part controls to existing BLE writers."""

from typing import TYPE_CHECKING

from .vocab import StandardCommands, Writers

if TYPE_CHECKING:
    from .product import Resolved


def bind_commands(model: Resolved) -> StandardCommands:
    light, sections = model.light, model.sections
    switch = next((part.controls.power for part in model.parts if part.controls.power), None)
    writers = Writers(
        power=light.power,
        brightness=light.brightness.write,
        music_selector=spec.start if (spec := model.music_spec) else None,
        part_enable=switch.writer if switch and not switch.combined else None,
        part_mask=switch.writer if switch and switch.combined else None,
    )
    white = light.white or (sections.white if sections else None)
    bars = sections.white.groups if sections and sections.white else None
    groups = sections.brightness.groups if sections and sections.brightness else ()
    return StandardCommands(
        whites=model.kelvin,
        brightness=light.brightness.scale.to_wire,
        writers=writers,
        direct_rgb=white.direct_rgb if white else None,
        brightness_groups=groups,
        kelvin_groups=tuple(bars.members.values()) if bars else (),
    )
