"""H61E5 RGBIC COB Strip Light Pro.

Not offered: choosing what a music group plays. Only Govee's cloud has the list, so use the Govee app.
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
from ..refusals import SectionLevelOnWhite, picked_section_white
from ..scenes import EVERY_SCENE_OPERATION, SceneColours
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    ACK,
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    CarryOver,
    NumberSpec,
    Register,
    SelectSpec,
    Span,
    SwitchSpec,
    UploadTerms,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .colour import NO_DIRECT_COLOUR, colour_of
from .music import music
from .paint import PAINT
from .palette import PALETTE
from .templates import templates

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "2/1")
name_chosen = False
identity_reads = connect_reads(query="physical_ic_count", versions=("firmware", "hardware"))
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


LIGHT_COUNT_CONTROL = NumberSpec(Read.PHYSICAL_IC_COUNT, enabled_default=False)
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
    installation = via.locate_last_light(
        1,
        36,
        nominal=36,
        physical_limit=36,
        odd_count=capped_or_none,
        spec=LIGHT_COUNT_CONTROL,
        confirm=Read.PHYSICAL_IC_COUNT,
        reread=(Read.POWER, Read.COLOUR_MODE, Read.SEGMENTS),
    )
    yield spec.settings(installation)
    lights = installation.lights
    white = via.kelvin(2700, 6500, direct_rgb=NO_DIRECT_COLOUR, palette_aliases=True)
    sections = lights.groups(3, limit=12, round_up=True, fewest=0)
    colour = colour_of(white.kelvin, sections.count(lights.count or 0))

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(-(-read.reported_lights // 3))
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=6, colours=11, brightness_patterns=3),
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        editor_lights=lights.count,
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
        via.ordinary_look(levels=via.levels_together(15), smooth_change=True, switches=via.no_switches),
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
        sections,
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
    yield SectionLevelOnWhite("A segment showing white has no separate brightness.", picked_section_white)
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
    yield spec.device_presets(
        limit=6, section_colours=3, scene_sound=via.no_sound, upload=UploadTerms("status", before_write_interval=0.0)
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        music,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        start_mode="energetic",
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        ),
    )
    yield spec.sync(
        via.music_group,
        max_members=5,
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
            4,
            colour=read.steady_reply_fills_sections_white,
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
