"""H6099 TV Backlight 3 Lite."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import PALETTE
from .music import music
from .paint import PAINT
from .video import BLANK_SCREEN_TIMERS, VIDEO, WHITE_BALANCE

protocols = ("1/1", "2/1")
name_chosen = False
connection = Connection(section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0))
identity_reads = connect_reads(query="physical_ic_count", optional=("wifi_firmware",))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2000, 9000, palette_aliases=True)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    lights = read.installed_lights(nominal=50)

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(14)
    yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(
        14,
        rgb=colour,
        white=white,
        brightness=via.set_section_levels.together((1, 2, 3), (4, 5, 6, 7), (8, 9, 10), (11, 12, 13, 14)),
    )
    yield spec.settings(via.installation_diagram(1, 2, 3, 4), via.gradual, via.power_return_state)

    yield spec.scenes(
        unit.menu.scenes,
        via.layered_scenes(any_scene_format=True).with_before_write_interval(wait_on_1x_or_2_01),
    )
    yield spec.music(music, via.music, sensitivity=(0, 99))
    yield spec.video(
        ("movie", "game"),
        VIDEO,
        sound=True,
        edges=via.edge_levels(preserve_pair=True, start=100),
        white_balance=WHITE_BALANCE,
        blank_screen=via.blank_screen(10, 300, BLANK_SCREEN_TIMERS),
        border=unit.wifi_firmware.at_least("1.00.11"),
    )
    yield spec.sync(via.movie_first_group, max_members=7, same_brightness=True)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights, PAINT), via.upload_then_start.with_before_write_interval(wait_on_1x))
    yield spec.design(
        unit.menu.layers(blank=BLANK_LAYER),
        via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x),
    )

    yield spec.reports(read.mode, read.camera_status, read.sections(4, colour=read.sections_show_white_rgb), read.video)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
