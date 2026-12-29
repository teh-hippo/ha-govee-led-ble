"""H70C2 RGBIC string lights."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, ConnectRead, Pacing, Read
from ..vocab import (
    RGB_WHITE,
    Span,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import PALETTE, PALETTE_WITH_STACKING_COLORFUL_AND_STRIKE
from .game import OWN as GAMES
from .music import music, music_with_sprawl_and_graffiti
from .paint import PAINT
from .templates import templates

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=True, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    lights = 200

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(10)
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
    yield spec.layer_fit(most_random=25, lights_per_segment=2, spare_lights=2)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.sections(
        10, rgb=colour, brightness=via.set_section_levels, confirm=Read.SEGMENTS, confirm_brightness=Read.SEGMENTS
    )
    yield spec.settings(via.gradual(recover=True), via.power_return("previous", "on", "off", readable=True))

    yield spec.scenes(
        unit.menu.scenes,
        via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.music(
        music_with_sprawl_and_graffiti if unit.firmware.at_least("1.00.09") else music,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.sync(via.music_group, max_members=10, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(
            PALETTE_WITH_STACKING_COLORFUL_AND_STRIKE if unit.firmware.at_least("1.00.14") else PALETTE, combined=True
        ),
        via.upload_then_start(slots=DIY_SLOTS),
        confirm=read.mode,
    )
    yield spec.design(unit.menu.paint(lights, PAINT), via.upload_then_start(fixed=800), confirm=read.mode)
    yield spec.design(
        unit.menu.layers(templates),
        via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x),
        confirm=read.mode,
    )

    on_connect = read.on_connect(
        ConnectRead(Read.BRIGHTNESS, optional=False, unless_known=False),
        ConnectRead(Read.POWER, optional=False, unless_known=False),
        ConnectRead(Read.COLOUR_MODE, optional=False, unless_known=False),
    )
    yield spec.reports(read.mode, read.sections(4, colour_only=False, combined=False, colour=None), on_connect)
    if unit.firmware.at_least("1.00.10"):
        yield GAMES


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
