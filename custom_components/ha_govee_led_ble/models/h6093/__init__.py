"""H6093 Star Light Projector."""

from collections.abc import Iterator

from ..identity import Advertised, Decision, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Clock, Connection
from ..vocab import StaticColour, colour_from_mode_reply, send_whole, white_or_its_reported_rgb
from . import projector, status
from .presets import PRESETS
from .projection import PROJECTION
from .sounds import SOUNDS

protocols = ("1/1", "1/2", "2/1")
name_chosen = False
connection = Connection(section_pages_report_static_appearance_in_any_mode=False, part_poll=Clock.EVERY_POLL)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    live = unit.protocol == "1/1"

    yield spec.light(
        power=via.power,
        brightness=via.percent,
        rgb=StaticColour(send_whole, colour_from_mode_reply, white_or_its_reported_rgb),
    )
    yield spec.part("projection", status.PROJECTION, power=via.part_switch)
    yield spec.settings(
        projector.SWITCHES["projector_pairing"],
        projector.SWITCHES["pairing_prompt"],
        projector.SWITCHES["quiet_start"],
    )
    if unit.protocol == "2/1":
        yield spec.settings(projector.SWITCHES["dreamview_laser"])
    yield spec.actions(projector.INITIALISE if live else projector.INITIALISE_SPLIT)
    yield projector.APPEARANCE if live else projector.APPEARANCE_SPLIT
    if not live:
        yield spec.actions(projector.DISCONNECT_SPEAKER)
    yield spec.scenes(unit.menu.scenes, projector.SCENES)
    yield spec.settings(*SOUNDS)
    yield spec.design(
        unit.menu.projection(editor=PROJECTION),
        via.upload_then_start("a3", require=read.prefix_status, confirm_start=True),
    )

    yield PRESETS
    yield status.PARTS
    yield status.REPORTS
    yield spec.reports(read.mode)


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
