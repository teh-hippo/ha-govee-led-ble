"""H7046 Outdoor Chromatic String Lights.

Uploads use 20-byte messages. The reference can send bigger ones, which only saves time.
"""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import composed_scene
from ...protocol.writers.recolour import LAYERED_SCENE
from ..catalogue import SceneType
from ..geometry import capped_or_none
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..layered_presets import LayerCounts
from ..music_replies import described_music
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..scenes import EVERY_SCENE_OPERATION, SceneColours
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    RGB_WHITE,
    CarryOver,
    Register,
    SelectSpec,
    Span,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .colour import BULB_COLOURS, BULBS, paint_bulbs, put_back_bulbs, three_per_bulb
from .drawing import DRAWING
from .effects import PALETTE
from .grouped import DRAWING_GROUPS, PALETTE_GROUPS
from .music import MUSIC
from .native import LARGE_PACKET_GAP, NATIVE

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "1/2", "1/3")
name_chosen = False
identity_reads = connect_reads(versions=())
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
    bulk_connect=(Read.POWER_ON_BEHAVIOUR, Read.PHYSICAL_IC_COUNT, Read.SEGMENTS),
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


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    lights = read.installed_lights(nominal=1100, physical_limit=0xFFF, odd_count=capped_or_none)

    white = (
        via.kelvin(1000, 10000, direct_rgb=RGB_WHITE, palette_aliases=False)
        if unit.protocol == "1/3"
        else via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    )
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin,
        white.kelvin,
        read=colour_from_section_pages,
        agrees=white_or_its_reported_rgb,
        write_bulbs=three_per_bulb,
        bulbs=BULBS,
    )

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(20)
    yield spec.layer_limits(
        effects=None,
        scenes=LayerCounts(layers=3, colours=3, brightness_patterns=1),
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        # 20 until the lamp reports its own count.
        editor_lights=read.installed_lights(nominal=20, physical_limit=0xFFF, odd_count=capped_or_none).count,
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
    yield spec.put_back(put_back_bulbs, gap=0.015)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
        combined_power_is_on=read.not_zero,
    )
    yield spec.sections(
        lights.groups(55, limit=20, round_up=False, fewest=0),
        rgb=colour,
        white=white,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=paint_bulbs,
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
        speed_names=(
            ("Speed 1",),
            ("Slow", "Medium", "Fast"),
            ("Slowest", "Slow", "Fast", "Fastest"),
            ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5"),
        ),
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        start_mode="cover",
        start=None,
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        ),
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
    draws = unit.protocol in ("1/2", "1/3")
    groups = DRAWING_GROUPS if draws else PALETTE_GROUPS
    yield spec.design(
        unit.menu.grouped(NATIVE, editor=groups),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=LARGE_PACKET_GAP,
        ).sent_as("a4"),
        confirm=read.mode,
    )
    if draws:
        yield spec.design(
            unit.menu.drawing(editor=DRAWING),
            via.upload_then_start(
                slots=DIY_SLOTS,
                upload_reply="prefix_status",
                write_start=via.diy_selector,
                numbered=False,
                confirm_start=False,
                before_write_interval=0.0,
            ).sent_as("a3"),
            confirm=read.mode,
        )
    yield BULB_COLOURS
    yield spec.reports(
        read.mode,
        read.bulk(Read.SEGMENTS, partial=False),
        read.sections(1, colour_only=False, colour=None),
        read.section_level_zero_shows(100),
    )
    yield spec.reports(
        read.on_connect(),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=()),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
