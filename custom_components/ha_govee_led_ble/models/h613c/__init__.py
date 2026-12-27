"""H613C 15 m RGB LED Strip."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read
from ..vocab import (
    BLOOM,
    DYNAMIC_AND_SOFT,
    SHINY,
    WHOLE_BASIC_PALETTE,
    StaticColour,
    flagged,
    send_whole_early,
    send_whole_tinted,
    signed,
    single_music,
    style_and_sensitivity,
    style_by_code,
    style_by_flag,
    styled_music,
    white_or_its_reported_rgb,
)

protocols = ("10/1", "10/2", "65535/255")
name_chosen = False
connection = Connection(pacing=Pacing(byte_index_upload_interval=0.3))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, pair = unit.firmware, unit.protocol
    type_ten = pair in ("10/1", "10/2")
    upload = via.strip_palette_upload if type_ten else via.early_upload_then_start
    white = via.kelvin(2000, 9000)

    yield spec.light(
        power=via.power,
        brightness=via.percent if type_ten else via.scaled(6, 254),
        rgb=StaticColour(send_whole_tinted, signed, white_or_its_reported_rgb)
        if type_ten
        else StaticColour(send_whole_early, flagged, white_or_its_reported_rgb),
        white=white,
        confirm_rgb=Read.COLOUR_MODE,
        confirm_white=Read.COLOUR_MODE,
    )
    if pair == "10/2" or fw.at_least("1.03.00"):
        yield spec.scenes(unit.menu.scenes, via.select_or_upload_palette)
    elif type_ten:
        yield spec.scenes(unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 16), via.select_scene)
    else:
        yield spec.scenes(unit.menu.scenes.only(4, 5, 7, 8, 9, 10, 16), via.select_scene)
    if type_ten and unit.picker_palettes:
        music, start, reply = (*DYNAMIC_AND_SOFT, BLOOM, SHINY), via.music, style_by_code
    elif type_ten:
        music, start, reply = DYNAMIC_AND_SOFT, via.music, style_by_flag
    elif fw.at_least("1.07.00"):
        music, start, reply = (*DYNAMIC_AND_SOFT, BLOOM, SHINY), via.styled_music, style_and_sensitivity
    elif fw.at_least("1.03.00"):
        music, start, reply = DYNAMIC_AND_SOFT, via.styled_music, styled_music
    else:
        music, start, reply = DYNAMIC_AND_SOFT[:1], via.single_music, single_music
    yield spec.music(music, start, sensitivity=(0, 99), confirm=read.ack if reply is style_by_flag else None)
    yield spec.design(unit.menu.palettes(WHOLE_BASIC_PALETTE, combined=True), upload)

    yield spec.reports(
        read.mode,
        read.music(reply),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
