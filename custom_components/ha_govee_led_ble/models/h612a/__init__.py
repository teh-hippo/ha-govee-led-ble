"""H612A RGBIC+W Strip Light."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection

identity = product_identity(query="physical_ic_count", protocols=("1/1", "1/2", "2/1"))
connection = Connection(retained_palette=True, output_section_defaults=(10, 1))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    installation = via.light_count(1, 20, nominal=20)
    yield spec.settings(installation)
    lights = installation.lights
    white = via.kelvin(2700, 6500)

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=via.rgb, white=white)
    yield spec.sections(
        lights.groups(2, limit=10, round_up=True), rgb=via.rgb, brightness=via.relative_level, white=white
    )
    yield spec.settings(via.gradual, via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(unit.menu.rgbic, via.music, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.normal_layers, via.workshop_then_start)

    yield spec.reports(read.mode, read.sections(4, colour=read.tint))
