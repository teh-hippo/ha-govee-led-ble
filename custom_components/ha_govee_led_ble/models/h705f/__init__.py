"""H705F Govee Permanent Outdoor Lights 2, 150 ft."""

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
from .brightness import BRIGHTNESS_MODE
from .effects import LAYERED_PRESETS, MUSIC, PALETTE, TEMPLATES
from .groups import GROUPS, OWN
from .paint import PAINT

protocols = ("1/1", "1/2", "2/1")
layer_templates = TEMPLATES
name_chosen = False
connection = Connection(section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0))
identity_reads = connect_reads(query="physical_ic_count", optional=("wifi_firmware", "wifi_hardware"))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )
    installation = via.strings(range(1, 10), bulbs=12, nominal=108, reported=range(1, 10), physical_limit=224)
    yield spec.settings(installation)
    lights = installation.lights
    fw, hw = unit.wifi_firmware, unit.wifi_hardware
    groups = unit.protocol in ("1/2", "2/1") and (
        (fw.at_least("1.02.05") and hw.at_least("1.04.01")) or (fw.at_least("1.01.09") and hw.at_least("1.07.00"))
    )

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(read.reported_lights // 4)
    yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(lights.groups(4, limit=56, round_up=False), rgb=colour, brightness=via.set_section_levels)
    yield spec.settings(via.gradual, via.power_return, BRIGHTNESS_MODE)
    if groups:
        yield GROUPS
        yield OWN
    yield spec.scenes(unit.menu.scenes, via.select_or_upload.with_before_write_interval(wait_on_1x_or_2_01))
    yield spec.music(MUSIC, sensitivity=(0, 99))
    yield spec.sync(via.music_group, max_members=10, same_brightness=True)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights, PAINT), via.upload_then_start.with_before_write_interval(wait_on_1x))
    yield spec.design(
        unit.menu.layers(LAYERED_PRESETS, blank=BLANK_LAYER),
        via.upload_then_start_as_scene(fixed=402).with_before_write_interval(wait_on_1x),
    )

    on_connect = read.on_connect(ConnectRead(Read.BRIGHTNESS), ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE))
    yield spec.reports(read.mode, read.sections(4, minimum_lights=4), on_connect)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
