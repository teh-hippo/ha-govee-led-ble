"""H6093 Star Light Projector."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from .projection import PROJECTION

identity = product_identity(protocols=("1/1", "1/2", "2/1"))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    known = unit.listed
    live = known and unit.protocol == "1/1"

    yield spec.light(power=via.projector_power, brightness=via.percent, rgb=via.whole_colour)
    yield spec.settings(via.projector_pairing, via.pairing_prompt, via.quiet_start)
    if known and unit.protocol == "2/1":
        yield spec.settings(via.dreamview_laser)
    if known:
        yield spec.actions(via.initialise_projection(split=not live))
    if live:
        yield spec.actions(via.edit_projection)
    elif known:
        yield spec.actions(via.disconnect_projector_speaker)
    yield spec.scenes(unit.menu.scenes, via.projector_scene)
    yield spec.sounds(volume=(0, 100))
    yield spec.design(unit.menu.projection(editor=PROJECTION), via.upload_then_start("a3", require=read.prefix_status))

    yield spec.reports(read.mode, read.colour_if_present)
    if live:
        yield spec.reports(read.projection)
