"""H613D 20 m RGB LED Strip."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    flagged_or_lowest,
    send_whole_temperature_flag,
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
from .menus import BLOOM, DYNAMIC_AND_SOFT, SHINY, WHOLE_BASIC_PALETTE

protocols = ("10/1", "10/2", "65535/255")
name_chosen = False
identity_reads = connect_reads()
connection = Connection(section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, pair = unit.firmware, unit.protocol
    ten = pair in ("10/1", "10/2")
    upload = via.strip_palette_upload if ten else via.counted_upload_then_start.with_before_write_interval(0.12)
    white = via.kelvin(2000, 9000)

    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent if ten else via.scaled(6, 254),
        rgb=white_swatch_sent_with_kelvin(
            white.kelvin, white_rgb_in_both_fields=True, read=signed, agrees=white_or_its_reported_rgb
        )
        if ten
        else white_swatch_sent_as_kelvin(
            send_whole_temperature_flag,
            white.kelvin,
            read=flagged_or_lowest(white.kelvin),
            agrees=white_or_its_reported_rgb,
        ),
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    scene_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    if pair == "10/2" or fw.at_least("1.03.00"):
        yield spec.scenes(unit.menu.scenes, via.select_or_upload_palette.with_before_write_interval(scene_wait))
    elif ten:
        yield spec.scenes(unit.menu.scenes, via.select_any_scene)
    else:
        yield spec.scenes(unit.menu.scenes.only(4, 5, 7, 8, 9, 10, 16), via.select_scene)
    uploaded_music = unit.picker_palettes if ten else fw.at_least("1.07.00")
    if ten and uploaded_music:
        music, start, reply = (*DYNAMIC_AND_SOFT, BLOOM, SHINY), via.music, style_by_code
    elif ten:
        music, start, reply = DYNAMIC_AND_SOFT, via.music, style_by_flag
    elif uploaded_music:
        music, start, reply = (*DYNAMIC_AND_SOFT, BLOOM, SHINY), via.styled_music, style_and_sensitivity
    elif fw.at_least("1.03.00"):
        music, start, reply = DYNAMIC_AND_SOFT, via.styled_music, styled_music
    else:
        music, start, reply = DYNAMIC_AND_SOFT[:1], via.single_music, single_music
    yield spec.music(
        music,
        start,
        sensitivity=(0, 99),
        confirm=read.ack if reply is style_by_flag else None,
        before_write_interval=0.3 if uploaded_music and unit.hardware_1x else 0.0,
    )
    yield spec.design(unit.menu.palettes(WHOLE_BASIC_PALETTE, combined=True), upload)

    yield spec.reports(
        read.mode,
        read.music(reply),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
