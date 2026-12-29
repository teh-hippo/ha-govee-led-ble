"""H7025 outdoor bulb strings."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read
from ..vocab import (
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .effects import PALETTE
from .music import music

protocols = ("1/1",)
name_chosen = False
identity_reads = connect_reads(versions=(), query="configured_strings")
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    bulk_connect=(Read.POWER_ON_BEHAVIOUR, Read.SEGMENTS),
    pacing=Pacing(identity_interval=0.0),
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    # Any reported count lays out the bulbs, up to the 56 that one colour command can address.
    installation = via.strings((1, 2), bulbs=15, nominal=15, reported=range(1, 128), physical_limit=56)
    bulbs = installation.lights

    yield spec.layout(lights=bulbs)
    yield spec.colour_pieces((bulbs.count or 0) if read.configured else 0)
    yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
    yield spec.settings(installation)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(bulbs, rgb=colour, white=white, brightness=via.set_section_levels)
    yield spec.settings(via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01))
    yield spec.music(music, via.music, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)

    yield spec.reports(read.mode, read.sections(4))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
