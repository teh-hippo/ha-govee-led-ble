"""H60A4 Square Ceiling Light."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, PartStatus, Read, ReadName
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

protocols = ("1/1", "1/2")
name_chosen = False


def _mode_and_pages_when_on(on: bool) -> tuple[ReadName, ...]:
    return (Read.COLOUR_MODE, Read.SEGMENTS) if on else ()


identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    power_refresh=_mode_and_pages_when_on,
    pacing=Pacing(identity_interval=0.0),
    bulk_partial=False,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    whites = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, whites.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield spec.layout(lights=11)
    yield spec.colour_pieces(11)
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
        power=via.power, brightness=via.percent(confirm=read.mode), rgb=colour, confirm_rgb=read.ack, confirm_white=None
    )
    yield spec.sections(
        11, rgb=colour, brightness=via.set_section_levels, confirm=Read.SEGMENTS, confirm_brightness=Read.SEGMENTS
    )
    yield spec.settings(via.power_return("previous", "on", "off", readable=True))
    yield spec.scenes(
        unit.menu.scenes,
        via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"),),
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=False), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )

    yield PartStatus(
        bulk=frozenset({Read.POWER_ON_BEHAVIOUR}), individual=False, remembers_appearance=False, lowest_section_level=0
    )
    yield spec.reports(read.mode)
    yield spec.reports(read.sections(4, combined=True, colour_only=False, colour=None))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
