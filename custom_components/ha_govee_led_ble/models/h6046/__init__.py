"""H6046 TV light bars."""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import composed_scene
from ...protocol.writers.recolour import LAYERED_SCENE
from ..catalogue import SceneType
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..layered_presets import LayerCounts
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..scenes import EVERY_SCENE_OPERATION, SceneColours
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Clock, Connection, Pacing, PartStatus, Read
from ..vocab import (
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    RGB_WHITE,
    BarColours,
    CarryOver,
    KelvinRange,
    PolledRead,
    Span,
)
from .bar_power import BAR_POWER
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .colour import colour_of
from .effects import PALETTE
from .music import MUSIC, both_bars_selector

DIY_SLOTS = (1, 240)

_BAR_EFFECTS = frozenset({"energetic", "rhythm", "impact", "spray"})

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


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30),
    start=0,
    by_type={SceneType.LAYERED: LAYERED_SCENE},
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    bars = spec.parts(left_bar=(1, 2, 3, 4, 5), right_bar=(6, 7, 8, 9, 10))
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = colour_of(white.kelvin, bars.members)

    yield spec.colour_pieces(5)
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=5, colours=7, brightness_patterns=3),
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        editor_lights=10,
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
        via.ordinary_look(levels=None, smooth_change=False, switches=via.switches_together((0, 4))),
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
    yield bars.controls(
        titles={"left_bar": "left_bar", "right_bar": "right_bar"},
        power=via.bar_switch(left_bar=0, right_bar=4),
        rgb=via.fill_sections,
        brightness=via.set_section_levels,
        white=white,
    )
    yield spec.sections(
        10,
        rgb=colour,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=NO_COLOUR,
        white=white.together(bars),
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one_with_whites(KelvinRange(1000, 10000, palette_aliases=True)),
    )
    yield spec.actions(
        via.swap_bars(then=(Read.COLOUR_MODE, Read.SEGMENTS), rearranges=True, button=False, confirm_start=False)
    )
    yield BAR_POWER
    yield PartStatus(
        individual=False,
        wakes_alone=False,
        remembers_appearance=False,
        query=None,
        confirm=Read.PARTS,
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
        speed_names=(),
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.music(
        MUSIC,
        both_bars_selector,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        start_mode="energetic",
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT,
            style=NO_EFFECT,
            colour_mode=_BAR_EFFECTS,
            colour=_BAR_EFFECTS,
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
        read.switch_mask,
        read.sections(
            4,
            colour_only=False,
            colour=None,
        ),
        read.section_level_zero_shows(100),
        read.mode,
        read.music(BarColours(unlit=RED)),
    )
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.PARTS, Read.SEGMENTS),
        read.polled(
            every_poll=(),
            state=(Read.BRIGHTNESS, Read.COLOUR_MODE),
            segments=(Read.SEGMENTS,),
            then=(PolledRead(Read.PARTS, Clock.EVERY_POLL),),
        ),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
