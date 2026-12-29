"""H601C Recessed Downlight."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    RGB_WHITE,
    colour_from_mode_reply_not_mode_0b,
    exactly,
    white_swatch_sent_with_kelvin,
)
from .commands import light_end
from .effects import PALETTE

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1")
name_chosen = False

identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    after_connect=(light_end(),),
    pacing=Pacing(identity_interval=0.0),
    bulk_partial=False,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=white_swatch_sent_with_kelvin(
            white.kelvin, read=colour_from_mode_reply_not_mode_0b, agrees=exactly, white_rgb_in_both_fields=False
        ),
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )

    yield spec.scenes(
        unit.menu.scenes,
        via.select_or_upload_palette.with_before_write_interval(wait),
        confirm=read.mode,
        speed_names=(),
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )

    yield spec.reports(read.power, read.brightness, read.static_mode, read.scene, read.external_music)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
