"""H6199 DreamView T1."""

from collections.abc import Iterator
from dataclasses import replace

from ...protocol.writers.effect_bodies import FIXED_DIY_DESTINATION
from ...protocol.writers.recolour import LAYERED_SCENE, PALETTE_SCENE
from ..catalogue import SceneOperation, SceneType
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
    SelectSpec,
    SensorSpec,
    Slider,
    Span,
    StaticColour,
    VideoSetting,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .boards import frk_v1
from .colour import SendShownRgbAndKelvin, colour_or_its_reported_white
from .music import (
    PROTOCOL_1_1_MUSIC,
    STANDARD_MUSIC,
    protocol_1_1_music_reply,
    reversed_rhythm_style_selector,
    styled_music_reply,
)
from .palette import PALETTE
from .settings import GRADIENT, STRIP_DIRECTION
from .video import BLANK_SCREEN_TIMERS, NAMES, SAME_TONE_DETECTION, video, white_balance

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "2/1", "3/1", "4/1")
name_chosen = False
identity_reads = connect_reads(optional=("wifi_firmware", "wifi_hardware"), versions=("firmware", "hardware"))
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
    optional_reads=(Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS, Read.GRADUAL),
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


CAMERA_POSITION_CONTROL = SelectSpec(
    Register.CAMERA_POSITION,
    (
        ("top", 0),
        ("bottom", 1),
    ),
    title="camera_position",
    visible_default=True,
    enabled_default=False,
    reported_in=Register.CAMERA_POSITION,
)
CAMERA_STATUS_SENSOR = SensorSpec(
    Read.CAMERA_STATUS, ("absent", "healthy", "incompatible", "unknown"), unread="unknown", enabled_default=True
)


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30), start=0, by_type={SceneType.PALETTE: PALETTE_SCENE, SceneType.LAYERED: LAYERED_SCENE}
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    protocol_1_1 = unit.protocol == "1/1"
    fw, hw = unit.firmware, unit.hardware
    uploads_scenes_and_plays_video_sound = (
        unit.protocol in ("3/1", "4/1")
        or (fw.at_least("1.06.01") and unit.hardware_1x)
        or (fw.at_least("1.07.02") and frk_v1(hw))
    )
    white = via.kelvin(2000, 9000, palette_aliases=True, direct_rgb=RGB_WHITE)
    colour = (
        StaticColour(
            SendShownRgbAndKelvin(white.kelvin),
            colour_from_section_pages,
            colour_or_its_reported_white,
            swatches=white.kelvin,
        )
        if protocol_1_1
        else white_swatch_sent_as_kelvin(
            send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
        )
    )

    yield spec.colour_pieces(15)
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=6, colours=11, brightness_patterns=3),
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        editor_lights=50,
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
        via.ordinary_look(
            levels=None if protocol_1_1 else via.levels_together(15), smooth_change=True, switches=via.no_switches
        ),
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        brightness=via.scaled(20, 254, confirm=read.brightness)
        if protocol_1_1
        else via.percent(confirm=read.brightness),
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
        brightness=None if protocol_1_1 else via.set_section_levels,
        lowest_brightness=None if protocol_1_1 else 1,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )
    wait_before_each_write = 0.12 if unit.hardware_1x or hw.in_half_open_range("2.01.00", "2.02.00") else 0.0
    yield spec.settings(
        via.camera_position(
            CAMERA_POSITION_CONTROL,
            recover=True,
            required=False,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        ),
        GRADIENT,
        STRIP_DIRECTION,
    )
    if uploads_scenes_and_plays_video_sound:
        yield spec.scenes(
            unit.menu.scenes,
            via.scenes_by_upload(
                operations=ALL_LAYERED_OPERATIONS,
                scene_formats=ANY_FORMAT,
                palette_colours=(4, 4),
                compose=None,
                confirm_start=False,
                upload_reply="status",
                before_write_interval=wait_before_each_write,
            ).with_recolouring(SCENE_COLOURS),
            confirm=read.mode,
            speed_names=(
                ("Slow", "Medium", "Fast"),
                ("Slowest", "Slow", "Fast", "Fastest"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5", "Speed 6", "Speed 7"),
            ),
            start=via.scene_selector,
            edited_start=None,
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(
                *(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22),
                names=((8, "Twinkle"), (15, "Snow Flake"), (16, "Energetic"), (22, "Rainbow")),
            ),
            via.scenes_by_code(
                operations=frozenset({SceneOperation.PLAIN}),
                scene_formats=frozenset(),
                selects_every_scene=False,
                before_write_interval=wait_before_each_write,
            ),
            confirm=read.mode,
            speed_names=(
                ("Slow", "Medium", "Fast"),
                ("Slowest", "Slow", "Fast", "Fastest"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5", "Speed 6", "Speed 7"),
            ),
            start=via.scene_selector,
            edited_start=None,
        )
    yield spec.music(
        PROTOCOL_1_1_MUSIC if protocol_1_1 else STANDARD_MUSIC,
        reversed_rhythm_style_selector if protocol_1_1 else via.music,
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
    yield from _describe_video(unit, spec, via, read, protocol_1_1, uploads_scenes_and_plays_video_sound)
    unread = (fw.value or 0) <= 0 or (hw.value or 0) <= 0  # as in the reference, a version not above 0 is unknown
    one_brightness = unread or (fw.at_least("1.09.00") and hw.at_least("3.02.01"))
    yield spec.sync(
        via.separate_group,
        max_members=5,
        member_brightness_bounds=(1, 100),
        saturation_bounds=(1, 100),
        softness_bounds=(1, 100),
        is_on=read.exactly_one,
        announced_is_on=read.exactly_one,
        same_brightness_is_on=read.exactly_one if one_brightness else None,
        confirm=ACK,
    )
    yield spec.design(
        unit.menu.narrowed_palettes(PALETTE, combined=True, listed_families=frozenset({"video"})),
        via.counted_upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            body_destination=FIXED_DIY_DESTINATION,
            confirm_start=False,
            before_write_interval=0.12,
        )
        if protocol_1_1
        else via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ),
        confirm=read.mode,
    )
    hardware_reported = hw.at_least("0.00.01")
    offers_layers = unit.protocol == "4/1" or (
        fw.at_least("1.06.01") if unit.hardware_1x else hardware_reported and fw.at_least("1.07.02")
    )
    if offers_layers:
        layers_wait = 0.12 if unit.hardware_1x else 0.0
        yield spec.design(
            unit.menu.layers,
            via.upload_then_start_as_scene(
                default=402,
                upload_reply="prefix_status",
                write_start=via.scene_selector,
                numbered=False,
                confirm_start=False,
                before_write_interval=layers_wait,
                authored_before_write_interval=layers_wait,
            ),
            confirm=read.mode,
        )
    yield spec.reports(
        read.mode,
        read.camera_status(CAMERA_STATUS_SENSOR, only_in="video"),
        read.sections(
            4,
            colour=read.sections_show_white_rgb,
            colour_only=protocol_1_1,
        ),
        read.section_level_zero_shows(100),
        read.video,
        read.music(protocol_1_1_music_reply if protocol_1_1 else styled_music_reply),
    )
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


def _describe_video(
    unit: Unit,
    spec: Specification,
    via: Operations,
    read: Reports,
    protocol_1_1: bool,
    uploads_scenes_and_plays_video_sound: bool,
) -> Iterator[Declaration]:
    fw, hw = unit.firmware, unit.hardware
    wifi, board = unit.wifi_firmware, unit.wifi_hardware
    edges = (
        fw.at_least("1.10.02")
        and hw.one_of("3.02.01", "3.02.10")
        and wifi.at_least("1.00.30")
        and board.one_of("1.03.00")
    )
    inline = (
        protocol_1_1
        and fw.at_least("1.07.01")
        and hw.at_least("1.00.01")
        and wifi.at_least("1.00.28")
        and board.at_least("1.00.01")
    )
    whole = (
        not edges
        and fw.at_least("1.09.11")
        and hw.at_least("3.02.01")
        and (
            (wifi.at_least("1.00.28") and board.at_least("1.00.01") and board.below("1.01.00"))
            or (wifi.at_least("1.00.29") and board.at_least("1.03.00"))
        )
    )
    balance = (
        fw.at_least("1.08.11") and hw.at_least("3.02.01") and wifi.at_least("1.00.23") and board.at_least("1.03.00")
    )
    yield spec.video(
        (("movie", "Movie"), ("game", "Game")),
        video(brightness=Slider(1, 100, 50) if inline else None),
        sound=uploads_scenes_and_plays_video_sound,
        edges=via.edge_levels(
            preserve_pair=True,
            editor=Slider(1, 100, 50),
            confirm=Read.RELATIVE_BRIGHTNESS,
        )
        if edges
        else None,
        whole_brightness=via.whole_brightness(Slider(1, 100, 50), evidence=Read.WHOLE_RELATIVE_BRIGHTNESS)
        if whole
        else None,
        white_balance=white_balance(adjustable=balance and not protocol_1_1),
        blank_screen=via.blank_screen(
            SAME_TONE_DETECTION, 10, 300, BLANK_SCREEN_TIMERS, is_on=read.exactly_one, evidence=ACK, start=False
        )
        if edges
        else None,
        border=None,
        # Where the edges also have a level each, the two are told apart by name.
        names=replace(NAMES, whole_relative_brightness="Whole-strip brightness") if edges else NAMES,
        confirm=read.mode,
        mode_settings=frozenset({VideoSetting.CAPTURE_REGION, VideoSetting.SATURATION}),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
