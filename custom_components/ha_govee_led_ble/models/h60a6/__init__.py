"""H60A6 Ceiling Light."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, PartStatus, Read, ReadName
from ..vocab import (
    StaticColour,
    colour_from_mode_reply,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    send_whole,
    white_or_its_reported_rgb,
)
from .effects import NATIVE, PAINT
from .spatial import SPATIAL

identity = product_identity(protocols=("1/1", "1/2", "1/3", "1/4"))


def _mode_when_on(on: bool) -> tuple[ReadName, ...]:
    return (Read.COLOUR_MODE,) if on else ()


connection = Connection(bulk_partial=True, power_refresh=_mode_when_on)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    pair = unit.protocol
    qualified = not unit.listed and unit.firmware.one_of("1.00.41") and unit.hardware.one_of("1.04.03")
    levels = pair in ("1/2", "1/3", "1/4")
    split = levels or qualified
    coloured = split or pair == "1/1"
    white = via.kelvin(2700, 6500)
    part_rgb = via.fill_sections if split else None
    part_white = white if split and pair != "1/2" else None
    one_colour = StaticColour(
        send_whole, colour_from_section_pages if split else colour_from_mode_reply, white_or_its_reported_rgb
    )
    sections = StaticColour(send_section_rgb_and_kelvin, colour_from_section_pages, white_or_its_reported_rgb)
    lights = 133

    yield spec.layout(lights=lights)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.ack),
        rgb=one_colour if pair == "1/1" else sections if coloured else None,
        white=white if coloured else None,
    )
    yield spec.part(
        "panel",
        0,
        sections=(13,) if split else (),
        power=via.part_switch,
        brightness=via.part_level if coloured else None,
        rgb=part_rgb,
        white=part_white,
    )
    yield spec.part(
        "ring", 1, sections=tuple(range(1, 13)) if split else (), power=via.part_switch, rgb=part_rgb, white=part_white
    )
    if split:
        yield spec.sections(
            13,
            rgb=sections,
            white=white if pair != "1/2" else None,
            brightness=via.set_section_levels if levels else None,
        )
    yield spec.settings(via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.design(unit.menu.native_diy(NATIVE), via.upload_then_start("a3", fixed=254))
    yield spec.design(unit.menu.native_paint, via.upload_then_start("a4", fixed=254))
    yield spec.design(unit.menu.paint(lights, PAINT), via.upload_then_start("a4", fixed=800))
    yield spec.design(unit.menu.spatial(editor=SPATIAL), via.upload_then_start)

    yield PartStatus(bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS}))
    yield spec.reports(read.mode)
    if split:
        yield spec.reports(read.sections(4, combined=levels))
    elif not coloured:
        yield one_colour  # it reports a colour that it does not let anyone choose
