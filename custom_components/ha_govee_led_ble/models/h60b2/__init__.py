"""H60B2 three-head floor lamp."""

from collections.abc import Iterator, Mapping

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..section_colour import SectionColour, SectionField, WhiteReport
from ..status import Connection, Read
from ..vocab import (
    INDIVIDUAL_SWITCHES,
    StaticColour,
    colour_from_section_pages,
    every_colour_inline,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
)
from .effects import PALETTE
from .music import MUSIC

protocols = ("1/1",)
name_chosen = False
identity_reads = connect_reads(hardware_wait_seconds=6)
connection = Connection(section_pages_report_static_appearance_in_any_mode=True, optional_reads=(Read.PARTS,))


def _white_sections(white: WhiteReport) -> Mapping[SectionField, object]:
    """A steady temperature report fills every head with its tint at full level; pages keep that tint."""
    return {
        **Reports.sections_show_white_rgb.show(white),
        **Reports.steady_reply_fills_sections_white.show(white),
    }


WHITE_SECTIONS = SectionColour(_white_sections)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_section_rgb_and_kelvin, colour_from_section_pages, white_or_its_reported_rgb)
    white = via.kelvin(2700, 6500)

    yield spec.colour_pieces(3)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.parts(bottom=(1,), middle=(2,), top=(3,)).controls(
        power=via.indexed_switch, rgb=via.fill_sections, white=white, brightness=via.set_section_levels
    )
    yield spec.sections(3, rgb=colour, white=white, brightness=via.set_section_levels)
    yield spec.settings(via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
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
