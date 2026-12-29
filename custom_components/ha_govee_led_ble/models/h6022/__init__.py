"""H6022 table lamp with a 12 by 11 drawing grid."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import Span, colour_from_mode_reply, white_or_its_reported_rgb, white_swatch_sent_with_kelvin
from .breathing import BREATHING
from .drawing import DRAWING
from .effects import PALETTE
from .music import MUSIC
from .presets import PRESETS
from .scenes import SCENES

DIY_SLOTS = (1, 240)

protocols = ("1/1", "2/1", "2/2")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500, direct_rgb=(0, 0, 0), palette_aliases=False)

    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=white_swatch_sent_with_kelvin(
            white.kelvin, read=colour_from_mode_reply, agrees=white_or_its_reported_rgb, white_rgb_in_both_fields=False
        ),
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.settings(via.gradual(recover=True))

    yield spec.scenes(
        unit.menu.scenes,
        SCENES.with_before_write_interval(wait),
        confirm=read.mode,
        speed_names=(),
    )
    yield spec.music(
        MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.design(
        unit.menu.drawing(editor=DRAWING),
        via.upload_then_start("a3", require=read.prefix_status, slots=DIY_SLOTS),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=False), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )

    yield PRESETS
    for action in BREATHING:
        yield spec.actions(action)
    yield spec.reports(read.mode)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
