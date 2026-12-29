"""H70C2 RGBIC string lights."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, ConnectRead, Pacing, Read
from ..vocab import (
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .effects import PALETTE, PALETTE_WITH_STACKING_COLORFUL_AND_STRIKE
from .game import OWN as GAMES
from .music import music, music_with_sprawl_and_graffiti
from .paint import PAINT
from .templates import TEMPLATES, templates

protocols = ("1/1", "2/1")
layer_templates = TEMPLATES
name_chosen = False
identity_reads = connect_reads()
connection = Connection(section_pages_report_static_appearance_in_any_mode=True, pacing=Pacing(identity_interval=0.0))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2000, 9000)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    lights = 200

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(10)
    yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(10, rgb=colour, brightness=via.set_section_levels)
    yield spec.settings(via.gradual, via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01))
    yield spec.music(
        music_with_sprawl_and_graffiti if unit.firmware.at_least("1.00.09") else music,
        via.music,
        sensitivity=(0, 99),
    )
    yield spec.sync(via.music_group, max_members=10, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(
            PALETTE_WITH_STACKING_COLORFUL_AND_STRIKE if unit.firmware.at_least("1.00.14") else PALETTE, combined=True
        ),
        via.upload_then_start,
    )
    yield spec.design(unit.menu.paint(lights, PAINT), via.upload_then_start(fixed=800))
    yield spec.design(
        unit.menu.layers(templates, blank=BLANK_LAYER),
        via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x),
    )

    on_connect = read.on_connect(ConnectRead(Read.BRIGHTNESS), ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE))
    yield spec.reports(read.mode, read.sections(4), on_connect)
    if unit.firmware.at_least("1.00.10"):
        yield GAMES


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
