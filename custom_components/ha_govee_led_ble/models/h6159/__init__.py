"""H6159 RGB strip light."""

from collections.abc import Iterator

from ..identity import (
    Advertised,
    Decision,
    NameChosen,
    NameForm,
    ProtocolRules,
    Rejected,
    RejectReason,
    awaiting,
    connect_reads,
    name_form,
    unnamed,
)
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, ConnectRead, Pacing, Read
from ..vocab import (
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

protocols = ("2/1",)
name_chosen = True
# The name-chosen controller may miss the first firmware request but answer once the hardware read has completed.
name_chosen_reads = (
    ConnectRead(Read.FIRMWARE, optional=True),
    ConnectRead(Read.HARDWARE),
    ConnectRead(Read.FIRMWARE, optional=True, unless_known=True),
)
identity_reads = connect_reads()
connection = Connection(section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, listed = unit.firmware, not unit.name_chosen
    upload = (
        via.counted_upload_then_start.with_before_write_interval(0.12)
        if unit.hardware_1x and not listed
        else via.strip_palette_upload
    )
    white = via.kelvin(2000, 9000)

    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent if listed else via.scaled(6, 254),
        rgb=white_swatch_sent_with_kelvin(
            white.kelvin, white_rgb_in_both_fields=True, read=signed, agrees=white_or_its_reported_rgb
        )
        if listed
        else white_swatch_sent_as_kelvin(
            send_whole_temperature_flag, white.kelvin, read=signed, agrees=white_or_its_reported_rgb
        ),
        white=white,
    )
    scene_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    if listed or fw.at_least("1.03.00"):
        yield spec.scenes(
            unit.menu.scenes, via.select_or_upload.with_before_write_interval(scene_wait), local=(0, 1, 4, 5, 7, 8, 9)
        )
    else:
        yield spec.scenes(unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9), via.select_scene)
    uploaded_music = unit.picker_palettes if listed else fw.at_least("1.07.00")
    if listed and uploaded_music:
        music, start, reply = (*DYNAMIC_AND_SOFT, BLOOM, SHINY), via.music, style_by_code
    elif listed:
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
    yield spec.design(unit.menu.palettes(WHOLE_BASIC_PALETTE, combined=listed or fw.at_least("1.02.03")), upload)

    yield spec.reports(
        read.mode,
        read.music(reply),
    )


def identify(evidence: Advertised) -> Decision:
    """A GBK_ name with any ID but 2/1 runs the controller the SKU selects, as does every other name form."""
    pair = evidence.pair
    match name_form(evidence.name, "H6159"):
        case NameForm.GBK if pair is None:
            return awaiting(evidence)
        case NameForm.GBK if pair is not None and str(pair) in protocols:
            return ProtocolRules(pair, str(pair))
        case NameForm.GBK:
            return NameChosen(pair)
        case NameForm.GVH_COMPACT:
            return Rejected(RejectReason.UNSUPPORTED_NAME)
        case None:
            return unnamed(evidence)
    return NameChosen()
