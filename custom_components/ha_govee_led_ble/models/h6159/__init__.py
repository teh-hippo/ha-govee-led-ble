"""H6159 RGB strip light."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    BLOOM,
    DYNAMIC_AND_SOFT,
    SHINY,
    WHOLE_BASIC_PALETTE,
    MusicCode,
    MusicMode,
    send_whole_early,
    signed,
    single_music,
    style_and_sensitivity,
    style_by_code,
    style_by_flag,
    styled_music,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
    white_swatch_sent_with_kelvin,
)
from .identity import Policy

identity = product_identity(
    protocols=("2/1",),
    named=("GBK_",),
    original_names=("ihoment_H6159_", "Govee_H6159_", "Minger_H6159_", "GVH6159_", "GV6159_", "GV6159"),
    policy=Policy,
)
connection = Connection(pacing=Pacing(byte_index_upload_interval=0.3))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, unit.protocol
    type_two = pair == "2/1"
    first_board = hw.at_least("1.00.00") and hw.below("2.00.00")
    upload = via.early_upload_then_start if first_board and not type_two else via.strip_palette_upload
    white = via.kelvin(2000, 9000)

    yield spec.light(
        power=via.power,
        brightness=via.percent if type_two else via.scaled(6, 254),
        rgb=white_swatch_sent_with_kelvin(white.kelvin, repeat_tint=True, read=signed, agrees=white_or_its_reported_rgb)
        if type_two
        else white_swatch_sent_as_kelvin(send_whole_early, white.kelvin, read=signed, agrees=white_or_its_reported_rgb),
        white=white,
    )
    if type_two or fw.at_least("1.03.00"):
        yield spec.scenes(unit.menu.scenes, via.select_or_upload, local=(0, 1, 4, 5, 7, 8, 9))
    else:
        yield spec.scenes(unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9), via.select_scene)
    if type_two and unit.picker_palettes:
        music, start, reply = (*DYNAMIC_AND_SOFT, BLOOM, SHINY), via.music, style_by_code
    elif type_two:
        music, start, reply = DYNAMIC_AND_SOFT, via.music, style_by_flag
    elif fw.at_least("1.07.00"):
        music, start, reply = (*DYNAMIC_AND_SOFT, BLOOM, SHINY), via.styled_music, style_and_sensitivity
    elif fw.at_least("1.03.00"):
        music, start, reply = DYNAMIC_AND_SOFT, via.styled_music, styled_music
    else:
        music, start, reply = (MusicMode("music", MusicCode.dynamic),), via.single_music, single_music
    yield spec.music(music, start, sensitivity=(0, 99), confirm=read.ack if reply is style_by_flag else None)
    yield spec.design(unit.menu.palettes(WHOLE_BASIC_PALETTE, combined=type_two or fw.at_least("1.02.03")), upload)

    yield spec.reports(
        read.mode,
        read.music(reply),
    )
