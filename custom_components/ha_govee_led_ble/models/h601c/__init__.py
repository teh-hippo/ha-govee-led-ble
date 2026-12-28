"""H601C Recessed Downlight."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection
from ..vocab import (
    colour_from_mode_reply_not_mode_0b,
    exactly,
    white_swatch_sent_with_kelvin,
)
from .commands import light_end
from .effects import PALETTE

protocols = ("1/1", "2/1")
name_chosen = False
identity_reads = connect_reads(optional=("wifi_firmware", "wifi_hardware"))

connection = Connection(section_pages_report_static_appearance_in_any_mode=False, after_connect=(light_end(),))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500)
    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent,
        rgb=white_swatch_sent_with_kelvin(white.kelvin, read=colour_from_mode_reply_not_mode_0b, agrees=exactly),
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )

    yield spec.scenes(unit.menu.scenes, via.select_or_upload_palette.with_before_write_interval(wait))
    upload = via.upload_then_start.with_before_write_interval(wait)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), upload)

    yield spec.reports(read.power, read.brightness, read.static_mode, read.scene, read.external_music)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
