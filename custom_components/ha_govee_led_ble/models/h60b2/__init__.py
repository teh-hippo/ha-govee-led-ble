"""H60B2 three-head floor lamp."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read
from ..vocab import (
    RGB_WHITE,
    Span,
    colour_from_section_pages,
    every_colour_inline,
    individual_switches,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import PALETTE
from .music import MUSIC
from .sections import WHITE_SECTIONS

DIY_SLOTS = (1, 240)

protocols = ("1/1",)
name_chosen = False
identity_reads = connect_reads(hardware_wait_seconds=6, versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=True,
    optional_reads=(Read.PARTS,),
    pacing=Pacing(identity_interval=0.0),
    bulk_partial=False,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield spec.colour_pieces(3)
    yield spec.layer_limits(
        layers=5,
        colours=6,
        fewest_colours=1,
        brightness_patterns=3,
        blank=BLANK_LAYER,
        brightness_orders=(
            "Brightest to Darkest",
            "Brightest, Darkest, Brightest",
            "Darkest to Brightest",
            "Darkest, Brightest, Darkest",
        ),
        movement_directions=("Forward", "Backward", "Forward and Back", "Back and Forward"),
    )
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.parts(bottom=(1,), middle=(2,), top=(3,)).controls(
        power=via.indexed_switch, rgb=via.fill_sections, white=white, brightness=via.set_section_levels
    )
    yield spec.sections(
        3,
        rgb=colour,
        white=white,
        brightness=via.set_section_levels,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    yield spec.settings(via.power_return("previous", "on", "off", readable=True))

    yield spec.scenes(
        unit.menu.scenes,
        via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"),),
    )
    yield spec.music(
        MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="stippling",
    )
    yield spec.sync(via.music_group, max_members=10, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=False), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )

    yield individual_switches(remembers_appearance=False, lowest_section_level=0)
    yield spec.reports(
        read.mode,
        read.external_music,
        read.music(every_colour_inline),
        read.sections(3, colour=WHITE_SECTIONS, colour_only=False, combined=False),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
