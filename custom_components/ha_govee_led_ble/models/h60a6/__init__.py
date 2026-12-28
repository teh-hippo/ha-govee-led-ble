"""H60A6 Ceiling Light."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, PartStatus, Read, ReadName
from ..vocab import (
    colour_from_mode_reply,
    white_or_its_reported_rgb,
    white_swatch_sent_with_kelvin,
)
from .calibration import RING_CALIBRATION
from .colour import PANEL, RING, brightness_reach, section_colour, white_reach
from .effects import DRAWING, LARGE_PACKET_GAP, NATIVE, PAINT
from .spatial import SPATIAL

protocols = ("1/1", "1/2", "1/3", "1/4")
name_chosen = False


def _mode_when_on(on: bool) -> tuple[ReadName, ...]:
    return (Read.COLOUR_MODE,) if on else ()


identity_reads = connect_reads()
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    bulk_partial=True,
    power_refresh=_mode_when_on,
    pacing=Pacing(identity_interval=0.0),
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    pair = unit.protocol
    levels = pair in ("1/2", "1/3", "1/4")
    whites = via.kelvin(2700, 6500)
    white = whites if pair != "1/2" else None
    part_rgb = via.fill_sections if levels else None
    part_white = white if levels else None
    one_colour = white_swatch_sent_with_kelvin(
        whites.kelvin, read=colour_from_mode_reply, agrees=white_or_its_reported_rgb
    )
    sections = section_colour(whites.kelvin, shows_whites=white is not None)
    lights = 133
    plain_scene_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(13 if levels else 1)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.ack),
        rgb=one_colour if pair == "1/1" else sections,
        white=white,
    )
    yield spec.part(
        "panel",
        0,
        sections=(PANEL,) if levels else (),
        power=via.part_switch,
        brightness=via.part_level,
        rgb=part_rgb,
        white=part_white,
    )
    yield spec.part("ring", 1, sections=RING if levels else (), power=via.part_switch, rgb=part_rgb, white=part_white)
    if levels:
        yield spec.sections(
            13,
            rgb=sections,
            white=white,
            brightness=via.set_section_levels,
            white_reach=white_reach if white else None,
            brightness_reach=brightness_reach if white else None,
        )
        yield from map(spec.actions, RING_CALIBRATION)
    yield spec.settings(via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload.with_before_write_interval(plain_scene_wait))
    yield spec.design(unit.menu.native_diy(NATIVE), via.upload_then_start("a3", fixed=254))
    yield spec.design(
        unit.menu.native_paint, via.upload_then_start("a4", fixed=254).with_before_write_interval(LARGE_PACKET_GAP)
    )
    yield spec.design(
        unit.menu.paint(lights, PAINT),
        via.upload_then_start("a4", fixed=800).with_before_write_interval(LARGE_PACKET_GAP),
    )
    yield spec.design(
        unit.menu.drawing(editor=DRAWING), via.upload_then_start("a4").with_before_write_interval(LARGE_PACKET_GAP)
    )
    yield spec.design(unit.menu.spatial(editor=SPATIAL), via.upload_then_start)

    yield PartStatus(bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS}))
    yield spec.reports(read.mode)
    if levels:
        yield spec.reports(read.sections(4, combined=True))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
