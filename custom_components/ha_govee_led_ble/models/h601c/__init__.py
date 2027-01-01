"""H601C Recessed Downlight."""

from collections.abc import Iterator

from ...protocol.writers.recolour import PALETTE_SCENE
from ..catalogue import SceneType
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..scenes import RGB_SCENE_OPERATIONS, SceneColours
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    NO_COLOUR,
    RGB_WHITE,
    colour_from_mode_reply_not_mode_0b,
    exactly,
    white_swatch_sent_with_kelvin,
)
from .commands import light_end
from .effects import PALETTE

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
    after_connect=(light_end(),),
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


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30),
    start=0,
    by_type={SceneType.PALETTE: PALETTE_SCENE},
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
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
        rgb=white_swatch_sent_with_kelvin(
            white.kelvin, read=colour_from_mode_reply_not_mode_0b, agrees=exactly, white_rgb_in_both_fields=False
        ),
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
    )

    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=RGB_SCENE_OPERATIONS,
            scene_formats=frozenset(),
            palette_colours=(1, 7),
            compose=None,
            confirm_start=False,
            upload_reply="status",
            before_write_interval=wait,
        ).with_recolouring(SCENE_COLOURS),
        confirm=read.mode,
        speed_names=(),
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ),
        confirm=read.mode,
    )

    yield spec.reports(read.mode, read.power, read.brightness, read.static_mode, read.scene, read.external_music)
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=()),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
