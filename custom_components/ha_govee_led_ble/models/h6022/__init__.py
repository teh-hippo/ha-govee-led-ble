"""H6022 table lamp with a 12 by 11 drawing grid."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..vocab import or_as_tint, swatch_with_temperature, whole
from .drawing import DRAWING
from .effects import PALETTE
from .music import MUSIC
from .presets import PRESETS
from .scenes import SCENES

identity = product_identity(protocols=("1/1", "2/1", "2/2"))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2700, 6500, direct_rgb=(0, 0, 0))

    yield spec.light(
        power=via.power,
        brightness=via.percent,
        rgb=swatch_with_temperature(white.kelvin, read=whole, agrees=or_as_tint),
        white=white,
    )
    yield spec.settings(via.gradual)

    yield spec.scenes(unit.menu.scenes, SCENES)
    yield spec.music(MUSIC, via.counted_palette, sensitivity=(0, 99))
    yield spec.design(
        unit.menu.drawing(editor=DRAWING),
        via.upload_then_start("a3", require=read.prefix_status),
    )
    yield spec.design(unit.menu.palettes(PALETTE), via.upload_then_start)

    yield PRESETS
    yield spec.reports(read.mode)
