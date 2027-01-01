"""H6076 Floor Lamp Basic.

Not offered: choosing what a music group plays. Only Govee's cloud has the list, so use the Govee app.
"""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import composed_scene
from ...protocol.writers.recolour import LAYERED_SCENE
from ..catalogue import SceneType
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..layered_presets import LayerCounts
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..refusals import SectionLevelOnWhite, any_section_white
from ..scenes import EVERY_SCENE_OPERATION, SceneColours
from ..status import EVERY_SECTION, Addresses, Connection, Pacing, Read, ReadName
from ..vocab import (
    ACK,
    EVERY_EFFECT,
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    RGB_WHITE,
    CarryOver,
    Register,
    Span,
    SwitchSpec,
    colour_from_section_pages,
    described_music,
    every_colour_inline,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .effects import PALETTE
from .music import MUSIC, music_with_uploaded_palettes
from .paint import PAINT

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "2/1")
name_chosen = False


GRADUAL_CONTROL = SwitchSpec(Register.GRADUAL, visible_default=True, reported_in=Register.GRADUAL)


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30),
    start=0,
    by_type={SceneType.LAYERED: LAYERED_SCENE},
)


def _mode_and_pages(_on: bool) -> tuple[ReadName, ...]:
    return Read.COLOUR_MODE, Read.SEGMENTS


identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=True,
    power_refresh=_mode_and_pages,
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
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    protocol_2_1 = unit.protocol == "2/1"
    white = via.kelvin(2700 if protocol_2_1 else 2200, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    palette_music = unit.firmware.at_least("1.02.00")
    lights = 14

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(7)
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=5, colours=11, brightness_patterns=3),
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
    section_upload = via.sections_upload("prefix_status", before_write_interval=0.0)
    yield spec.put_back(
        via.packed_look(
            via.upload_with_levels(section_upload),
            smooth_change=True,
            closings=2,
            one_white=via.levels_together(15),
            switches=via.no_switches,
        )
        if protocol_2_1
        else via.ordinary_look(levels=via.levels_together(15), smooth_change=True, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.mode if protocol_2_1 else read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
        combined_power_is_on=read.not_zero if protocol_2_1 else None,
    )
    yield spec.sections(
        7,
        rgb=colour,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=section_upload if protocol_2_1 else via.one_by_one,
    )
    yield SectionLevelOnWhite("Segment brightness can't be changed while any segment shows white.", any_section_white)
    yield spec.settings(
        via.gradual(
            GRADUAL_CONTROL,
            is_on=read.exactly_one,
            recover=True,
            required=True,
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
        speed_names=(
            ("Slow", "Medium", "Fast"),
            ("Slowest", "Slow", "Fast", "Fastest"),
            ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5"),
        ),
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.music(
        music_with_uploaded_palettes if palette_music else MUSIC,
        via.rhythm_flag,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        start_mode="energetic",
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        )
        if palette_music
        else CarryOver(
            sensitivity=KEPT,
            style=EVERY_EFFECT,
            colour_mode=EVERY_EFFECT,
            colour=EVERY_EFFECT,
            colour_under_automatic=False,
        ),
    )
    yield spec.sync(
        via.music_group,
        max_members=5,
        member_brightness_bounds=(1, 100),
        saturation_bounds=None,
        softness_bounds=None,
        is_on=read.exactly_one if protocol_2_1 else read.not_zero,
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
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=wait_on_1x,
        ),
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

    yield spec.reports(
        read.mode,
        read.external_music,
        read.music(described_music if palette_music else every_colour_inline),
        *((read.bulk(Read.SEGMENTS, Read.GRADUAL, partial=True),) if protocol_2_1 else ()),
        read.sections(4, colour=read.sections_show_white_rgb, colour_only=False),
        read.section_level_zero_shows(100),
    )
    pages = () if protocol_2_1 else (Read.SEGMENTS,)
    yield spec.reports(
        read.on_connect(*(() if protocol_2_1 else (Read.POWER, Read.BRIGHTNESS)), Read.COLOUR_MODE, *pages),
        read.polled(
            every_poll=(Read.POWER,),
            state=(Read.COLOUR_MODE,) if protocol_2_1 else (Read.BRIGHTNESS, Read.COLOUR_MODE),
            segments=pages,
        ),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
