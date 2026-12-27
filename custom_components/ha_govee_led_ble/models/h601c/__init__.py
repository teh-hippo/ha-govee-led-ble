"""H601C Recessed Downlight."""

from collections.abc import Iterator

from ...protocol.frame import child, schema_root, serialize_frame
from ..identity import Advertised, Decision, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Read
from ..vocab import (
    colour_from_mode_reply_not_mode_0b,
    exactly,
    white_swatch_sent_with_kelvin,
)
from .effects import PALETTE

protocols = ("1/1", "2/1")
name_chosen = False


def _light_end() -> bytes:
    wire = schema_root("h601c")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp.light_end
    root.body.body = body = child(wire.LightEndCmd, root.body)
    body.value, body.padding = 1, [0] * 16
    return serialize_frame(root)


connection = Connection(section_pages_report_static_appearance_in_any_mode=False, after_connect=(_light_end(),))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500)
    yield spec.light(
        power=via.power,
        brightness=via.percent,
        rgb=white_swatch_sent_with_kelvin(white.kelvin, read=colour_from_mode_reply_not_mode_0b, agrees=exactly),
        white=white,
        confirm_rgb=Read.COLOUR_MODE,
        confirm_white=Read.COLOUR_MODE,
    )

    yield spec.scenes(unit.menu.scenes, via.select_or_upload_palette.with_before_write_interval(wait))
    upload = via.upload_then_start.with_before_write_interval(wait)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), upload)

    yield spec.reports(read.power, read.brightness, read.static_mode, read.scene, read.external_music)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
