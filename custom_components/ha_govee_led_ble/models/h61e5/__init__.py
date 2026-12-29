"""H61E5 RGBIC COB Strip Light Pro."""

from collections.abc import Iterator

from ...models.status import Read
from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import Span
from .blank_layer import BLANK_LAYER
from .colour import NO_DIRECT_COLOUR, colour_of
from .music import music
from .paint import PAINT
from .palette import PALETTE
from .templates import templates

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1")
name_chosen = False
identity_reads = connect_reads(query="physical_ic_count", versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=True, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    installation = via.light_count(1, 36, nominal=36)
    yield spec.settings(installation)
    lights = installation.lights
    white = via.kelvin(2700, 6500, direct_rgb=NO_DIRECT_COLOUR, palette_aliases=True)
    sections = lights.groups(3, limit=12, round_up=True)
    colour = colour_of(white.kelvin, sections.count(lights.count or 1))

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(-(-read.reported_lights // 3))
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
        sections, rgb=colour, brightness=via.set_section_levels, confirm=Read.SEGMENTS, confirm_brightness=Read.SEGMENTS
    )
    yield spec.settings(via.gradual(recover=True), via.power_return("previous", "on", "off", readable=True))

    yield spec.scenes(
        unit.menu.scenes,
        via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.device_presets(limit=6)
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
    yield spec.sync(via.music_group, max_members=5, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(
        unit.menu.paint(lights, PAINT),
        via.upload_then_start(slots=DIY_SLOTS).with_before_write_interval(wait_on_1x),
        confirm=read.mode,
    )
    layers = via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x)
    yield spec.design(unit.menu.layers(templates), layers, confirm=read.mode)

    yield spec.reports(
        read.mode, read.sections(4, colour=read.steady_reply_fills_sections_white, colour_only=False, combined=False)
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
