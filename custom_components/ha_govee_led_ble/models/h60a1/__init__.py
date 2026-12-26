"""H60A1 Ceiling Light."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..vocab import StaticColour, on_pages, or_as_tint, send_sections
from .effects import PALETTE

identity = product_identity(protocols=("1/1", "2/1", "2/2"))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    coloured = unit.listed or (unit.firmware.one_of("1.02.20") and unit.hardware.one_of("1.04.03"))
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    minimum = 2700 if unit.hardware.at_least("1.04.03") else 2200

    yield spec.layout(lights=14)
    yield spec.light(
        power=via.power,
        brightness=via.percent,
        rgb=colour if coloured else None,
        white=via.kelvin(minimum, 6500) if coloured else None,
    )
    if coloured:
        yield spec.sections(14, rgb=colour)
    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)

    yield spec.reports(read.mode)
    if coloured:
        yield spec.reports(read.sections(4))
