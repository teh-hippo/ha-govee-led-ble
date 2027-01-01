"""H6093 Star Light Projector.

Not offered: choosing another sound for a scene. Each scene plays its own.
"""

from collections.abc import Iterator
from dataclasses import replace

from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Clock, Connection, Pacing, Read
from ..vocab import ConnectRead, PolledRead
from . import projector, status
from .presets import PRESETS
from .projection import PROJECTION
from .scenes import scene_route, start_scene
from .sounds import SOUNDS

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "1/2", "2/1")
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
    live = unit.protocol == "1/1"
    scene_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0

    yield spec.colour_pieces(1)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        confirm_rgb=None,
        confirm_white=None,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
    )
    yield spec.part("projection", status.PROJECTION, title="projection", power=via.part_switch)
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
        scene_route(scene_wait),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"),),
        start=start_scene,
        edited_start=None,
    )
    yield spec.settings(*SOUNDS)
    yield spec.design(
        unit.menu.projection(editor=PROJECTION),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="prefix_status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=True,
            before_write_interval=0.0,
        ).sent_as("a3"),
        confirm=read.mode,
    )

    yield PRESETS
    # An appearance the lamp does not remember is read after the parts.
    appearance = (ConnectRead(Read.APPEARANCE, optional=True, unless_known=False),) if live else ()
    yield replace(status.PARTS, connect=(*status.PARTS.connect, *appearance))
    yield status.REPORTS
    yield spec.reports(read.mode)
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE),
        read.polled(
            every_poll=(Read.POWER,),
            state=(Read.BRIGHTNESS, Read.COLOUR_MODE),
            segments=(),
            then=(PolledRead(Read.PARTS, Clock.EVERY_POLL),),
        ),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
