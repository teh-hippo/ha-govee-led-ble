"""H6020 Table Lamp 2 Pro x Sound by JBL."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Read

identity = product_identity(protocols=("1/1", "1/2", "1/3"), versions=())
connection = Connection(bulk_connect=(Read.TOUCH_KEY, "section_chunk"))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2700, 6500)

    yield spec.layout(lights=250)
    yield spec.light(power=via.power, brightness=via.percent, rgb=via.rgb, white=white)
    yield spec.sections(6, rgb=via.rgb, brightness=via.relative_level)
    yield spec.settings(via.gradual)
    if unit.protocol == "1/3":
        yield spec.settings(via.touch_key)
    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.design(unit.menu.drawing(21, 11, layers=10), via.upload_then_start("a4", encoding="raster"))
    yield spec.design(unit.menu.spatial, via.upload_then_start("a3", encoding="matrix_motion"))

    yield spec.reports(read.mode, read.sections(3, colour=read.retain), read.external_music)
