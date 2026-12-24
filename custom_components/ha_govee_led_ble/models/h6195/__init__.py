"""H6195 Govee Smart Multicolour Strip Light with two 10 m RGB strips."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read

identity = product_identity(
    query="protocol_id", protocols=("1/1", "1/2", "2/1"), listed_only=True, prefer_advertised=True
)
connection = Connection(pacing=Pacing(byte_index_upload_interval=0.25))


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
        rgb=via.swatch_or_rgb(repeat_tint=unit.advertised) if unit.listed else via.whole_colour,
        white=white,
        confirm_rgb=Read.COLOUR_MODE,
        confirm_white=Read.COLOUR_MODE,
    )
    yield spec.settings(via.write_only_power_return(confirm=read.ack))
    if pair == "1/2" or fw.at_least("1.03.00"):
        yield spec.scenes(unit.menu.scenes, via.select_or_upload_palette)
    else:
        yield spec.scenes(unit.menu.scenes.only(4, 5, 7, 8, 9, 10, 16), via.select_scene)
    yield spec.music(
        unit.menu.dynamic_and_soft.with_palettes() if palettes else unit.menu.dynamic_and_soft,
        via.music if advertised_v2 else via.styled_music,
        sensitivity=(0, 99),
    )
    yield spec.design(unit.menu.palettes(combined=True, speed_min=0), upload)

    yield spec.reports(
        read.mode,
        read.signed_kelvin,
        read.picker_music(unit) if advertised_v2 else read.style_and_sensitivity if palettes else read.styled_music,
    )
