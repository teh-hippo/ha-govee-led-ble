"""H6159 RGB strip light."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import WHOLE_BASIC_PALETTE, or_as_tint, send_whole_early, signed, swatch_as_white, swatch_with_temperature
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
        rgb=swatch_with_temperature(white.kelvin, repeat_tint=True, read=signed, agrees=or_as_tint)
        if type_two
        else swatch_as_white(send_whole_early, white.kelvin, read=signed, agrees=or_as_tint),
        white=white,
    )
    if type_two or fw.at_least("1.03.00"):
        yield spec.scenes(unit.menu.scenes, via.select_or_upload, local=(0, 1, 4, 5, 7, 8, 9))
    else:
        yield spec.scenes(unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9), via.select_scene)
    yield spec.music(
        unit.picker_music if type_two else unit.menu.original_music(fw, single="music"),
        via.music if type_two else via.styled_music if fw.at_least("1.03.00") else via.single_music,
        sensitivity=(0, 99),
    )
    yield spec.design(unit.menu.palettes(WHOLE_BASIC_PALETTE, combined=type_two or fw.at_least("1.02.03")), upload)

    yield spec.reports(
        read.mode,
        read.picker_music(unit) if type_two else read.original_music(fw),
    )
