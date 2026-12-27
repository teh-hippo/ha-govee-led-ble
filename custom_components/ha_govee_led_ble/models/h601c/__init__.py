"""H601C Recessed Downlight."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing, Read
from ..vocab import (
    WHOLE_LIGHT_PALETTE,
    colour_from_mode_reply_not_mode_0b,
    exactly,
    white_swatch_sent_with_kelvin,
)

protocols = ("1/1", "2/1")
name_chosen = False
connection = Connection(pacing=Pacing(byte_index_upload_interval=0.13))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2700, 6500)
    yield spec.light(
        power=via.power,
        brightness=via.percent,
        rgb=white_swatch_sent_with_kelvin(white.kelvin, read=colour_from_mode_reply_not_mode_0b, agrees=exactly),
        white=white,
        confirm_rgb=Read.COLOUR_MODE,
        confirm_white=Read.COLOUR_MODE,
    )

    yield spec.scenes(unit.menu.scenes, via.select_or_upload_palette)
    yield spec.design(unit.menu.palettes(WHOLE_LIGHT_PALETTE, combined=True), via.upload_then_start)

    yield spec.reports(read.power, read.brightness, read.static_mode, read.scene, read.external_music)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
