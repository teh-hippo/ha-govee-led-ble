"""H6042 TV Light Bar 2."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Read
from ..vocab import StaticColour, on_pages, or_as_tint, send_sections
from .effects import PALETTE
from .music import MUSIC

identity = product_identity(protocols=("1/1", "2/1"))


def _shown(_on: bool) -> tuple[Read, ...]:
    return Read.COLOUR_MODE, Read.BRIGHTNESS, Read.SEGMENTS


connection = Connection(retained_palette=True, power_refresh=_shown)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    white = via.kelvin(2000, 9000)

    yield spec.layout(lights=14)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(5, rgb=colour, white=white, brightness=via.relative_level)
    yield spec.settings(via.gradual, via.power_return_state)
    yield spec.actions(via.set_logo)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(MUSIC, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)

    yield spec.reports(read.mode, read.sections(4, colour=read.refill), read.logo_mode("auto", "custom"))
