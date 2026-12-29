"""H70B1 RGBIC Curtain Lights."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Menu, Operations, Reports, Specification, Unit
from ..status import Connection, ConnectRead, Pacing, Read
from ..vocab import (
    colour_from_mode_reply,
    send_whole_preview_in_direct,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .direction import CURTAIN_DIRECTION
from .drawing import DRAWING
from .effects import PALETTE
from .gif import GIF
from .music import EXTENDED_MUSIC, MUSIC
from .scenes import SCENES

protocols = ("1/1", "2/1")
name_chosen = False
identity_reads = connect_reads()
connection = Connection(section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2000, 9000)

    yield spec.layout(lights=520)
    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent,
        rgb=white_swatch_sent_as_kelvin(
            send_whole_preview_in_direct,
            white.kelvin,
            read=colour_from_mode_reply,
            agrees=white_or_its_reported_rgb,
        ),
        white=white,
    )
    yield spec.settings(CURTAIN_DIRECTION)

    yield spec.scenes(unit.menu.scenes, SCENES)
    yield spec.music(
        EXTENDED_MUSIC if unit.firmware.at_least("1.00.23") else MUSIC,
        sensitivity=(0, 99),
    )
    yield spec.design(
        unit.menu.drawing(editor=DRAWING),
        via.upload_then_start("a3"),
    )
    yield spec.design(unit.menu.palettes(PALETTE), via.upload_then_start("a3"))
    yield spec.design(Menu("gif", editor=GIF), via.upload_then_start("a3 batched"))

    on_connect = read.on_connect(ConnectRead(Read.BRIGHTNESS), ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE))
    yield spec.reports(read.mode, on_connect)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
