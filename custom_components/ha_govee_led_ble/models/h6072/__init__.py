"""H6072 Floor Lamp."""

from collections.abc import Iterator

from ...models.status import Read
from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    RGB_WHITE,
    Span,
    colour_from_section_pages,
    described_music,
    every_colour_inline,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .colour import WHITE, static_colour
from .effects import PALETTE
from .low_blue_light import OWN as LOW_BLUE_LIGHT
from .music import MUSIC, music_with_uploaded_palettes
from .paint import PAINT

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
    levels = unit.firmware.at_least("1.00.11") and unit.hardware.at_least("1.00.01")
    palette_music = (unit.protocol == "1/1" and unit.firmware.at_least("1.03.00")) or (
        unit.protocol == "2/1" and unit.firmware.at_least("2.02.00")
    )
    lights = 66

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(8)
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
    swatches = via.kelvin(
        2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False
    ).kelvin  # the temperatures sent, which this lamp shows as 2200 to 6500
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin if levels else static_colour,
        swatches,
        read=colour_from_section_pages,
        agrees=white_or_its_reported_rgb,
    )
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=WHITE,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.sections(
        8,
        rgb=colour,
        brightness=via.set_section_levels if levels else None,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS if levels else None,
    )
    yield spec.settings(via.gradual(recover=True))
    if unit.firmware.at_least("2.04.07"):
        yield LOW_BLUE_LIGHT
    yield spec.scenes(
        unit.menu.scenes,
        (
            via.select_or_upload if unit.firmware.at_least("1.01.00") else via.select_or_upload_palette
        ).with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.music(
        music_with_uploaded_palettes if palette_music else MUSIC,
        via.rhythm_flag,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.sync(via.music_group, max_members=5, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    if levels:
        yield spec.design(
            unit.menu.paint(lights, PAINT),
            via.upload_then_start(slots=DIY_SLOTS).with_before_write_interval(wait_on_1x),
            confirm=read.mode,
        )
    if levels and unit.firmware.at_least("1.01.00"):
        yield spec.design(
            unit.menu.layers,
            via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x_or_2_01),
            confirm=read.mode,
        )

    yield spec.reports(
        read.mode,
        read.external_music,
        read.music(described_music if palette_music else every_colour_inline),
        read.sections(3, colour=read.sections_show_white_rgb, colour_only=not levels, combined=False),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
