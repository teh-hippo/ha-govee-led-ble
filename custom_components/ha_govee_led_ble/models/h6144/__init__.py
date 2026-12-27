"""H6144 RGBIC Strip Lights: two 5 m strips with 50 lights and 15 colour sections."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection
from ..versions import ReportedVersion
from ..vocab import (
    StaticColour,
    colour_from_section_pages_not_mode_0b,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
)
from .music import MASKED_MUSIC, STANDARD_MUSIC, short_energetic_selector, uploaded_effects
from .templates import templates

protocols = ("1/1", "1/2", "2/1")
name_chosen = False
connection = Connection(section_pages_report_static_appearance_in_any_mode=False)


def _bk_01(hw: ReportedVersion) -> bool:
    """BK boards report seven characters such as "2.01.00"."""
    return hw.seven_characters_with_major("2") and hw.text is not None and hw.text.split(".")[1] == "01"


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, unit.protocol
    scene_wait = 0.12 if unit.hardware_1x or hw.in_half_open_range("2.01.00", "2.02.00") else 0.0
    protocol_1 = pair in ("1/1", "1/2")
    levels = (
        fw.at_least("0.00.01") and ((hw.at_least("0.00.01") and hw.below("1.00.00")) or hw.at_least("2.00.00"))
    ) or (fw.at_least("1.06.00") and hw.at_least("1.00.01") and hw.below("2.00.00"))
    white = via.kelvin(2000, 9000)
    colour = StaticColour(
        send_section_rgb_and_kelvin if levels else send_section_rgb,
        colour_from_section_pages_not_mode_0b,
        white_or_its_reported_rgb,
    )
    lights = 50

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(15)
    yield spec.light(
        power=via.power, brightness=via.scaled(20, 254) if unit.hardware_1x else via.percent, rgb=colour, white=white
    )
    yield spec.sections(15, rgb=colour, brightness=via.set_section_levels if levels else None)
    yield spec.settings(via.gradual)
    if fw.at_least("1.04.00") or pair == "1/2":
        yield spec.scenes(
            unit.menu.scenes,
            (via.select_or_upload if levels else via.layered_scenes(any_scene_format=False)).with_before_write_interval(
                scene_wait
            ),
        )
    else:
        yield spec.scenes(unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22), via.select_scene)
    uploaded_music = (protocol_1 and unit.hardware_1x and fw.at_least("1.07.00")) or (
        pair == "2/1" and _bk_01(hw) and fw.at_least("2.04.00")
    )
    inline = MASKED_MUSIC if protocol_1 else STANDARD_MUSIC
    yield spec.music(
        (*inline, *uploaded_effects(lights)) if uploaded_music else inline,
        short_energetic_selector if protocol_1 else via.music,
        sensitivity=(0, 99),
        before_write_interval=0.3 if unit.hardware_1x and protocol_1 and fw.at_least("1.07.00") else 0.0,
    )
    yield spec.design(
        unit.menu.palettes(combined=True),
        via.early_upload_then_start.with_before_write_interval(scene_wait) if protocol_1 else via.upload_then_start,
    )
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    if levels or fw.at_least("1.04.00"):
        yield spec.design(unit.menu.paint(lights), via.upload_then_start.with_before_write_interval(wait_on_1x))
    if levels or fw.at_least("1.04.00") or pair == "1/2":
        layers = via.workshop_then_start.with_before_write_interval(wait_on_1x)
        if levels:
            layers = layers.with_authored_brightness_algorithm(1)
        yield spec.design(unit.menu.layers(templates), layers)
    yield spec.reports(
        read.mode,
        read.sections(3 if levels else 4, colour=read.sections_show_white_rgb, colour_only=not levels),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
