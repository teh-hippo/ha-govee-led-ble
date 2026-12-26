"""H7025 outdoor bulb strings."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..vocab import StaticColour, on_pages, or_as_tint, send_sections
from .effects import PALETTE
from .music import music

identity = product_identity(query="configured_strings", protocols=("1/1",), optional=("hardware",))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    bulbs = read.strings((1, 2), bulbs=15, nominal=15)
    white = via.kelvin(2700, 6500)

    yield spec.layout(lights=bulbs)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(bulbs, rgb=colour, white=white, brightness=via.relative_level)
    yield spec.settings(via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(music, via.music, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)

    yield spec.reports(read.mode, read.sections(4))
