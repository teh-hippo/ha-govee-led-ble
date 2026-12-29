"""H1771 main and back lights."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read
from ..vocab import (
    RGB_WHITE,
    Span,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import NATIVE
from .music import MUSIC
from .parts import OWN_PROTOCOL, PARTS
from .sections import KELVIN

DIY_SLOTS = (1, 240)

protocols = ("1/1", "1/2")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, bulk_partial=True, pacing=Pacing(identity_interval=0.0)
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(*KELVIN, palette_aliases=True, direct_rgb=RGB_WHITE)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield spec.colour_pieces(4)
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
        confirm_rgb=Read.SEGMENTS,
        confirm_white=Read.SEGMENTS,
    )
    yield spec.parts(source_0=(1, 2, 3), source_1=(4,)).controls(
        power=via.indexed_switch, rgb=via.fill_sections, white=white, brightness=via.set_section_levels
    )
    yield spec.sections(
        4,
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
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.music(
        MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="rhythm",
    )
    yield spec.sync(via.music_group, max_members=10, same_brightness=True)
    yield spec.design(unit.menu.dual_section(NATIVE), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode)

    yield PARTS
    yield OWN_PROTOCOL
    yield spec.reports(read.mode, read.sections(4, colour_only=False, combined=False, colour=None))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
