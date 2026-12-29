"""H70B1 RGBIC Curtain Lights."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Menu, Operations, Reports, Specification, Unit
from ..status import Connection, ConnectRead, Pacing, Read
from ..vocab import (
    RGB_WHITE,
    Span,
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

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)

    yield spec.layout(lights=520)
    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=white_swatch_sent_as_kelvin(
            send_whole_preview_in_direct,
            white.kelvin,
            read=colour_from_mode_reply,
            agrees=white_or_its_reported_rgb,
        ),
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.settings(CURTAIN_DIRECTION)

    yield spec.scenes(
        unit.menu.scenes,
        SCENES,
        confirm=read.mode,
        speed_names=(),
    )
    yield spec.music(
        EXTENDED_MUSIC if unit.firmware.at_least("1.00.23") else MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="meteor_shower",
    )
    yield spec.design(
        unit.menu.drawing(editor=DRAWING), via.upload_then_start("a3", slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=False), via.upload_then_start("a3", slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(Menu("gif", editor=GIF), via.upload_then_start("a3 batched", slots=DIY_SLOTS), confirm=read.mode)

    on_connect = read.on_connect(
        ConnectRead(Read.BRIGHTNESS, optional=False, unless_known=False),
        ConnectRead(Read.POWER, optional=False, unless_known=False),
        ConnectRead(Read.COLOUR_MODE, optional=False, unless_known=False),
    )
    yield spec.reports(read.mode, on_connect)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
