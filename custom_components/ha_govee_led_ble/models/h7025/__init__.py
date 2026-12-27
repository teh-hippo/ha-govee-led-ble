"""H7025 outdoor bulb strings."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Read
from ..vocab import StaticColour, colour_from_section_pages, send_section_rgb_and_kelvin, white_or_its_reported_rgb
from .effects import PALETTE
from .music import music

protocols = ("1/1",)
name_chosen = False
identity_reads = connect_reads(versions=())
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, bulk_connect=(Read.POWER_ON_BEHAVIOUR, Read.SEGMENTS)
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_section_rgb_and_kelvin, colour_from_section_pages, white_or_its_reported_rgb)
    bulbs = 15
    white = via.kelvin(2700, 6500)

    yield spec.layout(lights=bulbs)
    yield spec.colour_pieces(15)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(bulbs, rgb=colour, white=white, brightness=via.set_section_levels)
    yield spec.settings(via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(music, via.music, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)

    yield spec.reports(read.mode, read.sections(4))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
