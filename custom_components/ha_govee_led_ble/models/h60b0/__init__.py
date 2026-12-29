"""H60B0 top, side and independent white light."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Menu, Operations, Reports, Specification, Unit
from ..status import Clock, Connection, Pacing, Read
from ..vocab import (
    RGB_WHITE,
    Span,
    colour_from_section_pages,
    send_whole,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .effects import SCENES, SECTION_FADES, SOURCE_FADES
from .music import MUSIC
from .presets import PRESETS
from .sources import OWN_PROTOCOL, PARTS, PARTS_WITH_EXCHANGE, shown_sections

DIY_SLOTS = (1, 240)

protocols = ("1/1", "1/2", "1/3")
name_chosen = False
identity_reads = connect_reads(versions=())
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    bulk_connect=(Read.POWER_ON_BEHAVIOUR, Read.SEGMENTS, "source_parts", "source_mode"),
    part_poll=Clock.STATE,
    pacing=Pacing(identity_interval=0.0),
    bulk_partial=False,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    yield spec.reports(read.mode_by_plain_query)
    yield OWN_PROTOCOL
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_whole, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    # The reference's top light page fills every piece with any colour and its side page colours only the chosen pieces.
    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=Read.SEGMENTS,
        confirm_white=Read.SEGMENTS,
    )
    yield spec.parts(top=(9,), side=tuple(range(1, 9))).controls(
        power=via.part_switch(top=1, side=2), rgb=via.fill_sections, white=white, brightness=via.set_section_levels
    )
    yield spec.part(
        "bottom",
        3,
        power=via.part_switch,
        brightness=via.set_section_levels,
        white=white,
        level_setting="white_level",
        white_setting="white_kelvin",
    )
    yield spec.sections(
        9,
        rgb=colour,
        white=white,
        brightness=via.set_section_levels,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    yield spec.settings(via.power_return("previous", "on", "off", readable=True))

    yield spec.scenes(
        unit.menu.scenes,
        SCENES.with_before_write_interval(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.music(
        MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="stippling",
    )
    yield spec.sync(via.music_group, max_members=5, same_brightness=True)
    if unit.protocol == "1/3":
        yield spec.design(
            Menu("section_fade", editor=SECTION_FADES), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
        )
    else:
        yield spec.design(
            Menu("source_fade", editor=SOURCE_FADES), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
        )
    yield PARTS_WITH_EXCHANGE if unit.protocol == "1/1" else PARTS
    yield PRESETS
    yield spec.reports(read.sections(4, shown=shown_sections, colour_only=False, combined=False, colour=None))


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
