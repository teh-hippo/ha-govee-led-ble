"""H8604 Smart AI Sync Box."""

from collections.abc import Iterator

from ...models.status import Read
from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    RGB_WHITE,
    Slider,
    Span,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import PALETTE
from .music import MUSIC, music_reply, selector
from .video import BLANK_SCREEN, CALIBRATE_HDR, OWN, controls, video

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1", "3/1")
name_chosen = False
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)
identity_reads = connect_reads(
    query="physical_ic_count", optional=("wifi_firmware", "wifi_hardware"), versions=("firmware", "hardware")
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    hdr = unit.wifi_firmware.at_least("2.02.11") and unit.wifi_hardware.one_of("2.01.11")
    white = via.kelvin(2000, 9000, palette_aliases=True, direct_rgb=RGB_WHITE)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    lights = read.installed_lights(nominal=90, physical_limit=32767)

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
        brightness=via.set_section_levels.together((1, 2, 3), (4, 5, 6, 7), (8, 9, 10), (11, 12, 13, 14)),
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    yield spec.settings(
        via.installation_diagram(1, 2, 3, 4), via.gradual(recover=True), via.power_return_state("previous", "on", "off")
    )

    yield spec.scenes(
        unit.menu.scenes,
        via.layered_scenes(any_scene_format=True).with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.music(
        MUSIC,
        selector,
        sensitivity=Span(0, 99, 99),
        keeps_choices=True,
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.video(
        ("movie",),
        video(hdr=hdr),
        sound=True,
        edges=via.edge_levels(preserve_pair=True, editor=Slider(1, 100, 50)),
        blank_screen=BLANK_SCREEN,
        border=via.black_border(start=False),
        controls=controls(hdr=hdr),
    )
    yield OWN
    if hdr:
        yield spec.actions(CALIBRATE_HDR)
    yield spec.sync(via.video_group, max_members=10, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(
        unit.menu.layers,
        via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x),
        confirm=read.mode,
    )

    yield spec.reports(
        read.mode, read.sections(4, colour_only=False, combined=False, colour=None), read.video, read.music(music_reply)
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
