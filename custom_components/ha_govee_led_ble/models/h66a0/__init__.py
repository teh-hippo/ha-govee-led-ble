"""H66A0 TV backlight."""

from collections.abc import Iterator

from ...protocol.writers.recolour import LAYERED_SCENE
from ..catalogue import SceneType
from ..geometry import capped_or_normal
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..layered_presets import LayerCounts
from ..music_replies import described_music
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..scenes import ALL_LAYERED_OPERATIONS, ANY_FORMAT, SceneColours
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
from .effects import PALETTE
from .music import music
from .paint import PAINT
from .presets import layers
from .video import (
    BLANK_SCREEN_TIMERS,
    CALIBRATE_WHITE_BALANCE,
    CONTRAST,
    NAMES,
    OWN,
    OWN_WITH_CALIBRATION,
    SAME_TONE_DETECTION,
    VIDEO,
)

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
identity_reads = connect_reads(
    query="physical_ic_count", optional=("wifi_firmware", "wifi_hardware"), versions=("firmware", "hardware")
)


DIAGRAM_CONTROL = SelectSpec(
    Register.STRIP_DIRECTION,
    (
        ("diagram_1", 3),
        ("diagram_2", 4),
        ("diagram_3", 2),
        ("diagram_4", 5),
    ),
    title="strip_direction",
    visible_default=True,
    enabled_default=False,
    reported_in=Register.STRIP_DIRECTION,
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
CAMERA_STATUS_SENSOR = SensorSpec(
    Read.CAMERA_STATUS, ("absent", "healthy", "incompatible", "unknown"), unread="unknown", enabled_default=True
)


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30),
    start=0,
    by_type={SceneType.LAYERED: LAYERED_SCENE},
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    wifi = unit.wifi_firmware
    calibrate = unit.wifi_hardware.one_of("6.01.00") and wifi.below("1.00.22")
    white = via.kelvin(2700, 6500, palette_aliases=True, direct_rgb=RGB_WHITE)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    lights = read.installed_lights(nominal=90, physical_limit=32767, odd_count=capped_or_normal)

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(14)
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=6, colours=6, brightness_patterns=3),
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
    section_groups = via.grouped_colours(4, first_group=1)
    yield spec.put_back(
        via.packed_look(
            via.groups_then_levels(section_groups, via.levels_in_groups(14, first_group=1)),
            smooth_change=True,
            closings=1,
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
        14,
        rgb=colour,
        white=white,
        brightness=via.set_section_levels.together((1, 2, 3), (4, 5, 6, 7), (8, 9, 10), (11, 12, 13, 14)),
        lowest_brightness=1,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=section_groups,
    )
    yield spec.settings(
        via.installation_diagram(
            DIAGRAM_CONTROL,
            recover=True,
            required=False,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        ),
        via.gradual(
            GRADUAL_CONTROL,
            is_on=read.exactly_one,
            recover=True,
            required=True,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        ),
        via.power_return_state(
            POWER_ON_CONTROL,
            recover=True,
            required=False,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        ),
    )
    if calibrate:
        yield spec.actions(CALIBRATE_WHITE_BALANCE)
    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=ALL_LAYERED_OPERATIONS,
            scene_formats=ANY_FORMAT,
            palette_colours=None,
            compose=None,
            confirm_start=False,
            upload_reply="status",
            before_write_interval=wait_on_1x_or_2_01,
        ).with_recolouring(SCENE_COLOURS),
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
        confirm=read.mode,
        start_mode="energetic",
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        ),
    )
    yield spec.video(
        (("movie", "Movie"), ("game", "Game")),
        VIDEO,
        sound=True,
        edges=via.edge_levels(
            preserve_pair=True,
            editor=Slider(1, 100, 50),
            confirm=Read.RELATIVE_BRIGHTNESS,
        ),
        blank_screen=via.blank_screen(
            SAME_TONE_DETECTION, 10, 300, BLANK_SCREEN_TIMERS, is_on=read.exactly_one, evidence=ACK, start=False
        ),
        border=via.black_border(is_on=read.exactly_one, evidence=Read.BLACK_BORDER, start=False),
        controls=(CONTRAST,),
        names=NAMES,
        confirm=read.mode,
        mode_settings=frozenset({VideoSetting.CAPTURE_REGION, VideoSetting.SATURATION}),
    )
    yield OWN_WITH_CALIBRATION if wifi.at_least("1.01.16") else OWN
    yield spec.sync(
        via.video_group,
        max_members=10,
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
        unit.menu.layers(layers),
        via.upload_then_start_as_scene(
            fixed=402,
            upload_reply="prefix_status",
            write_start=via.scene_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=wait_on_1x,
            authored_before_write_interval=wait_on_1x,
        ),
        confirm=read.mode,
    )

    sections = read.sections(
        4,
        colour=read.steady_reply_fills_sections_white,
        colour_only=False,
    )
    yield spec.reports(
        read.mode,
        read.camera_status(CAMERA_STATUS_SENSOR, only_in="video"),
        sections,
        read.video,
        read.section_level_zero_shows(100),
    )
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
