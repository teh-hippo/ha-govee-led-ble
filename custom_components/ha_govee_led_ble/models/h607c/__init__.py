"""H607C Floor Lamp 2.

Not offered: choosing what a music group plays. Only Govee's cloud has the list, so use the Govee app.
"""

from collections.abc import Iterator

from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..layered_presets import LayerCounts
from ..music_replies import described_music
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..refusals import SectionLevelOnWhite, SectionsOfPartOff, every_section_the_same_white
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    ACK,
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    RGB_WHITE,
    CarryOver,
    Register,
    SelectSpec,
    Span,
    SwitchSpec,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .breathing import BREATHING
from .effects import PALETTE
from .music import MUSIC
from .paint import PAINT
from .parts import PARTS
from .presets import PRESETS
from .remote import REMOTE
from .scenes import scene_route

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "2/1", "2/2")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=True,
    pacing=Pacing(
        identity_interval=0.0,
        reply=6.0,
        read=6.0,
        poll=2.0,
        state_poll=15.0,
        segment_poll=60.0,
        handshake=6.0,
    ),
    power_refresh=REREAD_EVERYTHING,
    sections_to_read=EVERY_SECTION,
)


GRADUAL_CONTROL = SwitchSpec(Register.GRADUAL, visible_default=True, reported_in=Register.GRADUAL)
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


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    yield REMOTE
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2200, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    lights = 144

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(13)
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=None,
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        editor_lights=lights,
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
            smooth_change=True,
            closings=1,
            one_white=via.levels_together(15),
            switches=via.switch_each((0, 1)),
        ),
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
    )
    yield spec.part("pole", 0, title="strip_light", power=via.part_switch)
    yield spec.part("base", 1, title="base", power=via.part_switch)
    yield spec.sections(
        13,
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
    yield SectionLevelOnWhite(
        "Segment brightness can't be changed while the whole lamp shows one white.", every_section_the_same_white
    )
    yield SectionsOfPartOff("Turn the pole on to change its segments.", {0: range(1, 9)})
    yield SectionsOfPartOff("Turn the base on to change its segments.", {1: range(9, 14)})
    yield spec.settings(
        via.gradual(
            GRADUAL_CONTROL,
            is_on=read.exactly_one,
            recover=True,
            required=True,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        ),
        via.power_return(
            POWER_ON_CONTROL,
            recover=True,
            required=False,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        ),
    )

    yield spec.scenes(
        unit.menu.scenes,
        scene_route(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        start_mode="paired",
        start=None,
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        ),
    )
    yield spec.sync(
        via.music_group,
        max_members=10,
        member_brightness_bounds=(1, 100),
        saturation_bounds=None,
        softness_bounds=None,
        is_on=read.exactly_one,
        announced_is_on=read.exactly_one,
        same_brightness_is_on=read.exactly_one,
        confirm=ACK,
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True),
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
    yield spec.design(
        unit.menu.paint(lights, PAINT),
        via.upload_then_start(
            fixed=800,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=wait_on_1x_or_2_01,
        ).sent_as("a3"),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.layers,
        via.upload_then_start_as_scene(
            default=402,
            upload_reply="status",
            write_start=via.scene_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=wait_on_1x_or_2_01,
            authored_before_write_interval=wait_on_1x_or_2_01,
        ),
        confirm=read.mode,
    )

    yield PARTS
    yield PRESETS
    for action in BREATHING:
        yield spec.actions(action)
    yield spec.reports(
        read.mode,
        read.sections(
            4,
            colour=read.sections_show_white_rgb,
            colour_only=False,
        ),
        read.section_level_zero_shows(100),
    )
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.PARTS, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
