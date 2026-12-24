"""H1A43 LED Strip Light 2."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection

identity = product_identity(query="physical_ic_count", protocols=("1/1", "1/2", "1/3"))
connection = Connection(retained_palette=True)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    lights = read.installed_lights(nominal=20, physical_limit=32767)
    white = via.kelvin(1000, 10000)

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=via.rgb, white=white)
    yield spec.sections(lights.groups(1, limit=15), rgb=via.rgb, white=white, brightness=via.relative_level)
    yield spec.settings(via.gradual, via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(unit.menu.rgbic_with_splash, via.scaled_music(piano=7, fountain_pieces=0), sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.normal_layers, via.fixed_workshop_then_start)

    yield spec.reports(read.mode, read.sections(4, colour=read.refill))
