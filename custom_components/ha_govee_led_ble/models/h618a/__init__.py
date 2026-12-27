"""H618A RGBIC Strip Lights."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection
from ..vocab import (
    colour_from_section_pages_not_mode_0b,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .music import music
from .templates import templates

protocols = ("2/1", "3/1")
name_chosen = False
connection = Connection(section_pages_report_static_appearance_in_any_mode=True)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    four_per_page = unit.protocol == "3/1" and unit.hardware.one_of("3.08.01") and unit.firmware.one_of("1.00.11")
    versioned = unit.firmware.at_least("1.06.00") and unit.hardware.at_least("1.00.02")
    white = via.kelvin(2000, 9000, palette_aliases=True)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin,
        white.kelvin,
        read=colour_from_section_pages_not_mode_0b,
        agrees=white_or_its_reported_rgb,
    )
    lights = 15

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(15, rgb=colour, brightness=via.set_section_levels)

    scenes = via.layered_scenes(any_scene_format=versioned).with_before_write_interval(wait_on_1x_or_2_01)
    yield spec.scenes(unit.menu.scenes, scenes)
    yield spec.music(music, via.music, sensitivity=(0, 99), before_write_interval=0.3 if unit.hardware_1x else 0.0)
    yield spec.design(unit.menu.palettes(combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start.with_before_write_interval(wait_on_1x))
    layers = via.workshop_then_start.with_before_write_interval(wait_on_1x).with_authored_before_write_interval(
        wait_on_1x_or_2_01
    )
    yield spec.design(unit.menu.layers(templates), layers)

    yield spec.reports(read.mode, read.sections(4 if four_per_page else 3, colour=read.sections_show_white_rgb))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
