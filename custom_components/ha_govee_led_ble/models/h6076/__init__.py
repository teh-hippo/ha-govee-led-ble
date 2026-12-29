"""H6076 Floor Lamp Basic."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read, ReadName
from ..vocab import (
    colour_from_section_pages,
    described_music,
    every_colour_inline,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import PALETTE
from .music import MUSIC, music_with_uploaded_palettes
from .paint import PAINT

protocols = ("1/1", "2/1")
name_chosen = False


def _mode_and_pages(_on: bool) -> tuple[ReadName, ...]:
    return Read.COLOUR_MODE, Read.SEGMENTS


identity_reads = connect_reads()
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=True,
    power_refresh=_mode_and_pages,
    pacing=Pacing(identity_interval=0.0),
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    protocol_2_1 = unit.protocol == "2/1"
    white = via.kelvin(2700 if protocol_2_1 else 2200, 6500)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    palette_music = unit.firmware.at_least("1.02.00")
    lights = 14

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(7)
    yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.mode if protocol_2_1 else read.brightness),
        rgb=colour,
        white=white,
    )
    yield spec.sections(7, rgb=colour, brightness=via.set_section_levels)
    yield spec.settings(via.gradual)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01))
    yield spec.music(
        music_with_uploaded_palettes if palette_music else MUSIC,
        via.rhythm_flag,
        sensitivity=(0, 99),
    )
    yield spec.sync(via.music_group, max_members=5, same_brightness=True)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights, PAINT), via.upload_then_start.with_before_write_interval(wait_on_1x))
    yield spec.design(
        unit.menu.layers(blank=BLANK_LAYER),
        via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x_or_2_01),
    )

    yield spec.reports(
        read.mode,
        read.external_music,
        read.music(described_music if palette_music else every_colour_inline),
        read.sections(4, colour=read.sections_show_white_rgb, combined=protocol_2_1),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
