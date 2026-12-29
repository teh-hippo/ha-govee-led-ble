"""H612A RGBIC+W Strip Light."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    colour_from_section_pages_not_mode_0b,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .music import music
from .outputs import SECTIONS_TO_READ
from .paint import PAINT
from .palette import PALETTE
from .templates import templates

protocols = ("1/1", "1/2", "2/1")
name_chosen = False
identity_reads = connect_reads(query="physical_ic_count")
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=True,
    sections_to_read=SECTIONS_TO_READ,
    pacing=Pacing(identity_interval=0.0),
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    installation = via.light_count(1, 20, nominal=20)
    yield spec.settings(installation)
    lights = installation.lights
    white = via.kelvin(2700, 6500, palette_aliases=True)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin,
        white.kelvin,
        read=colour_from_section_pages_not_mode_0b,
        agrees=white_or_its_reported_rgb,
    )
    yield spec.layout(lights=lights)
    yield spec.colour_pieces(min(max(-(-read.reported_lights // 2), 1), 10))
    yield spec.layer_limits(layers=5, colours=6, template_colours=8, brightness_patterns=3)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(lights.groups(2, limit=10, round_up=True), rgb=colour, brightness=via.set_section_levels)
    yield spec.settings(via.gradual, via.power_return)

    scenes = via.layered_scenes(any_scene_format=True).with_before_write_interval(wait_on_1x_or_2_01)
    yield spec.scenes(unit.menu.scenes, scenes)
    yield spec.music(music, via.music, sensitivity=(0, 99), before_write_interval=0.3 if unit.hardware_1x else 0.0)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights, PAINT), via.upload_then_start.with_before_write_interval(wait_on_1x))
    layers = via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x)
    yield spec.design(unit.menu.layers(templates, blank=BLANK_LAYER), layers)

    yield spec.reports(read.mode, read.sections(4, colour=read.sections_show_white_rgb), read.light_count)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
