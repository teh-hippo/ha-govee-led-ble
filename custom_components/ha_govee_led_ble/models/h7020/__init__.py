"""H7020 outdoor bulb strings."""

from collections.abc import Iterator

from ...models.status import Read
from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    RGB_WHITE,
    Span,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import LAYERS, MUSIC, PALETTE
from .power import POWER_MEMORY
from .status import ON_CONNECT

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1")
name_chosen = False
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)
identity_reads = connect_reads(query="configured_strings", versions=("firmware", "hardware"))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    # Any reported count lays out the bulbs, up to the 56 that one colour command can address.
    installation = via.strings((1, 2), bulbs=15, nominal=15, reported=range(1, 128), physical_limit=56)
    bulbs = installation.lights
    yield spec.layout(lights=bulbs)
    yield spec.colour_pieces((bulbs.count or 0) if read.configured else 0)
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
    yield spec.settings(installation)

    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.sections(
        bulbs, rgb=colour, brightness=via.set_section_levels, confirm=Read.SEGMENTS, confirm_brightness=Read.SEGMENTS
    )
    yield spec.settings(POWER_MEMORY)

    yield spec.scenes(
        unit.menu.scenes,
        via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.music(
        MUSIC,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    layers = via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x)
    yield spec.design(unit.menu.layers(LAYERS), layers.with_authored_before_write_interval(0.0), confirm=read.mode)

    yield spec.reports(
        read.mode, read.sections(3, colour_only=False, combined=False, colour=None), read.on_connect(*ON_CONNECT)
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
