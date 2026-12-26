"""H70C2 RGBIC string lights."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection
from ..vocab import StaticColour, on_pages, or_as_tint, send_sections
from .effects import EXTENDED_PALETTE, PALETTE

identity = product_identity(protocols=("1/1", "2/1"))
connection = Connection(retained_palette=True)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    white = via.kelvin(2000, 9000)
    lights = 200

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(10, rgb=colour, brightness=via.relative_level)
    yield spec.settings(via.gradual, via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    extra = ("sprawl", "graffiti") if unit.firmware.at_least("1.00.09") else ()
    sensitivity_only = ("separation", "hopping", "piano_keys", "fountain", "day_and_night", "bloom", "shiny", *extra)
    yield spec.music(
        unit.menu.rgbic(extra=extra, energetic_companion=True, sensitivity_only=sensitivity_only),
        via.scaled_music,
        sensitivity=(0, 99),
    )
    yield spec.sync(via.module, max_members=10, same_brightness=True, music_group=True)
    yield spec.design(
        unit.menu.palettes(EXTENDED_PALETTE if unit.firmware.at_least("1.00.14") else PALETTE, combined=True),
        via.upload_then_start,
    )
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.rgbic_layers, via.workshop_then_start)

    yield spec.reports(read.mode, read.sections(4))
