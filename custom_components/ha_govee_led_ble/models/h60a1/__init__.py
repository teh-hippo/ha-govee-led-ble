"""H60A1 Ceiling Light."""

from collections.abc import Iterator

from ...models.status import Read
from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    RGB_WHITE,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import PALETTE

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1", "2/2")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    minimum = 2700 if unit.hardware.at_least("1.04.03") else 2200
    whites = via.kelvin(minimum, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, whites.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield spec.layout(lights=14)
    yield spec.colour_pieces(14)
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
        confirm_rgb=read.ack,
        confirm_white=None,
    )
    yield spec.sections(
        14, rgb=colour, brightness=via.set_section_levels, confirm=Read.SEGMENTS, confirm_brightness=Read.SEGMENTS
    )
    yield spec.scenes(
        unit.menu.scenes,
        via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"),),
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )

    yield spec.reports(read.mode)
    yield spec.reports(read.sections(4, colour_only=False, combined=False, colour=None))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
