"""H7020 outdoor bulb strings."""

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
from .effects import LAYERS, MUSIC, PALETTE, TEMPLATES
from .power import POWER_MEMORY
from .status import ON_CONNECT

protocols = ("1/1", "2/1")
layer_templates = TEMPLATES
name_chosen = False
connection = Connection(section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0))
identity_reads = connect_reads(query="configured_strings")


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2000, 9000)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    # Any reported count lays out the bulbs, up to the 56 that one colour command can address.
    installation = via.strings((1, 2), bulbs=15, nominal=15, reported=range(1, 128), physical_limit=56)
    bulbs = installation.lights
    yield spec.layout(lights=bulbs)
    yield spec.colour_pieces((bulbs.count or 0) if read.configured else 0)
    yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
    yield spec.settings(installation)

    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(bulbs, rgb=colour, brightness=via.set_section_levels)
    yield spec.settings(POWER_MEMORY)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01))
    yield spec.music(MUSIC, via.music, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    layers = via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x)
    yield spec.design(unit.menu.layers(LAYERS, blank=BLANK_LAYER), layers.with_authored_before_write_interval(0.0))

    yield spec.reports(read.mode, read.sections(3), read.on_connect(*ON_CONNECT))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
