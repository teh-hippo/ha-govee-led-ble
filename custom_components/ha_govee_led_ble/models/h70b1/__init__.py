"""H70B1 RGBIC Curtain Lights.

Not offered: joining several curtains. Only Govee's cloud knows which are joined, so use the Govee app.
Not offered: built-in GIFs. We don't distribute them, so upload your own.
"""

from collections.abc import Iterator

from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..music_replies import described_music
from ..product import Declaration, Menu, Operations, Reports, Specification, Unit
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    RGB_WHITE,
    CarryOver,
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

hardware = as_reported
protocols = ("1/1", "2/1")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
    pacing=Pacing(
        identity_interval=0.0,
        reply=6.0,
        read=6.0,
        poll=2.0,
        state_poll=15.0,
        segment_poll=60.0,
        handshake=6.0,
    ),
    power_refresh=REREAD_EVERYTHING,
    sections_to_read=EVERY_SECTION,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)

    yield spec.layout(lights=520)
    yield spec.colour_pieces(1)
    yield spec.put_back(
        via.black_goes_back_as(
            NO_COLOUR,
            via.ordinary_look(levels=None, smooth_change=False, switches=via.no_switches),
        ),
        gap=0.015,
    )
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
        confirm_power=read.power,
        power_is_on=read.not_zero,
    )
    yield spec.settings(CURTAIN_DIRECTION)

    yield spec.scenes(
        unit.menu.scenes,
        SCENES,
        confirm=read.mode,
        speed_names=(),
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        EXTENDED_MUSIC if unit.firmware.at_least("1.00.23") else MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        start_mode="meteor_shower",
        start=None,
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        ),
    )
    yield spec.design(
        unit.menu.drawing(editor=DRAWING),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="prefix_status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ).sent_as("a3"),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=False),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="prefix_status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ).sent_as("a3"),
        confirm=read.mode,
    )
    yield spec.design(
        Menu("gif", editor=GIF),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ).sent_as("a3 batched"),
        confirm=read.mode,
    )

    yield spec.reports(read.mode)
    yield spec.reports(
        read.on_connect(Read.BRIGHTNESS, Read.POWER, Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=()),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
