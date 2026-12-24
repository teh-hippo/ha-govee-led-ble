"""H60A1 Ceiling Light."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit

identity = product_identity(protocols=("1/1", "2/1", "2/2"))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = unit.listed or (unit.firmware.one_of("1.02.20") and unit.hardware.one_of("1.04.03"))
    minimum = 2700 if unit.hardware.at_least("1.04.03") else 2200

    yield spec.layout(lights=14)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.ack),
        rgb=via.rgb if colour else None,
        white=via.kelvin(minimum, 6500) if colour else None,
    )
    if colour:
        yield spec.sections(14, rgb=via.rgb)
    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.design(unit.menu.palettes(profile="whole", combined=True, speed_min=0), via.upload_then_start)

    yield spec.reports(read.mode)
    if colour:
        yield spec.reports(read.sections(4))
