"""H6076 Floor Lamp Basic."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Read, ReadName
from ..vocab import (
    StaticColour,
    colour_from_section_pages,
    described_music,
    every_colour_inline,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
)
from .effects import PALETTE
from .music import MUSIC, extended_music

protocols = ("1/1", "2/1")
name_chosen = False


def _mode_and_pages(_on: bool) -> tuple[ReadName, ...]:
    return Read.COLOUR_MODE, Read.SEGMENTS


connection = Connection(section_pages_report_static_appearance_in_any_mode=True, power_refresh=_mode_and_pages)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_section_rgb_and_kelvin, colour_from_section_pages, white_or_its_reported_rgb)
    bulk = unit.protocol == "2/1"
    extended = unit.firmware.at_least("1.02.00")
    white = via.kelvin(2700 if bulk else 2200, 6500)
    lights = 14

    yield spec.layout(lights=lights)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.mode if bulk else read.brightness),
        rgb=colour,
        white=white,
    )
    yield spec.sections(7, rgb=colour, brightness=via.set_section_levels)
    yield spec.settings(via.gradual)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(
        extended_music if extended else MUSIC,
        via.rhythm_flag,
        sensitivity=(0, 99),
    )
    yield spec.sync(via.music_group, max_members=5, same_brightness=True)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.layers, via.workshop_then_start)

    yield spec.reports(
        read.mode,
        read.external_music,
        read.music(described_music if extended else every_colour_inline),
        read.sections(4, colour=read.sections_show_white_rgb, combined=bulk),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
