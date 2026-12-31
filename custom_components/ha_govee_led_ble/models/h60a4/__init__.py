"""H60A4 Square Ceiling Light."""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import composed_scene
from ...protocol.writers.recolour import LAYERED_SCENE
from ..catalogue import SceneType
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..layered_presets import LayerCounts
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..scenes import EVERY_SCENE_OPERATION, SceneColours
from ..status import EVERY_SECTION, Addresses, Connection, Pacing, PartStatus, Read, ReadName
from ..vocab import (
    NO_COLOUR,
    READ_BY_NAME,
    RED,
    RGB_WHITE,
    Register,
    SelectSpec,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .effects import PALETTE

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "1/2")
name_chosen = False


POWER_ON_CONTROL = SelectSpec(
    Register.POWER_ON_BEHAVIOUR,
    (
        ("previous", 0),
        ("on", 1),
        ("off", 2),
    ),
    title="power_on_behaviour",
    visible_default=False,
    enabled_default=True,
    reported_in=Register.POWER_ON_BEHAVIOUR,
)


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30),
    start=0,
    by_type={SceneType.LAYERED: LAYERED_SCENE},
)


def _mode_and_pages_when_on(on: bool) -> tuple[ReadName, ...]:
    return (Read.COLOUR_MODE, Read.SEGMENTS) if on else ()


identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
    power_refresh=_mode_and_pages_when_on,
    pacing=Pacing(
        identity_interval=0.0,
        reply=6.0,
        read=6.0,
        poll=2.0,
        state_poll=15.0,
        segment_poll=60.0,
        handshake=6.0,
    ),
    sections_to_read=EVERY_SECTION,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    whites = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, whites.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield spec.layout(lights=11)
    yield spec.colour_pieces(11)
    yield spec.layer_limits(
        effects=None,
        scenes=LayerCounts(layers=5, colours=7, brightness_patterns=3),
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        editor_lights=11,
        brightness_orders=(
            "Brightest-Darkest",
            "Brightest-Darkest-Brightest",
            "Darkest-Brightest",
            "Darkest-Brightest-Darkest",
        ),
        movement_directions=("Forward", "Forward and Backward", "Backward", "Backward and Forward"),
        brightness_types=("Unified", "Gradient"),
        distributions=(
            ("Unified Color", ()),
            ("Based on Number of IC", ("Forward", "Backward")),
            ("Based on Segment", ("Forward", "Backward")),
            ("Based on Segment, Color gradient", ("Forward", "Backward")),
        ),
    )
    section_groups = via.grouped_colours(4, first_group=1)
    yield spec.put_back(
        via.packed_look(
            via.groups_then_levels(section_groups, via.levels_in_groups(14, first_group=1)),
            smooth_change=False,
            closings=1,
            one_white=None,
            switches=via.no_switches,
        ),
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.mode),
        rgb=colour,
        white=whites,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
        combined_power_is_on=read.not_zero,
    )
    yield spec.sections(
        11,
        rgb=colour,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=section_groups,
    )
    yield spec.settings(
        via.power_return(
            POWER_ON_CONTROL,
            recover=True,
            required=False,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        )
    )
    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=EVERY_SCENE_OPERATION,
            scene_formats=frozenset({0, 1}),
            palette_colours=None,
            compose=composed_scene,
            confirm_start=False,
            upload_reply="status",
            before_write_interval=wait_on_1x_or_2_01,
        ).with_recolouring(SCENE_COLOURS),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"),),
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=False),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ),
        confirm=read.mode,
    )

    yield PartStatus(
        individual=False,
        wakes_alone=False,
        remembers_appearance=False,
        query=READ_BY_NAME,
        confirm=None,
    )
    yield spec.reports(read.mode)
    yield spec.reports(
        read.bulk(Read.POWER_ON_BEHAVIOUR, Read.SEGMENTS, partial=True),
        read.sections(4, colour_only=False, colour=None),
        read.section_level_zero_shows(100),
    )
    yield spec.reports(
        read.on_connect(Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.COLOUR_MODE,), segments=()),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
