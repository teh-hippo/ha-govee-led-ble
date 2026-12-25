"""H70B1 RGBIC Curtain Lights."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from .music import EXTENDED_MUSIC, MUSIC

identity = product_identity(protocols=("1/1", "2/1"))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2000, 9000)

    yield spec.layout(lights=520)
    yield spec.light(power=via.power, brightness=via.percent, rgb=via.repeat_tint, white=white)
    yield spec.settings(via.curtain_direction("right", "left"))

    yield spec.scenes(unit.menu.scenes, via.curtain_scene)
    yield spec.music(
        EXTENDED_MUSIC if unit.firmware.at_least("1.00.23") else MUSIC,
        via.counted_palette,
        sensitivity=(0, 99),
    )
    yield spec.design(
        unit.menu.drawing(20, 26, layers=5, max_upload_frames=97),
        via.upload_then_start("a3", encoding="curtain"),
    )

    yield spec.reports(read.mode, read.colour_if_present)
