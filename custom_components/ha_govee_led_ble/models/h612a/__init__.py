"""H612A RGBIC+W Strip Light."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    StaticColour,
    colour_from_section_pages_not_mode_0b,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
)
from .music import music
from .outputs import SECTIONS_TO_READ
from .templates import templates

protocols = ("1/1", "1/2", "2/1")
name_chosen = False
identity_reads = connect_reads(query="physical_ic_count")
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=True,
    pacing=Pacing(byte_index_upload_interval=0.3),
    sections_to_read=SECTIONS_TO_READ,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    installation = via.light_count(1, 20, nominal=20)
    yield spec.settings(installation)
    lights = installation.lights
    white = via.kelvin(2700, 6500)

    colour = StaticColour(send_section_rgb_and_kelvin, colour_from_section_pages_not_mode_0b, white_or_its_reported_rgb)
    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(lights.groups(2, limit=10, round_up=True), rgb=colour, brightness=via.set_section_levels)
    yield spec.settings(via.gradual, via.power_return)

    yield spec.scenes(unit.menu.scenes, via.layered_scenes(any_scene_format=True))
    yield spec.music(music, via.music, sensitivity=(0, 99), before_write_interval=0.3 if unit.hardware_1x else 0.0)
    yield spec.design(unit.menu.palettes(combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start.with_packet_gap(0.1))
    layers = via.workshop_then_start.with_packet_gap(0.1).with_authored_brightness_algorithm(1)
    yield spec.design(unit.menu.layers(templates), layers)

    yield spec.reports(read.mode, read.sections(4, colour=read.sections_show_white_rgb), read.light_count)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
