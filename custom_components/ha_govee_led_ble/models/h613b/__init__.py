"""H613B 10 m RGB LED Strip."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read
from ..vocab import WHOLE_BASIC_PALETTE, StaticColour, flagged, or_as_tint, send_whole_early, send_whole_tinted, signed

identity = product_identity(
    protocols=("10/1", "10/2", "65535/255"),
    required_names=("ihoment_", "Govee_", "Minger_", "GBK_", "GV"),
    listed_only=True,
)
connection = Connection(pacing=Pacing(byte_index_upload_interval=0.3))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, pair = unit.firmware, unit.protocol
    type_ten = pair in ("10/1", "10/2")
    upload = via.strip_palette_upload if type_ten else via.early_upload_then_start
    white = via.kelvin(2000, 9000)

    yield spec.light(
        power=via.power,
        brightness=via.percent if type_ten else via.scaled(6, 254),
        rgb=StaticColour(send_whole_tinted, signed, or_as_tint)
        if type_ten
        else StaticColour(send_whole_early, flagged, or_as_tint),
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
    yield spec.music(
        unit.picker_music if type_ten else unit.menu.original_music(fw),
        via.music if type_ten else via.styled_music if fw.at_least("1.03.00") else via.single_music,
        sensitivity=(0, 99),
    )
    yield spec.design(unit.menu.palettes(WHOLE_BASIC_PALETTE, combined=True), upload)

    yield spec.reports(
        read.mode,
        read.picker_music(unit) if type_ten else read.original_music(fw),
    )
