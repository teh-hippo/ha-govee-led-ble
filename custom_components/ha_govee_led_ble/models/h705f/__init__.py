"""H705F Govee Permanent Outdoor Lights 2, 150 ft."""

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
from .brightness import BRIGHTNESS_MODE
from .effects import LAYERED_PRESETS, MUSIC, PALETTE
from .groups import GROUPS, OWN
from .paint import PAINT

DIY_SLOTS = (1, 240)

protocols = ("1/1", "1/2", "2/1")
name_chosen = False
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)
identity_reads = connect_reads(
    query="physical_ic_count", optional=("wifi_firmware", "wifi_hardware"), versions=("firmware", "hardware")
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    installation = via.strings(range(1, 10), bulbs=12, nominal=108, reported=range(1, 10), physical_limit=224)
    yield spec.settings(installation)
    lights = installation.lights
    fw, hw = unit.wifi_firmware, unit.wifi_hardware
    groups = unit.protocol in ("1/2", "2/1") and (
        (fw.at_least("1.02.05") and hw.at_least("1.04.01")) or (fw.at_least("1.01.09") and hw.at_least("1.07.00"))
    )

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(read.reported_lights // 4)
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
        lights.groups(4, limit=56, round_up=False),
        rgb=colour,
        brightness=via.set_section_levels,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    yield spec.settings(
        via.gradual(recover=True), via.power_return("previous", "on", "off", readable=True), BRIGHTNESS_MODE
    )
    if groups:
        yield GROUPS
        yield OWN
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
        start_mode="energetic",
    )
    yield spec.sync(via.music_group, max_members=10, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(
        unit.menu.paint(lights, PAINT),
        via.upload_then_start(slots=DIY_SLOTS).with_before_write_interval(wait_on_1x),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.layers(LAYERED_PRESETS),
        via.upload_then_start_as_scene(fixed=402).with_before_write_interval(wait_on_1x),
        confirm=read.mode,
    )

    on_connect = read.on_connect(
        ConnectRead(Read.BRIGHTNESS, optional=False, unless_known=False),
        ConnectRead(Read.POWER, optional=False, unless_known=False),
        ConnectRead(Read.COLOUR_MODE, optional=False, unless_known=False),
    )
    yield spec.reports(
        read.mode, read.sections(4, minimum_lights=4, colour_only=False, combined=False, colour=None), on_connect
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
