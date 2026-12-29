"""H66A0 TV backlight."""

from collections.abc import Iterator

from ...models.status import Read
from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    RGB_WHITE,
    SAME_TONE_DETECTION,
    Slider,
    Span,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import PALETTE
from .music import music
from .paint import PAINT
from .presets import layers
from .video import BLANK_SCREEN_TIMERS, CALIBRATE_WHITE_BALANCE, CONTRAST, OWN, OWN_WITH_CALIBRATION, VIDEO

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1")
name_chosen = False
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)
identity_reads = connect_reads(
    query="physical_ic_count", optional=("wifi_firmware", "wifi_hardware"), versions=("firmware", "hardware")
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wifi = unit.wifi_firmware
    calibrate = unit.wifi_hardware.one_of("6.01.00") and wifi.below("1.00.22")
    white = via.kelvin(2700, 6500, palette_aliases=True, direct_rgb=RGB_WHITE)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    lights = read.installed_lights(nominal=90)

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(14)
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
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.sections(
        14,
        rgb=colour,
        white=white,
        brightness=via.set_section_levels.together((1, 2, 3), (4, 5, 6, 7), (8, 9, 10), (11, 12, 13, 14)),
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    yield spec.settings(
        via.installation_diagram(1, 2, 3, 4), via.gradual(recover=True), via.power_return_state("previous", "on", "off")
    )
    if calibrate:
        yield spec.actions(CALIBRATE_WHITE_BALANCE)
    yield spec.scenes(
        unit.menu.scenes,
        via.layered_scenes(any_scene_format=True).with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.music(
        music,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.video(
        ("movie", "game"),
        VIDEO,
        sound=True,
        edges=via.edge_levels(preserve_pair=True, editor=Slider(1, 100, 50)),
        blank_screen=via.blank_screen(SAME_TONE_DETECTION, 10, 300, BLANK_SCREEN_TIMERS, start=False),
        border=via.black_border(start=False),
        controls=(CONTRAST,),
    )
    yield OWN_WITH_CALIBRATION if wifi.at_least("1.01.16") else OWN
    yield spec.sync(via.video_group, max_members=10, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(
        unit.menu.paint(lights, PAINT),
        via.upload_then_start(slots=DIY_SLOTS).with_before_write_interval(wait_on_1x),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.layers(layers),
        via.upload_then_start_as_scene(fixed=402).with_before_write_interval(wait_on_1x),
        confirm=read.mode,
    )

    sections = read.sections(4, colour=read.steady_reply_fills_sections_white, colour_only=False, combined=False)
    yield spec.reports(read.mode, read.camera_status, sections, read.video)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
