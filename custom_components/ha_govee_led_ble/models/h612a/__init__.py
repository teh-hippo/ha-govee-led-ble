"""H612A RGBIC+W Strip Light."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection
from ..vocab import (
    StaticColour,
    colour_from_section_pages_tag_0b_unconfirmed,
    normal_layers,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
)
from .music import music
from .outputs import SECTIONS_TO_READ

identity = product_identity(query="physical_ic_count", protocols=("1/1", "1/2", "2/1"))
connection = Connection(section_pages_report_static_appearance_in_any_mode=True, sections_to_read=SECTIONS_TO_READ)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    installation = via.light_count(1, 20, nominal=20)
    yield spec.settings(installation)
    lights = installation.lights
    white = via.kelvin(2700, 6500)

    colour = StaticColour(
        send_section_rgb_and_kelvin, colour_from_section_pages_tag_0b_unconfirmed, white_or_its_reported_rgb
    )
    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(lights.groups(2, limit=10, round_up=True), rgb=colour, brightness=via.set_section_levels)
    yield spec.settings(via.gradual, via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(music, via.music, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.layers(normal_layers), via.workshop_then_start)

    yield spec.reports(read.mode, read.sections(4, colour=read.sections_show_white_rgb), read.light_count)
