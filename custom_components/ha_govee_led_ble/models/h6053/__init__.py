"""H6053 Flow light bars."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Clock, Connection, Pacing, PartStatus, PolledRead, Read
from ..vocab import RED, RGB_WHITE, BarColours, Span, send_section_rgb_and_kelvin, white_by_bar
from .bar_power import BAR_POWER
from .blank_layer import BLANK_LAYER
from .colour import BARS
from .effects import PALETTE
from .music import music, protocol_1_1_selector

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    part_poll=Clock.EVERY_POLL,
    pacing=Pacing(identity_interval=0.0),
    bulk_partial=False,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    split = unit.firmware.at_least("1.00.12") and unit.hardware.at_least("1.00.00")
    protocol_1_1 = unit.protocol == "1/1"
    bars = (
        spec.parts(left_bar=(1, 2, 3, 4, 5, 6), right_bar=(7, 8, 9, 10, 11, 12))
        if split
        else spec.parts(left_bar=(1,), right_bar=(2,))
    )
    white = via.kelvin(2200, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    rgb = white_by_bar(send_section_rgb_and_kelvin, bars.members) if split else BARS

    six_pieces = not protocol_1_1 or split
    yield spec.colour_pieces(6 if six_pieces else 1)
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
        brightness=via.scaled(20, 254, confirm=read.brightness)
        if protocol_1_1
        else via.percent(confirm=read.brightness),
        rgb=rgb,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield bars.controls(
        power=via.bar_switch(left_bar=0, right_bar=4), rgb=via.fill_sections, brightness=via.part_level, white=white
    )
    if split:
        yield spec.sections(
            12,
            rgb=rgb,
            brightness=via.set_section_levels,
            white=white.together(bars),
            confirm=Read.SEGMENTS,
            confirm_brightness=Read.SEGMENTS,
        )
    else:
        yield spec.sections(2, rgb=rgb, white=white, confirm=Read.COLOUR_MODE, confirm_brightness=None)
    yield spec.actions(via.swap_bars)
    yield BAR_POWER
    yield PartStatus(individual=False, remembers_appearance=False, lowest_section_level=0)
    if unit.firmware.at_least("1.01.00"):
        yield spec.scenes(
            unit.menu.scenes,
            via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01),
            confirm=read.mode,
            speed_names=(("Slow", "Medium", "Fast"),),
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(4, 7, 9, 10, 13, 15, 16, 21, 22, 24, 29, 30),
            via.select_scene,
            confirm=read.mode,
            speed_names=(("Slow", "Medium", "Fast"),),
        )
    yield spec.music(
        music(palette_modes=unit.firmware.at_least("1.08.00"), protocol_1_1=protocol_1_1),
        protocol_1_1_selector if protocol_1_1 else via.paired_music,
        sensitivity=Span(0, 99, 99),
        keeps_colour=True,
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        start_mode="energetic",
    )
    yield spec.sync(via.music_group, max_members=5, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True),
        via.counted_upload_then_start(slots=DIY_SLOTS).with_before_write_interval(0.12)
        if protocol_1_1
        else via.upload_then_start(slots=DIY_SLOTS),
        confirm=read.mode,
    )
    if unit.hardware.at_least("0.00.01") and unit.firmware.at_least("1.01.00"):
        yield spec.design(
            unit.menu.layers,
            via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x_or_2_01),
            confirm=read.mode,
        )

    pages = (PolledRead(Read.SEGMENTS, Clock.SEGMENTS),) if split else ()
    yield spec.reports(
        read.switch_mask,
        read.mode,
        read.music(BarColours(black_left=RED)),
        read.polled(PolledRead(Read.BRIGHTNESS, Clock.STATE), PolledRead(Read.COLOUR_MODE, Clock.STATE), *pages),
    )
    if split:
        yield spec.reports(read.sections(4, colour_only=False, combined=False, colour=None))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
