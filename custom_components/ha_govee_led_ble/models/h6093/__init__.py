"""H6093 Star Light Projector."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Clock, Connection, Pacing
from . import projector, status
from .presets import PRESETS
from .projection import PROJECTION
from .scenes import SCENES
from .sounds import SOUNDS

DIY_SLOTS = (1, 240)

protocols = ("1/1", "1/2", "2/1")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    part_poll=Clock.EVERY_POLL,
    pacing=Pacing(identity_interval=0.0),
    bulk_partial=False,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    live = unit.protocol == "1/1"
    scene_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0

    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power, brightness=via.percent(confirm=read.brightness), confirm_rgb=None, confirm_white=None
    )
    yield spec.part("projection", status.PROJECTION, power=via.part_switch)
    yield spec.settings(
        projector.SWITCHES["projector_pairing"],
        projector.SWITCHES["pairing_prompt"],
        projector.SWITCHES["quiet_start"],
    )
    if unit.protocol == "2/1":
        yield spec.settings(projector.SWITCHES["dreamview_laser"])
    yield projector.APPEARANCE if live else projector.APPEARANCE_SPLIT
    if not live:
        yield spec.actions(projector.DISCONNECT_SPEAKER)
    yield spec.scenes(
        unit.menu.scenes,
        SCENES.with_before_write_interval(scene_wait),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"),),
    )
    yield spec.settings(*SOUNDS)
    yield spec.design(
        unit.menu.projection(editor=PROJECTION),
        via.upload_then_start("a3", require=read.prefix_status, confirm_start=True, slots=DIY_SLOTS),
        confirm=read.mode,
    )

    yield PRESETS
    yield status.PARTS
    yield status.REPORTS
    yield spec.reports(read.mode)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
