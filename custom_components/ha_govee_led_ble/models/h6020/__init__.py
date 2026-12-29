"""H6020 Table Lamp 2 Pro x Sound by JBL."""

from collections.abc import Iterator

from ...models.status import Read
from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    RGB_WHITE,
    Span,
    colour_from_section_pages,
    individual_switches,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .drawing import DRAWING
from .effects import LARGE_PACKET_GAP, NATIVE
from .motion import MOTION
from .music import MUSIC, MUSIC_BELOW_1_00_25
from .speaker import SPEAKER
from .status import DISCONNECT_SPEAKER, FORGET_PHONE, KEPT_PALETTE, OWN_PROTOCOL, SWITCHES

DIY_SLOTS = (1, 240)

protocols = ("1/1", "1/2", "1/3")
name_chosen = False
identity_reads = connect_reads(versions=())
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    bulk_connect=("device_settings", "battery", "temperature", "section_chunk"),
    pacing=Pacing(identity_interval=0.0),
    bulk_partial=False,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500, palette_aliases=True, direct_rgb=RGB_WHITE)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield OWN_PROTOCOL
    yield spec.layout(lights=250)
    yield spec.colour_pieces(6)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.part("top", 0, power=via.part_switch)
    yield spec.part("base", 1, power=via.part_switch)
    yield individual_switches(remembers_appearance=False, lowest_section_level=0)
    yield spec.settings(
        SWITCHES["bluetooth_speaker"],
        SWITCHES["speaker_pairing"],
        SWITCHES["pairing_sound"],
        SWITCHES["pairing_effect"],
        SWITCHES["silent_power_up"],
        SWITCHES["energy_saving"],
    )
    if unit.firmware.at_least("1.00.25"):
        yield spec.settings(SWITCHES["indicator_light"])
    if unit.firmware.at_least("1.00.39"):
        yield spec.settings(SWITCHES["touch_wake"])
    if (
        unit.wifi_firmware.at_least("1.02.21")
        and unit.wifi_hardware.at_least("1.05.04")
        and unit.firmware.at_least("1.00.36")
        and unit.hardware.at_least("3.06.02")
    ):
        yield spec.settings(SWITCHES["shield_mode"])
    yield spec.settings(*SPEAKER)
    yield spec.actions(DISCONNECT_SPEAKER)
    yield spec.actions(FORGET_PHONE)
    yield spec.sections(
        6, rgb=colour, brightness=via.set_section_levels, confirm=Read.SEGMENTS, confirm_brightness=Read.SEGMENTS
    )
    yield spec.settings(via.gradual(recover=True))
    if unit.protocol == "1/3":
        yield spec.settings(SWITCHES["touch_key"])
    yield spec.scenes(
        unit.menu.scenes,
        via.select_or_upload.with_before_write_interval(wait),
        confirm=read.mode,
        speed_names=(),
    )
    yield spec.music(
        MUSIC if unit.firmware.at_least("1.00.25") else MUSIC_BELOW_1_00_25,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="ripple",
    )
    yield spec.sync(via.music_group, max_members=10, same_brightness=True)
    yield spec.design(
        unit.menu.drawing(editor=DRAWING),
        via.upload_then_start("a4", slots=DIY_SLOTS).with_before_write_interval(LARGE_PACKET_GAP),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.spatial(NATIVE, editor=MOTION), via.upload_then_start("a3", slots=DIY_SLOTS), confirm=read.mode
    )

    yield spec.paged_presets(limit=9)
    yield spec.reports(
        read.mode, read.sections(3, colour=KEPT_PALETTE, colour_only=False, combined=False), read.external_music
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
