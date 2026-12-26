"""H607C Floor Lamp 2."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection
from ..vocab import StaticColour, on_pages, or_as_tint, send_sections
from .effects import PALETTE
from .music import MUSIC
from .parts import PARTS
from .presets import PRESETS

identity = product_identity(protocols=("1/1", "2/1", "2/2"))
connection = Connection(retained_palette=True)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    white = via.kelvin(2200, 6500)
    lights = 144

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.part("pole", 0, power=via.part_switch)
    yield spec.part("base", 1, power=via.part_switch)
    yield spec.sections(13, rgb=colour, brightness=via.relative_level)
    yield spec.settings(via.gradual, via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_compose)
    yield spec.music(MUSIC, via.counted_palette, sensitivity=(0, 99))
    yield spec.sync(via.module, max_members=10, same_brightness=True, music_group=True)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start("a3", fixed=800))

    yield PARTS
    yield PRESETS
    yield spec.reports(read.mode, read.sections(4, colour=read.tint))
