"""H607C Floor Lamp 2."""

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
from .breathing import BREATHING
from .effects import PALETTE
from .music import MUSIC
from .paint import PAINT
from .parts import PARTS
from .presets import PRESETS
from .scenes import SCENES

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1", "2/2")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=True, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2200, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    lights = 144

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(13)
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
    yield spec.part("pole", 0, power=via.part_switch)
    yield spec.part("base", 1, power=via.part_switch)
    yield spec.sections(
        13, rgb=colour, brightness=via.set_section_levels, confirm=Read.SEGMENTS, confirm_brightness=Read.SEGMENTS
    )
    yield spec.settings(via.gradual(recover=True), via.power_return("previous", "on", "off", readable=True))

    yield spec.scenes(
        unit.menu.scenes,
        SCENES.with_before_write_interval(wait_on_1x_or_2_01),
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
        start_mode="paired",
    )
    yield spec.sync(via.music_group, max_members=10, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(
        unit.menu.paint(lights, PAINT),
        via.upload_then_start("a3", fixed=800).with_before_write_interval(wait_on_1x),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.layers,
        via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
    )

    yield PARTS
    yield PRESETS
    for action in BREATHING:
        yield spec.actions(action)
    yield spec.reports(
        read.mode, read.sections(4, colour=read.sections_show_white_rgb, colour_only=False, combined=False)
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
