"""H6046 TV light bars."""

from collections.abc import Iterator
from dataclasses import replace

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Clock, Connection, PolledRead, Read
from ..vocab import (
    bar_colours,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_by_bar,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .bar_power import BAR_POWER
from .effects import PALETTE
from .music import MUSIC

protocols = ("1/1", "2/1", "2/2")
name_chosen = False
identity_reads = connect_reads()
connection = Connection(section_pages_report_static_appearance_in_any_mode=True, part_poll=Clock.EVERY_POLL)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    bars = spec.parts(left_bar=(1, 2, 3, 4, 5), right_bar=(6, 7, 8, 9, 10))
    white = via.kelvin(2000, 9000)
    picked = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    colour = replace(
        white_by_bar(send_section_rgb_and_kelvin, bars.members), write=picked.write, swatches=picked.swatches
    )

    yield spec.colour_pieces(5)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield bars.controls(
        power=via.bar_switch(left_bar=0, right_bar=4),
        rgb=via.fill_sections,
        brightness=via.set_section_levels,
        white=white,
    )
    yield spec.sections(10, rgb=colour, brightness=via.set_section_levels, white=white.together(bars))
    yield spec.actions(via.swap_bars)
    yield BAR_POWER

    yield spec.scenes(unit.menu.scenes, via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01))
    yield spec.music(
        MUSIC,
        via.paired_music,
        sensitivity=(0, 99),
    )
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.layers, via.upload_then_start_as_scene)

    yield spec.reports(
        read.switch_mask,
        read.sections(4),
        read.mode,
        read.music(bar_colours),
        read.polled(
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
            PolledRead(Read.SEGMENTS, Clock.SEGMENTS),
        ),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
