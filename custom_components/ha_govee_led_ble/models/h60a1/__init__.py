"""H60A1 Ceiling Light."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .effects import PALETTE

protocols = ("1/1", "2/1", "2/2")
name_chosen = False
identity_reads = connect_reads()
connection = Connection(section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    minimum = 2700 if unit.hardware.at_least("1.04.03") else 2200
    whites = via.kelvin(minimum, 6500)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, whites.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield spec.layout(lights=14)
    yield spec.colour_pieces(14)
    yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour)
    yield spec.sections(14, rgb=colour, brightness=via.set_section_levels)
    yield spec.scenes(unit.menu.scenes, via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01))
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)

    yield spec.reports(read.mode)
    yield spec.reports(read.sections(4))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
