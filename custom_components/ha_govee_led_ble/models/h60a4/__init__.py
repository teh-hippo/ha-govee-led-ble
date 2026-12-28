"""H60A4 ceiling light."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Read
from ..vocab import StaticColour, on_pages, or_as_tint, send_sections
from .status_reads import COMBINED_STATUS

identity = product_identity(protocols=("1/2",), versions=(), listed_only=True)
connection = Connection(bulk_connect=(Read.SEGMENTS,))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.mode),
        rgb=colour,
        white=via.kelvin(2700, 6500),
        confirm_white=Read.COLOUR_MODE,
        confirm_rgb=Read.SEGMENTS,
    )
    # A relative-level write selects the retained RGB palette, so restore levels before CCT.
    yield spec.sections(11, rgb=colour, brightness=via.relative_level, restore_order=("level", "colour"))
    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.reports(read.mode, read.sections(4, combined=True))
    yield COMBINED_STATUS
