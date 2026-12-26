"""H6195 Govee Smart Multicolour Strip Light with two 10 m RGB strips."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read
from ..vocab import (
    BLOOM,
    DYNAMIC_AND_SOFT,
    SHINY,
    WHOLE_BASIC_PALETTE,
    StaticColour,
    send_whole,
    signed,
    style_and_sensitivity,
    style_by_code,
    style_by_flag,
    styled_music,
    white_or_its_reported_rgb,
    white_swatch_sent_with_kelvin,
)
from .identity import Policy

identity = product_identity(query="protocol_id", protocols=("1/1", "1/2", "2/1"), listed_only=True, policy=Policy)
connection = Connection(pacing=Pacing(byte_index_upload_interval=0.3))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, unit.protocol
    advertised_v2 = unit.advertised and pair == "2/1"
    first_board = hw.at_least("1.00.00") and hw.below("2.00.00")
    upload = via.strip_palette_upload if pair == "2/1" else via.early_upload_then_start
    palettes = (
        fw.at_least("2.04.00")
        and (
            hw.in_half_open_range("2.01.00", "2.02.00")
            or hw.in_half_open_range("3.00.00", "3.04.00")
            or hw.in_half_open_range("3.05.00", "4.00.00")
        )
        if advertised_v2
        else first_board and fw.at_least("1.07.00")
    )
    white = via.kelvin(2000, 9000)

    yield spec.light(
        power=via.power,
        brightness=via.percent if advertised_v2 else via.scaled(6, 254),
        rgb=white_swatch_sent_with_kelvin(
            white.kelvin, repeat_tint=unit.advertised, read=signed, agrees=white_or_its_reported_rgb
        )
        if unit.listed
        else StaticColour(send_whole, signed, white_or_its_reported_rgb),
        white=white,
        confirm_rgb=Read.COLOUR_MODE,
        confirm_white=Read.COLOUR_MODE,
    )
    if pair == "1/2" or fw.at_least("1.03.00"):
        yield spec.scenes(unit.menu.scenes, via.select_or_upload_palette)
    else:
        yield spec.scenes(unit.menu.scenes.only(4, 5, 7, 8, 9, 10, 16), via.select_scene)
    if advertised_v2:
        reply = style_by_code if palettes else style_by_flag
    else:
        reply = style_and_sensitivity if palettes else styled_music
    yield spec.music(
        (*DYNAMIC_AND_SOFT, BLOOM, SHINY) if palettes else DYNAMIC_AND_SOFT,
        via.music if advertised_v2 else via.styled_music,
        sensitivity=(0, 99),
        confirm=read.ack if reply is style_by_flag else None,
    )
    yield spec.design(unit.menu.palettes(WHOLE_BASIC_PALETTE, combined=True), upload)

    yield spec.reports(
        read.mode,
        read.music(reply),
    )
