"""H6093 Star Light Projector."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Clock, Connection
from ..vocab import StaticColour, or_as_tint, send_whole, whole
from . import projector, status
from .presets import PRESETS
from .projection import PROJECTION

identity = product_identity(protocols=("1/1", "1/2", "2/1"))
connection = Connection(part_poll=Clock.EVERY_POLL)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    known = unit.listed
    live = known and unit.protocol == "1/1"

    yield spec.light(power=via.power, brightness=via.percent, rgb=StaticColour(send_whole, whole, or_as_tint))
    yield spec.part("projection", status.PROJECTION, power=via.part_switch)
    yield spec.settings(
        via.device_switch("projector_pairing").using(projector.set_pairing),
        via.device_switch("pairing_prompt").using(projector.set_pairing_prompt),
        via.device_switch("quiet_start").using(projector.set_quiet_start),
    )
    if known and unit.protocol == "2/1":
        yield spec.settings(via.device_switch("dreamview_laser").using(projector.set_dreamview_laser))
    if known:
        yield spec.actions(
            via.initialise_projection(brightness=projector.FIRST_BRIGHTNESS).using(
                projector.initialise if live else projector.initialise_split
            )
        )
    if live:
        yield projector.APPEARANCE
    elif known:
        yield spec.actions(via.disconnect_speaker.using(projector.disconnect_speaker))
    yield spec.scenes(unit.menu.scenes, via.own_scene(projector.scene, speeds=projector.speeds, confirm_start=True))
    yield spec.sounds(
        volume=(0, 100),
        play=projector.playback,
        set_volume=projector.volume,
        enable=projector.enable_sound,
    )
    yield spec.design(
        unit.menu.projection(editor=PROJECTION),
        via.upload_then_start("a3", require=read.prefix_status, confirm_start=True),
    )

    yield PRESETS
    yield status.PARTS
    yield status.REPORTS
    yield spec.reports(read.mode)
