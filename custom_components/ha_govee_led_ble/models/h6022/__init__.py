"""H6022 table lamp with a 12 by 11 drawing grid."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import colour_from_mode_reply, white_or_its_reported_rgb, white_swatch_sent_with_kelvin
from .breathing import BREATHING
from .drawing import DRAWING
from .effects import PALETTE
from .music import MUSIC
from .presets import PRESETS
from .scenes import SCENES

protocols = ("1/1", "2/1", "2/2")
name_chosen = False
identity_reads = connect_reads()
connection = Connection(section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500, direct_rgb=(0, 0, 0))

    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent,
        rgb=white_swatch_sent_with_kelvin(white.kelvin, read=colour_from_mode_reply, agrees=white_or_its_reported_rgb),
        white=white,
    )
    yield spec.settings(via.gradual)

    yield spec.scenes(unit.menu.scenes, SCENES.with_before_write_interval(wait))
    yield spec.music(MUSIC, sensitivity=(0, 99))
    yield spec.design(
        unit.menu.drawing(editor=DRAWING),
        via.upload_then_start("a3", require=read.prefix_status),
    )
    yield spec.design(unit.menu.palettes(PALETTE), via.upload_then_start)

    yield PRESETS
    for action in BREATHING:
        yield spec.actions(action)
    yield spec.reports(read.mode)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
