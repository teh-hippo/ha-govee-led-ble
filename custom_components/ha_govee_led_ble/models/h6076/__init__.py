"""H6076 Floor Lamp Basic."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection
from ..vocab import FLOOR_LAMP_PALETTE, StaticColour, on_pages, or_as_tint, send_sections

identity = product_identity(protocols=("1/1", "2/1"))
connection = Connection(retained_palette=True, power_refresh="mode_and_pages")


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    bulk = unit.protocol == "2/1"
    extended = unit.listed and unit.firmware.at_least("1.02.00")
    white = via.kelvin(2700 if bulk else 2200, 6500)
    lights = 14

    yield spec.layout(lights=lights)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.mode if bulk else read.brightness),
        rgb=colour,
        white=white,
    )
    yield spec.sections(7, rgb=colour, brightness=via.relative_level)
    yield spec.settings(via.gradual)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(
        unit.menu.floor_programmes(separation_speed=97, extended=extended, sensitivity_only=True),
        via.rhythm_flag,
        sensitivity=(0, 99),
    )
    yield spec.sync(via.module, max_members=5, same_brightness=True, music_group=True)
    yield spec.design(unit.menu.palettes(FLOOR_LAMP_PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)

    yield spec.reports(
        read.mode, read.external_music(inline_all=not extended), read.sections(4, colour=read.tint, combined=bulk)
    )
