"""H61F5 Strip Light 2 Pro."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection
from . import presets

identity = product_identity(query="physical_ic_count", protocols=("2/2", "3/1", "4/1"))
connection = Connection(retained_palette=True)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    # The calibration menu ends at 100, but the reply can span the full section mask.
    lights = read.installed_lights(nominal=50, maximum=100, physical_limit=56 * 5)
    white = via.kelvin(1000, 10000) if unit.protocol == "4/1" else via.kelvin(2700, 6500)

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=via.rgb, white=white)
    yield spec.sections(
        lights.groups(5, limit=56, round_up=True), rgb=via.rgb, brightness=via.relative_level, white=white
    )
    yield spec.settings(via.gradual, via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(
        unit.menu.rgbic_with_splash(companion=unit.menu.sensitivity_only), via.scaled_music, sensitivity=(0, 99)
    )
    yield spec.sync(via.module, max_members=10, same_brightness=True, music_group=True)
    yield spec.device_presets(
        limit=6,
        inventory=presets.inventory,
        decode=presets.decode,
        add=presets.add,
        reorder=presets.reorder,
        delete=presets.delete,
    )
    yield spec.design(unit.menu.palettes(combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.normal_layers, via.fixed_workshop_then_start)

    yield spec.reports(read.mode, read.sections(4))
