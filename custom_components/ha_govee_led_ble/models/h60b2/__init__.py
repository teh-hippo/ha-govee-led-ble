"""H60B2 three-head floor lamp."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read
from ..vocab import (
    INDIVIDUAL_SWITCHES,
    colour_from_section_pages,
    every_colour_inline,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .effects import PALETTE
from .music import MUSIC
from .sections import WHITE_SECTIONS

protocols = ("1/1",)
name_chosen = False
identity_reads = connect_reads(hardware_wait_seconds=6)
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=True,
    optional_reads=(Read.PARTS,),
    pacing=Pacing(identity_interval=0.0),
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield spec.colour_pieces(3)
    yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.parts(bottom=(1,), middle=(2,), top=(3,)).controls(
        power=via.indexed_switch, rgb=via.fill_sections, white=white, brightness=via.set_section_levels
    )
    yield spec.sections(3, rgb=colour, white=white, brightness=via.set_section_levels)
    yield spec.settings(via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01))
    yield spec.music(MUSIC, sensitivity=(0, 99))
    yield spec.sync(via.music_group, max_members=10, same_brightness=True)
    yield spec.design(unit.menu.palettes(PALETTE), via.upload_then_start)

    yield INDIVIDUAL_SWITCHES
    yield spec.reports(
        read.mode,
        read.external_music,
        read.music(every_colour_inline),
        read.sections(3, colour=WHITE_SECTIONS),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
