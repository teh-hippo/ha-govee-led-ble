"""H605C TV Backlight T2."""

from collections.abc import Iterator

from ...protocol.writers.recolour import LAYERED_SCENE, PALETTE_SCENE
from ..catalogue import SceneType
from ..geometry import capped_or_normal
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..layered_presets import LayerCounts
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..scenes import ALL_LAYERED_OPERATIONS, ANY_FORMAT, SceneColours
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    ACK,
    EVERY_EFFECT,
    KEPT,
    NO_COLOUR,
    RED,
    RGB_WHITE,
    CarryOver,
    Register,
    SensorSpec,
    Slider,
    Span,
    SwitchSpec,
    VideoSetting,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .direction import OWN as DIRECTION_PROTOCOL
from .direction import SETTING as STRIP_DIRECTION
from .effects import PALETTE
from .music import MUSIC, music_reply, selector
from .paint import PAINT
from .video import BLANK_SCREEN_TIMERS, EDGE_LEVELS, NAMES, SAME_TONE_DETECTION, WHITE_BALANCE, video

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "1/2")
name_chosen = False
identity_reads = connect_reads(
    query="physical_ic_count", optional=("wifi_firmware", "wifi_hardware"), versions=("firmware", "hardware")
)
# Its mode reply carries the zone levels too, so an earlier separate reading must not stand in for them.
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
    fresh_only=frozenset({Read.RELATIVE_BRIGHTNESS}),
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
CAMERA_STATUS_SENSOR = SensorSpec(
    Read.CAMERA_STATUS, ("absent", "healthy", "incompatible", "unknown"), unread="unknown", enabled_default=True
)


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30), start=0, by_type={SceneType.PALETTE: PALETTE_SCENE, SceneType.LAYERED: LAYERED_SCENE}
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    fw, wifi = unit.firmware, unit.wifi_firmware
    edges = fw.at_least("1.00.12") and wifi.at_least("1.00.08")
    whole = not edges and fw.at_least("1.00.09") and wifi.at_least("1.00.04") and unit.wifi_hardware.at_least("1.03.30")
    white = via.kelvin(2000, 9000, palette_aliases=True, direct_rgb=RGB_WHITE)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    lights = read.installed_lights(nominal=100, physical_limit=32767, odd_count=capped_or_normal)

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(14)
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
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=True, switches=via.no_switches),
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
        14,
        rgb=colour,
        brightness=via.set_section_levels.together((1, 2, 3), (4, 5, 6, 7), (8, 9, 10), (11, 12, 13, 14)),
        lowest_brightness=1,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )
    yield spec.settings(
        STRIP_DIRECTION,
        via.gradual(
            GRADUAL_CONTROL,
            is_on=read.exactly_one,
            recover=True,
            required=True,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        ),
    )
    yield DIRECTION_PROTOCOL

    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=ALL_LAYERED_OPERATIONS,
            scene_formats=ANY_FORMAT,
            palette_colours=(4, 4),
            compose=None,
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
        MUSIC,
        selector,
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
            colour_under_automatic=True,
        ),
    )
    yield spec.video(
        (("movie", "Movie"), ("game", "Game")),
        video(three_styles=fw.at_least("1.00.15") and wifi.at_least("1.00.09"), zones=edges),
        sound=True,
        edges=via.edge_levels(
            preserve_pair=False,
            editor=EDGE_LEVELS,
            confirm=ACK,
        )
        if edges
        else None,
        whole_brightness=via.whole_brightness(Slider(1, 100, 50), evidence=Read.WHOLE_RELATIVE_BRIGHTNESS)
        if whole
        else None,
        white_balance=WHITE_BALANCE,
        blank_screen=via.blank_screen(
            SAME_TONE_DETECTION, 10, 300, BLANK_SCREEN_TIMERS, is_on=read.exactly_one, evidence=ACK, start=False
        )
        if wifi.at_least("1.00.08")
        else None,
        border=None,
        names=NAMES,
        confirm=read.mode,
        mode_settings=frozenset({VideoSetting.CAPTURE_REGION, VideoSetting.SATURATION}),
    )
    if unit.protocol == "1/2":
        yield spec.sync(
            via.video_group,
            max_members=7,
            member_brightness_bounds=(1, 100),
            saturation_bounds=(1, 100),
            softness_bounds=(1, 100),
            is_on=read.exactly_one,
            announced_is_on=read.exactly_one,
            same_brightness_is_on=read.exactly_one,
            confirm=ACK,
        )
    else:
        yield spec.sync(
            via.separate_group,
            max_members=5,
            member_brightness_bounds=(1, 100),
            saturation_bounds=(1, 100),
            softness_bounds=(1, 100),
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
    yield spec.design(
        unit.menu.layers,
        via.upload_then_start_as_scene(
            default=402,
            upload_reply="prefix_status",
            write_start=via.scene_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=wait_on_1x,
            authored_before_write_interval=wait_on_1x,
        ),
        confirm=read.mode,
    )

    yield spec.reports(
        read.mode,
        read.camera_status(CAMERA_STATUS_SENSOR, only_in="video"),
        read.sections(
            4,
            colour=read.steady_reply_fills_sections_white,
            colour_only=False,
        ),
        read.section_level_zero_shows(100),
        read.video,
        read.music(music_reply),
    )
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
