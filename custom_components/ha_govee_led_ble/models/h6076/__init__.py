"""H6076 Floor Lamp Basic."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Read, ReadName
from ..vocab import (
    FLOOR_LAMP_PALETTE,
    StaticColour,
    described_music,
    every_colour_inline,
    on_pages,
    or_as_tint,
    send_sections,
)
from .music import MUSIC, extended_music

identity = product_identity(protocols=("1/1", "2/1"))


def _mode_and_pages(_on: bool) -> tuple[ReadName, ...]:
    return Read.COLOUR_MODE, Read.SEGMENTS


connection = Connection(retained_palette=True, power_refresh=_mode_and_pages)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    bulk = unit.protocol == "2/1"
    extended = unit.listed and unit.firmware.at_least("1.02.00")
    white = via.kelvin(2700 if bulk else 2200, 6500)
    lights = 14

    yield spec.layout(lights=lights)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.mode if bulk else read.brightness),
        rgb=colour,
        white=white,
    )
    yield spec.sections(7, rgb=colour, brightness=via.relative_level)
    yield spec.settings(via.gradual)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(
        extended_music if extended else MUSIC,
        via.rhythm_flag,
        sensitivity=(0, 99),
    )
    yield spec.sync(via.module, max_members=5, same_brightness=True, music_group=True)
    yield spec.design(unit.menu.palettes(FLOOR_LAMP_PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)

    yield spec.reports(
        read.mode,
        read.external_music,
        read.music(described_music if extended else every_colour_inline),
        read.sections(4, colour=read.tint, combined=bulk),
    )
