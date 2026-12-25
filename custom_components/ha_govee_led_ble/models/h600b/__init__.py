"""H600B Govee Smart Bulb."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import WHOLE_LIGHT_PALETTE

identity = product_identity(protocols=("1/1", "2/1"))
connection = Connection(pacing=Pacing(idle_release=1.5))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(
        power=via.power,
        brightness=via.percent,
        rgb=via.swatch_or_rgb(confirm_white=read.numeric_kelvin),
        white=via.kelvin(2700, 6500),
    )

    yield spec.scenes(unit.menu.scenes, via.select_or_upload_palette)
    yield spec.design(unit.menu.palettes(WHOLE_LIGHT_PALETTE, combined=True), via.upload_then_start)

    yield spec.reports(
        read.power, read.brightness, read.static_mode, read.colour_if_present, read.scene, read.external_music
    )
