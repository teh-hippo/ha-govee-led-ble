"""H1AB2 strip light."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    CutLength,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import NATIVE, PAINT, PALETTE
from .music import music
from .templates import templates

protocols = ("1/1", "1/2")
name_chosen = False
identity_reads = connect_reads(query="physical_ic_count")
connection = Connection(section_pages_report_static_appearance_in_any_mode=True, pacing=Pacing(identity_interval=0.0))
_WHOLE_METRES = range(10, 51, 10)  # ten lights a metre, 1 to 5 m


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    lights = read.installed_lights(nominal=50, physical_limit=32767)
    white = via.kelvin(1000, 10000, palette_aliases=True)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(min(read.reported_lights, 10))
    yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(lights.groups(1, limit=10, round_up=True), rgb=colour, brightness=via.set_section_levels)
    yield spec.settings(via.gradual, via.power_return, via.cut_length(lights, _WHOLE_METRES, CutLength.Form.listed))

    yield spec.scenes(unit.menu.scenes, via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01))
    yield spec.device_presets(limit=6)
    yield spec.music(
        music,
        via.music,
        sensitivity=(0, 99),
    )
    yield spec.sync(via.music_group, max_members=5, same_brightness=True)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights, PAINT), via.upload_then_start.with_before_write_interval(wait_on_1x))
    layers = via.upload_then_start_as_scene(fixed=402).with_before_write_interval(wait_on_1x)
    yield spec.design(unit.menu.layers(templates, blank=BLANK_LAYER), layers)
    yield spec.design(unit.menu.accumulation(NATIVE), via.upload_then_start("a3", fixed=254))

    yield spec.reports(read.mode, read.sections(4, colour=read.steady_reply_fills_sections_white))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
