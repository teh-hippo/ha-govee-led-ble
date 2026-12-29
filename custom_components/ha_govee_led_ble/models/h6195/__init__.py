"""H6195 Govee Smart Multicolour Strip Light with two 10 m RGB strips."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    RGB_WHITE,
    Span,
    signed,
    style_and_sensitivity,
    style_by_code,
    style_by_flag,
    styled_music,
    white_or_its_reported_rgb,
    white_swatch_sent_with_kelvin,
)
from .menus import BLOOM, DYNAMIC_AND_SOFT, SHINY, WHOLE_BASIC_PALETTE

DIY_SLOTS = (1, 240)

protocols = ("1/1", "1/2", "2/1")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)


def _picker_palettes(unit: Unit) -> bool:
    hw = unit.hardware
    return unit.firmware.at_least("2.04.00") and (
        hw.in_half_open_range("2.01.00", "2.02.00")
        or hw.in_half_open_range("3.00.00", "3.04.00")
        or hw.in_half_open_range("3.05.00", "4.00.00")
    )


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, pair = unit.firmware, unit.protocol
    protocol_2_1 = pair == "2/1"
    upload = (
        via.strip_palette_upload(slots=DIY_SLOTS)
        if pair == "2/1"
        else via.counted_upload_then_start(slots=DIY_SLOTS).with_before_write_interval(0.12)
    )
    palettes = _picker_palettes(unit) if protocol_2_1 else unit.hardware_1x and fw.at_least("1.07.00")
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)

    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness)
        if protocol_2_1
        else via.scaled(6, 254, confirm=read.brightness),
        rgb=white_swatch_sent_with_kelvin(
            white.kelvin, white_rgb_in_both_fields=True, read=signed, agrees=white_or_its_reported_rgb
        ),
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    scene_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    if pair == "1/2" or fw.at_least("1.03.00"):
        yield spec.scenes(
            unit.menu.scenes,
            via.select_or_upload_palette.with_before_write_interval(scene_wait),
            confirm=read.mode,
            speed_names=(),
        )
    elif protocol_2_1:
        yield spec.scenes(
            unit.menu.scenes,
            via.select_any_scene,
            confirm=read.mode,
            speed_names=(),
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(4, 5, 7, 8, 9, 10, 16),
            via.select_scene,
            confirm=read.mode,
            speed_names=(),
        )
    if protocol_2_1:
        reply = style_by_code if palettes else style_by_flag
    else:
        reply = style_and_sensitivity if palettes else styled_music
    yield spec.music(
        (*DYNAMIC_AND_SOFT, BLOOM, SHINY) if palettes else DYNAMIC_AND_SOFT,
        via.music if protocol_2_1 else via.styled_music,
        sensitivity=Span(0, 99, 99),
        confirm=read.ack if reply is style_by_flag else read.mode,
        before_write_interval=0.3 if palettes and not protocol_2_1 else 0.0,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="dynamic",
    )
    yield spec.design(unit.menu.palettes(WHOLE_BASIC_PALETTE, combined=True), upload, confirm=read.mode)

    yield spec.reports(
        read.mode,
        read.music(reply),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
