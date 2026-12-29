"""H7046 Outdoor Chromatic String Lights."""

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
from .colour import BULB_COLOURS, three_per_bulb
from .drawing import DRAWING
from .effects import PALETTE
from .grouped import DRAWING_GROUPS, PALETTE_GROUPS
from .music import MUSIC
from .native import LARGE_PACKET_GAP, NATIVE

DIY_SLOTS = (1, 240)

protocols = ("1/1", "1/2", "1/3")
name_chosen = False
identity_reads = connect_reads(versions=())
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    bulk_connect=(Read.POWER_ON_BEHAVIOUR, Read.PHYSICAL_IC_COUNT, Read.SEGMENTS),
    pacing=Pacing(identity_interval=0.0),
    bulk_partial=False,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    lights = read.installed_lights(nominal=1100)

    white = (
        via.kelvin(1000, 10000, direct_rgb=RGB_WHITE, palette_aliases=False)
        if unit.protocol == "1/3"
        else via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    )
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin,
        white.kelvin,
        read=colour_from_section_pages,
        agrees=white_or_its_reported_rgb,
        write_bulbs=three_per_bulb,
    )

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(20)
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
    yield spec.sections(
        lights.groups(55, limit=20, round_up=False),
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
        start_mode="cover",
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=False), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    draws = unit.protocol in ("1/2", "1/3")
    groups = DRAWING_GROUPS if draws else PALETTE_GROUPS
    yield spec.design(
        unit.menu.grouped(NATIVE, editor=groups),
        via.upload_then_start("a4", slots=DIY_SLOTS).with_before_write_interval(LARGE_PACKET_GAP),
        confirm=read.mode,
    )
    if draws:
        yield spec.design(
            unit.menu.drawing(editor=DRAWING), via.upload_then_start("a3", slots=DIY_SLOTS), confirm=read.mode
        )
    yield BULB_COLOURS
    yield spec.reports(read.mode, read.sections(1, combined=True, minimum_lights=55, colour_only=False, colour=None))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
