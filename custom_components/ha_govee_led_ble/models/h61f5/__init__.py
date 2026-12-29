"""H61F5 Strip Light 2 Pro."""

from collections.abc import Iterator

from ...models.status import Read
from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    RGB_WHITE,
    CutLength,
    Span,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .music import music
from .paint import PAINT
from .palette import PALETTE
from .templates import templates

DIY_SLOTS = (1, 240)

protocols = ("2/2", "3/1", "4/1")
name_chosen = False
identity_reads = connect_reads(query="physical_ic_count", versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=True, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)
_WHOLE_METRES = range(20, 101, 10)  # ten lights a metre, 2 to 10 m


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    # The calibration menu ends at 100, but the reply can span the full section mask.
    lights = read.installed_lights(nominal=50, maximum=100, physical_limit=56 * 5)
    coolest, warmest = (10000, 1000) if unit.protocol == "4/1" else (6500, 2700)
    white = via.kelvin(warmest, coolest, palette_aliases=True, direct_rgb=RGB_WHITE)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(-(-read.reported_lights // 5))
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
        lights.groups(5, limit=56, round_up=True),
        rgb=colour,
        brightness=via.set_section_levels,
        white=white,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    yield spec.settings(
        via.gradual(recover=True),
        via.power_return("previous", "on", "off", readable=True),
        via.cut_length(lights, _WHOLE_METRES, CutLength.Form.channel),
    )

    yield spec.scenes(
        unit.menu.scenes,
        via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.music(
        music,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.sync(via.music_group, max_members=10, same_brightness=True)
    yield spec.device_presets(limit=6)
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(
        unit.menu.paint(lights, PAINT),
        via.upload_then_start(slots=DIY_SLOTS).with_before_write_interval(wait_on_1x),
        confirm=read.mode,
    )
    layers = via.upload_then_start_as_scene(fixed=402).with_before_write_interval(wait_on_1x)
    yield spec.design(unit.menu.layers(templates), layers, confirm=read.mode)

    yield spec.reports(
        read.mode, read.sections(4, colour=read.steady_reply_fills_sections_white, colour_only=False, combined=False)
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
