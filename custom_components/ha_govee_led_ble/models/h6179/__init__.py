"""H6179 RGB TV Backlight."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..vocab import WHOLE_BASIC_PALETTE, or_as_tint, signed, swatch_with_temperature

identity = product_identity(
    protocols=("1/1", "10/1", "10/2"),
    names_by_protocol={"1/1": ("ihoment_", "Govee_", "Minger_", "GV"), "10/1": ("GBK_",), "10/2": ("GBK_",)},
    listed_only=True,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, pair = unit.firmware, unit.protocol
    type_ten = pair in ("10/1", "10/2")
    upload = via.strip_palette_upload if type_ten else via.early_upload_then_start
    white = via.kelvin(2000, 9000)

    yield spec.light(
        power=via.power,
        brightness=via.percent if type_ten else via.scaled(20, 254),
        rgb=swatch_with_temperature(white.kelvin, repeat_tint=True, read=signed, agrees=or_as_tint),
        white=white,
    )
    if pair == "1/1":
        yield spec.settings(via.current_limit)
    if pair == "10/2" or (pair == "10/1" and fw.at_least("1.03.00")):
        yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    elif type_ten:
        yield spec.scenes(unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 16), via.select_scene)
    else:
        yield spec.scenes(unit.menu.scenes.only(4, 5, 7, 8, 9, 10, 16), via.select_scene)
    yield spec.music(
        unit.picker_music if type_ten else unit.menu.dynamic_and_soft,
        via.music if type_ten else via.styled_music,
        sensitivity=(0, 99),
    )
    yield spec.design(unit.menu.palettes(WHOLE_BASIC_PALETTE, combined=True), upload)

    yield spec.reports(read.mode, read.picker_music(unit) if type_ten else read.styled_music(capped=True))
