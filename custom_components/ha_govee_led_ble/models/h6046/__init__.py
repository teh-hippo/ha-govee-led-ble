"""H6046 TV light bars."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Clock, Connection, Pacing, PolledRead, Read
from ..vocab import bar_colours
from .bar_power import BAR_POWER
from .blank_layer import BLANK_LAYER
from .colour import colour_of
from .effects import PALETTE
from .music import MUSIC

protocols = ("1/1", "2/1", "2/2")
name_chosen = False
identity_reads = connect_reads()
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=True,
    part_poll=Clock.EVERY_POLL,
    pacing=Pacing(identity_interval=0.0),
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    bars = spec.parts(left_bar=(1, 2, 3, 4, 5), right_bar=(6, 7, 8, 9, 10))
    white = via.kelvin(2000, 9000)
    colour = colour_of(white.kelvin, bars.members)

    yield spec.colour_pieces(5)
    yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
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
        keeps_colour=True,
    )
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    yield spec.design(
        unit.menu.layers(blank=BLANK_LAYER),
        via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x_or_2_01),
    )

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
