"""H7020 outdoor bulb strings."""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import composed_scene
from ...protocol.writers.recolour import LAYERED_SCENE
from ..catalogue import SceneType
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..layered_presets import LayerCounts
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..scenes import EVERY_SCENE_OPERATION, SceneColours
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    EVERY_EFFECT,
    KEPT,
    NO_COLOUR,
    RED,
    RGB_WHITE,
    CarryOver,
    Span,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .effects import LAYERS, MUSIC, PALETTE, music_reply, music_selector
from .power import POWER_MEMORY
from .status import ON_CONNECT

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "2/1")
name_chosen = False
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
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
identity_reads = connect_reads(query="configured_strings", versions=("firmware", "hardware"))


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30),
    start=0,
    by_type={SceneType.LAYERED: LAYERED_SCENE},
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    # Any reported count lays out the bulbs, up to the 56 that one colour command can address.
    installation = via.strings(
        (1, 2),
        bulbs=15,
        nominal=15,
        reported=range(1, 128),
        physical_limit=56,
        odd_count=None,
        title="number_of_light_strings",
        visible_default=True,
        enabled_default=True,
        reported_in=Read.CONFIGURED_STRINGS,
        writer=via.configured_strings,
        confirm=Read.CONFIGURED_STRINGS,
    )
    bulbs = installation.lights
    yield spec.layout(lights=bulbs)
    yield spec.colour_pieces((bulbs.count or 0) if read.configured else 0)
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=5, colours=7, brightness_patterns=3),
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        editor_lights=bulbs.count,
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
    yield spec.settings(installation)

    section_upload = via.sections_upload("prefix_status", before_write_interval=0.0)
    yield spec.put_back(
        via.packed_look(
            via.upload_with_levels(section_upload),
            smooth_change=False,
            closings=2,
            one_white=via.levels_together(15),
            switches=via.no_switches,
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
    yield spec.sections(
        bulbs.groups(1, limit=56, round_up=True, fewest=0),
        rgb=colour,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=section_upload,
    )
    yield spec.settings(POWER_MEMORY)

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
        edited_start=via.scene_selector,
    )
    yield spec.reports(read.music(music_reply))
    yield spec.music(
        MUSIC,
        music_selector,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        start_mode="energetic",
        upload_reply=None,
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT,
            style=EVERY_EFFECT,
            colour_mode=EVERY_EFFECT,
            colour=EVERY_EFFECT,
            colour_under_automatic=False,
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
    layers = via.upload_then_start_as_scene(
        default=402,
        upload_reply="status",
        write_start=via.scene_selector,
        numbered=False,
        confirm_start=False,
        before_write_interval=wait_on_1x,
        authored_before_write_interval=0.0,
    )
    yield spec.design(unit.menu.layers(LAYERS), layers, confirm=read.mode)

    yield spec.reports(
        read.mode,
        read.sections(
            3,
            colour_only=False,
            colour=None,
        ),
        read.section_level_zero_shows(100),
    )
    yield spec.reports(
        read.on_connect(*ON_CONNECT),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
