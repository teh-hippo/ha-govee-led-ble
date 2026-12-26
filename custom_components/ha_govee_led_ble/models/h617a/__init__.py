"""H617A LED Strip."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection
from ..vocab import on_pages_unless_early, or_as_tint, rgbic_layers_with_variants, send_sections, swatch_as_white
from .music import music

identity = product_identity(protocols=("10/1",))
connection = Connection(retained_palette=True)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2000, 9000, palette_aliases=True)
    colour = swatch_as_white(send_sections, white.kelvin, read=on_pages_unless_early, agrees=or_as_tint)
    lights = 15
    hardware_1x = unit.hardware.in_half_open_range("1.00.00", "2.00.00")

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(15, rgb=colour, brightness=via.relative_level)

    yield spec.scenes(
        unit.menu.scenes,
        via.layered_scenes(versioned=unit.firmware.at_least("1.06.00") and unit.hardware.at_least("1.00.03")),
    )
    yield spec.music(music, via.music, sensitivity=(0, 99), before_write_interval=0.3 if hardware_1x else 0.0)
    yield spec.design(unit.menu.palettes(combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.layers(rgbic_layers_with_variants), via.workshop_then_start)

    yield spec.reports(read.mode, read.sections(3, colour=read.tint))
