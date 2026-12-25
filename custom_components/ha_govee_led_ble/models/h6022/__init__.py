"""H6022 table lamp with a 12 by 11 drawing grid."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from .effects import PALETTE
from .music import MUSIC

identity = product_identity(protocols=("1/1", "2/1", "2/2"))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2700, 6500, direct_rgb=(0, 0, 0))

    yield spec.light(power=via.power, brightness=via.percent, rgb=via.swatch_or_rgb, white=white)
    yield spec.settings(via.gradual)

    yield spec.scenes(unit.menu.scenes, via.matrix_scene)
    yield spec.music(MUSIC, via.compact_music, sensitivity=(0, 99))
    yield spec.design(
        unit.menu.drawing(12, 11, layers=3, speed_min=1, max_upload_frames=24),
        via.upload_then_start("a3", encoding="coordinates", require=read.prefix_status),
    )
    yield spec.design(unit.menu.palettes(PALETTE), via.upload_then_start)

    yield spec.reports(read.mode, read.colour_if_present)
