"""H60A6 Ceiling Light."""

from collections.abc import Iterator

from ...protocol.converters import Rgb
from ..identity import Advertised, Decision, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, PartStatus, Read, ReadName
from ..vocab import (
    NO_COLOUR,
    StaticColour,
    colour_from_mode_reply,
    colour_from_section_pages,
    send_section_rgb_and_kelvin,
    send_whole,
    white_or_its_reported_rgb,
)
from .calibration import RING_CALIBRATION
from .effects import DRAWING, NATIVE, PAINT
from .spatial import SPATIAL

protocols = ("1/1", "1/2", "1/3", "1/4")
name_chosen = False
_EVERY_SECTION = (1 << 13) - 1


def _mode_when_on(on: bool) -> tuple[ReadName, ...]:
    return (Read.COLOUR_MODE,) if on else ()


connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, bulk_partial=True, power_refresh=_mode_when_on
)


def _sections_or_part(direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    """The app offers no colour only for chosen sections, never for the whole lamp."""
    if direct == NO_COLOUR and mask == _EVERY_SECTION:
        raise ValueError("H60A6 takes no colour only on chosen sections, not the whole lamp")
    return send_section_rgb_and_kelvin(direct, kelvin, preview, mask)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    pair = unit.protocol
    levels = pair in ("1/2", "1/3", "1/4")
    white = via.kelvin(2700, 6500) if pair != "1/2" else None
    part_rgb = via.fill_sections if levels else None
    part_white = white if levels else None
    one_colour = StaticColour(
        send_whole, colour_from_section_pages if levels else colour_from_mode_reply, white_or_its_reported_rgb
    )
    sections = StaticColour(_sections_or_part, colour_from_section_pages, white_or_its_reported_rgb)
    lights = 133

    yield spec.layout(lights=lights)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.ack),
        rgb=one_colour if pair == "1/1" else sections,
        white=white,
    )
    yield spec.part(
        "panel",
        0,
        sections=(13,) if levels else (),
        power=via.part_switch,
        brightness=via.part_level,
        rgb=part_rgb,
        white=part_white,
    )
    yield spec.part(
        "ring", 1, sections=tuple(range(1, 13)) if levels else (), power=via.part_switch, rgb=part_rgb, white=part_white
    )
    if levels:
        yield spec.sections(
            13,
            rgb=sections,
            white=white,
            brightness=via.set_section_levels,
        )
        yield from map(spec.actions, RING_CALIBRATION)
    yield spec.settings(via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.design(unit.menu.native_diy(NATIVE), via.upload_then_start("a3", fixed=254))
    yield spec.design(unit.menu.native_paint, via.upload_then_start("a4", fixed=254))
    yield spec.design(unit.menu.paint(lights, PAINT), via.upload_then_start("a4", fixed=800))
    yield spec.design(unit.menu.drawing(editor=DRAWING), via.upload_then_start("a4"))
    yield spec.design(unit.menu.spatial(editor=SPATIAL), via.upload_then_start)

    yield PartStatus(bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS}))
    yield spec.reports(read.mode)
    if levels:
        yield spec.reports(read.sections(4, combined=True))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
