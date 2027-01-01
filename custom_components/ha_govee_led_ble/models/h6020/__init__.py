"""H6020 Table Lamp 2 Pro x Sound by JBL.

Uploads use 20-byte messages. The reference can send bigger ones, which only saves time.
Not offered: choosing another sound for a scene. Each scene plays its own.
Not offered: choosing what a music group plays. Only Govee's cloud has the list, so use the Govee app.
"""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import composed_scene
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..music_replies import described_music
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..refusals import SectionLevelOnWhite, SettingWhileOff, every_section_the_same_white
from ..scenes import EVERY_SCENE_OPERATION, SceneColours
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    ACK,
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    RGB_WHITE,
    CarryOver,
    Register,
    Span,
    SwitchSpec,
    UploadTerms,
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
from .scenes import scene_sound, start_scene
from .speaker import SPEAKER
from .status import DISCONNECT_SPEAKER, FORGET_PHONE, KEPT_PALETTE, OWN_PROTOCOL, SWITCHES

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "1/2", "1/3")
name_chosen = False
identity_reads = connect_reads(versions=())
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
    bulk_connect=("device_settings", "battery", "temperature", "section_chunk"),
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


GRADUAL_CONTROL = SwitchSpec(Register.GRADUAL, visible_default=True, reported_in=Register.GRADUAL)


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30),
    start=0,
    by_type={},
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    white = via.kelvin(2700, 6500, palette_aliases=True, direct_rgb=RGB_WHITE)
    colour = white_swatch_sent_as_kelvin(
        send_section_rgb_and_kelvin, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    yield OWN_PROTOCOL
    yield spec.layout(lights=250)
    yield spec.colour_pieces(6)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_together(15), smooth_change=True, switches=via.switch_each((0, 1))),
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
        combined_power_is_on=read.not_zero,
    )
    yield spec.part("top", 0, title="light_body", power=via.part_switch)
    yield spec.part("base", 1, title="base", power=via.part_switch)
    yield individual_switches(
        wakes_alone=True,
        remembers_appearance=False,
        confirm=ACK,
    )
    yield SectionLevelOnWhite(
        "Segment brightness can't be changed while the whole lamp shows one white.", every_section_the_same_white
    )
    yield SettingWhileOff(
        "Turn on the Bluetooth speaker first.", frozenset({"speaker_pairing", "shield_mode"}), needs="bluetooth_speaker"
    )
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
    if unit.firmware.at_least("1.00.25"):
        yield spec.actions(DISCONNECT_SPEAKER)
    yield spec.actions(FORGET_PHONE)
    yield spec.sections(
        6,
        rgb=colour,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )
    yield spec.settings(
        via.gradual(
            GRADUAL_CONTROL,
            is_on=read.exactly_one,
            recover=True,
            required=True,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        )
    )
    if unit.protocol == "1/3":
        yield spec.settings(SWITCHES["touch_key"])
    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=EVERY_SCENE_OPERATION,
            scene_formats=frozenset({0, 1}),
            palette_colours=None,
            compose=composed_scene,
            confirm_start=False,
            upload_reply="status",
            before_write_interval=wait,
        ).with_recolouring(SCENE_COLOURS),
        confirm=read.mode,
        speed_names=(),
        start=start_scene,
        edited_start=None,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        MUSIC if unit.firmware.at_least("1.00.25") else MUSIC_BELOW_1_00_25,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        start_mode="ripple",
        start=None,
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        ),
    )
    yield spec.sync(
        via.music_group,
        max_members=10,
        member_brightness_bounds=(1, 100),
        saturation_bounds=None,
        softness_bounds=None,
        is_on=read.exactly_one,
        announced_is_on=read.exactly_one,
        same_brightness_is_on=read.exactly_one,
        confirm=ACK,
    )
    yield spec.design(
        unit.menu.drawing(editor=DRAWING),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=LARGE_PACKET_GAP,
        ).sent_as("a4"),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.spatial(NATIVE, editor=MOTION),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ).sent_as("a3"),
        confirm=read.mode,
    )

    yield spec.paged_presets(limit=9, scene_sound=scene_sound, upload=UploadTerms("status", before_write_interval=0.0))
    yield spec.reports(
        read.mode,
        read.sections(
            3,
            colour=KEPT_PALETTE,
            colour_only=False,
        ),
        read.section_level_zero_shows(100),
        read.external_music,
    )
    yield spec.reports(
        read.on_connect(),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
