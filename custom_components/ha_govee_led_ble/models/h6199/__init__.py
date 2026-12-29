"""H6199 DreamView T1."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read
from ..vocab import (
    RGB_WHITE,
    SAME_TONE_DETECTION,
    Slider,
    Span,
    StaticColour,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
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
from .video import BLANK_SCREEN_TIMERS, video, white_balance

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1", "3/1", "4/1")
name_chosen = False
identity_reads = connect_reads(optional=("wifi_firmware", "wifi_hardware"), versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    optional_reads=(Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS, Read.GRADUAL),
    pacing=Pacing(identity_interval=0.0),
    bulk_partial=False,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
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
        layers=5,
        colours=6,
        fewest_colours=1,
        brightness_patterns=3,
        blank=BLANK_LAYER,
        brightness_orders=(
            "Brightest to Darkest",
            "Brightest, Darkest, Brightest",
            "Darkest to Brightest",
            "Darkest, Brightest, Darkest",
        ),
        movement_directions=("Forward", "Backward", "Forward and Back", "Back and Forward"),
    )
    yield spec.layer_fit(most_random=25, lights_per_segment=2, spare_lights=2)
    yield spec.light(
        power=via.power,
        brightness=via.scaled(20, 254, confirm=read.brightness)
        if protocol_1_1
        else via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.sections(
        15,
        rgb=colour,
        brightness=None if protocol_1_1 else via.set_section_levels,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    wait_before_each_write = 0.12 if unit.hardware_1x or hw.in_half_open_range("2.01.00", "2.02.00") else 0.0
    yield spec.settings(via.camera_position("top", "bottom"), GRADIENT, STRIP_DIRECTION)
    if uploads_scenes_and_plays_video_sound:
        yield spec.scenes(
            unit.menu.scenes,
            via.layered_scenes(any_scene_format=True).with_before_write_interval(wait_before_each_write),
            confirm=read.mode,
            speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22),
            via.select_scene.with_before_write_interval(wait_before_each_write),
            confirm=read.mode,
            speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
        )
    yield spec.music(
        PROTOCOL_1_1_MUSIC if protocol_1_1 else STANDARD_MUSIC,
        reversed_rhythm_style_selector if protocol_1_1 else via.music,
        sensitivity=Span(0, 99, 99),
        keeps_choices=not protocol_1_1,
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield from _describe_video(unit, spec, via, read, protocol_1_1, uploads_scenes_and_plays_video_sound)
    unread = (fw.value or 0) <= 0 or (hw.value or 0) <= 0  # as in the reference, a version not above 0 is unknown
    one_brightness = unread or (fw.at_least("1.09.00") and hw.at_least("3.02.01"))
    yield spec.sync(via.separate_group, max_members=5, same_brightness=one_brightness)
    yield spec.design(
        unit.menu.narrowed_palettes(PALETTE, combined=True, listed_families=frozenset({"video"})),
        via.counted_upload_then_start(slots=DIY_SLOTS).with_before_write_interval(0.12)
        if protocol_1_1
        else via.upload_then_start(slots=DIY_SLOTS),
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
            via.upload_then_start_as_scene(default=402).with_before_write_interval(layers_wait),
            confirm=read.mode,
        )
    yield spec.reports(
        read.mode,
        read.camera_status,
        read.sections(4, colour=read.sections_show_white_rgb, colour_only=protocol_1_1, combined=False),
        read.video,
        read.music(protocol_1_1_music_reply if protocol_1_1 else styled_music_reply),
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
        ("movie", "game"),
        video(brightness=Slider(1, 100, 50) if inline else None),
        sound=uploads_scenes_and_plays_video_sound,
        edges=via.edge_levels(preserve_pair=True, editor=Slider(1, 100, 50)) if edges else None,
        whole_brightness=Slider(1, 100, 50) if whole else None,
        white_balance=white_balance(adjustable=balance and not protocol_1_1),
        blank_screen=via.blank_screen(SAME_TONE_DETECTION, 10, 300, BLANK_SCREEN_TIMERS, start=False)
        if edges
        else None,
        border=None,
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
