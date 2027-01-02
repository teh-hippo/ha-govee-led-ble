"""H618A RGBIC Strip Lights.

The reference reads three sections in each message.  Protocol 3/1, hardware 3.08.01, firmware 1.00.11 sends four,
so we read four on that version.  Every other H618A starts at three.  If a routine read carries a fourth section and
page five is then empty, we read them all again in fours, until Home Assistant restarts or the lamp's versions change.
See docs/anomalies.md.
"""

from collections.abc import Iterator

from ...protocol.writers.recolour import LAYERED_SCENE, PALETTE_SCENE
from ..catalogue import SceneType
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..layered_presets import LayerCounts
from ..music_replies import described_music
from ..product import Declaration, Operations, Reports, Specification, Unit, UntilMoreArrive, as_picked
from ..scenes import ALL_LAYERED_OPERATIONS, ANY_FORMAT, FORMAT_ZERO_LAYERED_OPERATIONS, SceneColours
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    RGB_WHITE,
    CarryOver,
    Span,
    colour_from_section_pages_not_mode_0b,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .music import music
from .paint import PAINT
from .palette import PALETTE
from .templates import templates

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("2/1", "3/1")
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


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30), start=0, by_type={SceneType.PALETTE: PALETTE_SCENE, SceneType.LAYERED: LAYERED_SCENE}
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2000, 9000, palette_aliases=True, direct_rgb=RGB_WHITE)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin,
        white.kelvin,
        read=colour_from_section_pages_not_mode_0b,
        agrees=white_or_its_reported_rgb,
    )
    lights = 15
    # docs/anomalies.md#h618a-sends-four-sections-per-page
    four_per_page = unit.protocol == "3/1" and unit.hardware.one_of("3.08.01") and unit.firmware.one_of("1.00.11")

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(15)
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=6, colours=11, brightness_patterns=2),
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
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_together(15), smooth_change=False, switches=via.no_switches),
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
    yield spec.sections(
        15,
        rgb=colour,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )

    scenes = via.scenes_by_upload(
        operations=ALL_LAYERED_OPERATIONS
        if unit.firmware.at_least("1.06.00") and unit.hardware.at_least("1.00.02")
        else FORMAT_ZERO_LAYERED_OPERATIONS,
        scene_formats=ANY_FORMAT
        if unit.firmware.at_least("1.06.00") and unit.hardware.at_least("1.00.02")
        else frozenset({0}),
        palette_colours=(4, 4),
        compose=None,
        confirm_start=False,
        upload_reply="status",
        before_write_interval=wait_on_1x_or_2_01,
    ).with_recolouring(SCENE_COLOURS)
    yield spec.scenes(
        unit.menu.scenes,
        scenes,
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
        start=via.scene_selector,
        edited_start=via.scene_selector,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        music,
        via.music,
        sensitivity=Span(0, 99, 99),
        before_write_interval=0.3 if unit.hardware_1x else 0.0,
        confirm=read.mode,
        start_mode="energetic",
        upload_reply="status",
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        ),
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
    layers = via.upload_then_start_as_scene(
        default=402,
        upload_reply="prefix_status",
        write_start=via.scene_selector,
        numbered=False,
        confirm_start=False,
        before_write_interval=wait_on_1x,
        authored_before_write_interval=wait_on_1x,
    )
    yield spec.design(unit.menu.layers(templates), layers, confirm=read.mode)

    yield spec.reports(
        read.mode,
        read.sections(
            4 if four_per_page else UntilMoreArrive(3, 4),
            colour=read.sections_show_white_rgb,
            colour_only=False,
        ),
        read.section_level_zero_shows(100),
    )
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
