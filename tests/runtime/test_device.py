"""Runtime behaviour against a synthetic segmented lamp at the BLE boundary."""

import asyncio
import logging
import sys
from contextvars import Context
from dataclasses import replace
from functools import partial
from itertools import batched, pairwise
from time import monotonic
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from bleak.exc import BleakCharacteristicNotFoundError, BleakDBusError, BleakError, BleakGATTProtocolError

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.catalogue import Scene as CatalogueScene
from custom_components.ha_govee_led_ble.models.catalogue import SceneType
from custom_components.ha_govee_led_ble.models.geometry import capped_or_normal
from custom_components.ha_govee_led_ble.models.identity import connect_reads
from custom_components.ha_govee_led_ble.models.lamp_presets import PresetEdit
from custom_components.ha_govee_led_ble.models.layered_presets import LayerCounts
from custom_components.ha_govee_led_ble.models.music import NO_EFFECT, CarryOver, Span
from custom_components.ha_govee_led_ble.models.music_replies import described_music
from custom_components.ha_govee_led_ble.models.product import Music as MusicDeclaration
from custom_components.ha_govee_led_ble.models.product import Observations, Sections, Video, as_picked
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.scenes import EVERY_SCENE_OPERATION, SceneOffer
from custom_components.ha_govee_led_ble.models.static_colour import send_section_rgb_and_kelvin, white_by_bar
from custom_components.ha_govee_led_ble.models.status import NO_PART_STATUS, READ_BY_NAME, exactly_one
from custom_components.ha_govee_led_ble.models.vocab import (
    RED,
    ConnectRead,
    Music,
    QuantitySelection,
    Read,
    Register,
    VideoSetting,
)
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from custom_components.ha_govee_led_ble.protocol.transport import (
    BULK_PREFIX,
    BYTE_INDEX_UPLOAD_PREFIX,
    COMMAND_PREFIX,
    COUNTED_UPLOAD_PREFIX,
    ENCRYPTION_UUID,
    QUERY_PREFIX,
    fragment_byte_indexed,
    uploads,
)
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import composed_scene
from custom_components.ha_govee_led_ble.runtime.commands import MAX_CONSECUTIVE_MISSES, RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.identity import IdentityChangedError, IdentityUnresolvedError
from custom_components.ha_govee_led_ble.runtime.intents import (
    BlackBorder,
    Brightness,
    Colour,
    MusicIntent,
    PaletteDiy,
    PartPower,
    Power,
    Query,
    RunAction,
    Scene,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    SetLightCount,
    SetRegister,
    VideoIntent,
    WhiteBalance,
    complete,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from custom_components.ha_govee_led_ble.runtime.trace import Trace
from tests.fake_lamp import (
    ADDRESS,
    WRITE_UUID,
    Domain,
    FakeClient,
    Lamp,
    Speaks,
    advertisement,
    frame,
    heard,
    lamp_for,
)
from tests.identified import answered_within, resolve_for
from tests.lamps import BORDER_VIDEO, DIRECT_VIDEO, HRGBIC, HVIDEO, PARTS
from tests.lamps.colour import SECTIONED
from tests.lamps.connection import PACING
from tests.lamps.layered import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE, twinkles
from tests.lamps.music import strip_music
from tests.lamps.settings import CURRENT_LIMIT, LIGHT_COUNT
from tests.lamps.speeds import SPEED_NAMES
from tests.models.test_preset_list import NO_SCENE_PRESETS, OVER_LIMIT_PRESETS, WHITE_ONLY_PRESETS
from tests.runtime.products import paced, pair


def _strip(unit, spec, via, read):
    yield from HRGBIC.describe(unit, spec, via, read)
    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=EVERY_SCENE_OPERATION,
            scene_formats=frozenset({0, 1}),
            compose=composed_scene,
            palette_colours=(1, 8),
            confirm_start=False,
            upload_reply="status",
            before_write_interval=0.0,
        ),
        confirm=read.mode,
        speed_names=SPEED_NAMES,
        start=via.scene_selector,
        edited_start=None,
    )


MODEL = replace(HRGBIC, describe=_strip)
PAIRED_MUSIC = pair(music_only=True)
LAMP_SKU = MODEL.sku
UPLOAD_ANSWERED = 0.5
FAST = answered_within(
    paced(MODEL, replace(PACING, reply=0.05, read=0.1, state_poll=0, segment_poll=0)), UPLOAD_ANSWERED
)  # every poll reads all
SLOW = paced(MODEL, replace(PACING, reply=0.05, read=0.1))


def _combined(unit, spec, via, read, *, mask=True, kelvin=False):
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    bars = spec.parts(panel=tuple(range(1, 6)), ring=tuple(range(6, 11)))
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_by_bar(send_section_rgb_and_kelvin, bars.members, swatches=None) if kelvin else SECTIONED
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=exactly_one,
    )
    yield spec.brush(RED)
    yield spec.sections(
        10,
        rgb=colour,
        white=white,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=(0, 0, 0),
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
    )
    for name, index in (("panel", 0), ("ring", 4)):
        yield spec.part(
            name,
            index,
            title="main_light" if name == "panel" else "back_light",
            sections=bars.members[name],
            power=via.bar_switch if mask else via.part_switch,
            brightness=via.set_section_levels,
            rgb=via.fill_sections,
            white=white,
        )
    yield replace(NO_PART_STATUS, query=READ_BY_NAME, confirm=Read.PARTS)
    yield spec.actions(
        via.swap_bars(then=(Read.COLOUR_MODE, Read.SEGMENTS), rearranges=True, button=False, confirm_start=False)
    )
    yield spec.reports(read.mode, read.switch_mask, read.sections(3, colour_only=False, colour=None))
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.PARTS, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


COMBINED_PARTS = paced(replace(PARTS, describe=_combined), replace(PACING, reply=0.02, read=0.02))


COMBINED_LAMP = pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(COMBINED_PARTS), "ihoment_HPART_EEFF", b"1.00.00", b"1.00.00", "segments", 3)],
    indirect=True,
)


def _counted(unit, spec, via, read, *, fixed=False, capacity=20):
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    if fixed:
        nominal = 50 if unit.firmware.at_least("1.00.00") else 30
        lights = read.installed_lights(nominal=nominal, physical_limit=nominal, odd_count=capped_or_normal)
        yield spec.reports(read.music(described_music))
        yield spec.music(
            strip_music,
            via.music,
            sensitivity=Span(0, 99, 99),
            confirm=read.mode,
            carry=CarryOver(
                sensitivity=False,
                style=NO_EFFECT,
                colour_mode=NO_EFFECT,
                colour=NO_EFFECT,
                colour_under_automatic=False,
            ),
            start_mode="energetic",
            upload_reply="status",
            before_write_interval=0.0,
        )
        yield spec.layer_limits(
            effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
            scenes=LayerCounts(layers=5, colours=6, brightness_patterns=3),
            fewest_colours=1,
            blank=BLANK_LAYER,
            fill_patterns=FILL_PATTERNS,
            editor_lights=15,
            brightness_orders=(
                "Brightest to Darkest",
                "Brightest, Darkest, Brightest",
                "Darkest to Brightest",
                "Darkest, Brightest, Darkest",
            ),
            movement_directions=("Forward", "Forward and Back", "Backward", "Back and Forward"),
            brightness_types=("Unified", "Gradient"),
            distributions=(
                ("Unified", ()),
                ("By IC", ("Forward", "Backward")),
                ("By Segment", ("Forward", "Backward")),
                ("By Segment with Gradient", ("Forward", "Backward")),
            ),
            move_distance=MOVE_DISTANCE,
        )
        yield spec.design(
            unit.menu.layers(twinkles),
            via.upload_then_start_as_scene(
                default=402,
                upload_reply="status",
                write_start=via.diy_selector,
                numbered=False,
                confirm_start=False,
                before_write_interval=0.0,
                authored_before_write_interval=0.0,
            ),
            confirm=read.mode,
        )
    else:
        installation = via.locate_last_light(
            1,
            capacity,
            nominal=capacity,
            physical_limit=capacity,
            odd_count=capped_or_normal,
            spec=LIGHT_COUNT,
            confirm=Read.PHYSICAL_IC_COUNT,
            reread=(Read.POWER, Read.COLOUR_MODE, Read.SEGMENTS),
        )
        lights = installation.lights
        yield spec.settings(installation)
    yield spec.layout(lights=lights)
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=exactly_one,
    )
    yield spec.brush(RED)
    yield spec.sections(
        14 if fixed else lights.groups(2, limit=10, round_up=True, fewest=1),
        rgb=SECTIONED,
        white=white,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=(0, 0, 0),
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
    )
    yield spec.reports(read.mode, read.sections(3, colour_only=False, colour=None))
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


COUNTED = paced(
    replace(
        PARTS,
        describe=_counted,
        identity_reads=(
            *connect_reads(versions=("firmware", "hardware")),
            ConnectRead(Read.PHYSICAL_IC_COUNT, optional=False, unless_known=False),
        ),
    ),
    FAST.pacing,
)
COUNTED_LAMP = pytest.mark.parametrize(
    "lamp", [Speaks(resolve_for(COUNTED), "synthetic", b"1.00.00", b"1.00.00", "segments", 3, lights=20)], indirect=True
)
FIXED_COUNTED = replace(COUNTED, describe=partial(_counted, fixed=True))
FIXED_COUNTED_LAMP = pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(FIXED_COUNTED), "synthetic", b"1.00.00", b"1.00.00", "segments", 3, lights=37)],
    indirect=True,
)
COUNTED_UPLOAD_MODEL = answered_within(paced(HVIDEO, FAST.pacing), UPLOAD_ANSWERED)
COUNTED_UPLOAD_LAMP = pytest.mark.parametrize(
    "lamp",
    [
        Speaks(
            resolve_for(COUNTED_UPLOAD_MODEL, protocol="1/1", firmware="1.06.01", hardware="1.00.05"),
            "synthetic",
            b"1.06.01",
            b"1.00.05",
            "colour_segments",
            4,
            advertised={0x8803: b"\xec\x00\x01\x01"},
            kelvin_static=True,
            wifi=(b"1.00.30", b"1.03.00"),
        )
    ],
    indirect=True,
)
COUNTED_UPLOAD_EFFECT = PaletteDiy(((1, 0),), 50, ((255, 0, 0),) * 7, combined=False, code=17)


@pytest.mark.parametrize(
    "lamp", [Speaks(resolve_for(PAIRED_MUSIC), "synthetic", b"1.00.00", b"1.00.00", "segments", 2)], indirect=True
)
async def test_independent_music_target_requests_survive_queueing(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, PAIRED_MUSIC))
    left = compile_content(
        resolve_for(PAIRED_MUSIC),
        {"kind": "music", "mode": "rhythm", "sensitivity": 30, "colour": [1, 2, 3], "colour_target": "left_bar"},
    ).intent
    assert isinstance(left, MusicIntent)
    right = MusicIntent("rhythm", colour=(4, 5, 6), colour_target="right_bar")
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    blocker = asyncio.create_task(device.submit(MusicIntent("rhythm")))
    await asyncio.wait_for(lamp.write_started.wait(), 1)

    async def submit(intent: MusicIntent, started: asyncio.Event) -> bool:
        started.set()
        return await device.submit(intent)

    first_started, second_started = asyncio.Event(), asyncio.Event()
    first = asyncio.create_task(submit(left, first_started))
    second = asyncio.create_task(submit(right, second_started))
    await asyncio.wait_for(asyncio.gather(first_started.wait(), second_started.wait()), 1)
    lamp.write_gate.set()
    assert all(await asyncio.gather(blocker, first, second))
    assert [packet[7] for packet in lamp.written if packet[:3] == b"\x33\x05\x13"][1:] == [1, 16]
    await device.link.release()


def _last_music(lamp) -> str:
    return [packet for packet in lamp.written if packet[:2] == b"\x33\x05"][-1][:10].hex(" ")


H6199_LAMP = pytest.mark.parametrize("lamp", ["H6199"], indirect=True)  # protocol 2/1
WHOLE_MESSAGE = slice(2, 19)  # what the H6199 reports of a music command
BLUE_RHYTHM = MusicIntent("rhythm", sensitivity=42, calm=False, colour=(0, 0, 255))


@H6199_LAMP
async def test_a_queued_music_pick_keeps_what_the_pick_before_it_sent(hass, lamp, monkeypatch) -> None:
    monkeypatch.setattr("tests.fake_lamp._MODE_ECHO", WHOLE_MESSAGE)
    device = heard(Device(hass, ADDRESS, MODELS["H6199"]))
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    first = asyncio.create_task(device.submit(BLUE_RHYTHM))
    await asyncio.wait_for(lamp.write_started.wait(), 1)
    second = asyncio.create_task(device.submit(MusicIntent("spectrum")))
    await asyncio.sleep(0)
    lamp.write_gate.set()
    await asyncio.gather(first, second)
    assert _last_music(lamp) == "33 05 13 04 2a 00 01 00 00 ff"
    await device.link.release()


@H6199_LAMP
async def test_a_queued_music_pick_ignores_a_pick_that_was_never_sent(hass, lamp, monkeypatch) -> None:
    monkeypatch.setattr("tests.fake_lamp._MODE_ECHO", WHOLE_MESSAGE)
    device = heard(Device(hass, ADDRESS, MODELS["H6199"]))
    await device.submit(BLUE_RHYTHM)
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    blocker = asyncio.create_task(device.submit(Power(True)))
    await asyncio.wait_for(lamp.write_started.wait(), 1)
    replaced = asyncio.create_task(device.submit(MusicIntent("rhythm", sensitivity=7, colour=(255, 0, 0))))
    await asyncio.sleep(0)
    second = asyncio.create_task(device.submit(MusicIntent("spectrum")))
    await asyncio.sleep(0)
    lamp.write_gate.set()
    assert await asyncio.gather(blocker, replaced, second) == [True, False, True]
    assert _last_music(lamp) == "33 05 13 04 2a 00 01 00 00 ff"
    await device.link.release()


@COMBINED_LAMP
@pytest.mark.parametrize(
    ("before", "key", "on", "after"),
    [(0x00, "panel", True, 0x01), (0x01, "ring", True, 0x11), (0x10, "ring", False, 0x00), (0x11, "ring", False, 0x01)],
)
async def test_combined_parts_preserve_the_other_part(hass, lamp, before, key, on, after) -> None:
    device = heard(Device(hass, ADDRESS, COMBINED_PARTS))
    await device.refresh()
    lamp.parts = [bool(before & 1), bool(before & 0x10)]
    lamp.written.clear()
    assert await device.submit(PartPower(key, on))
    assert [packet[2] for packet in lamp.written if packet[:2] == b"\x33\x33"] == [after]
    await device.link.release()


@COMBINED_LAMP
async def test_combined_parts_read_fresh_and_serialise_competing_writes(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, COMBINED_PARTS))
    await device.refresh()
    lamp.parts = [True, True]
    lamp.written.clear()
    lamp.delay[Domain.parts] = 0.005

    assert all(await asyncio.gather(device.submit(PartPower("panel", False)), device.submit(PartPower("ring", False))))
    assert lamp.parts == [False, False]
    messages = [packet[:3] for packet in lamp.written if packet[1] == Domain.parts]
    assert messages == [
        b"\xaa\x33\x00",
        b"\x33\x33\x10",
        b"\xaa\x33\x00",
        b"\xaa\x33\x00",
        b"\x33\x33\x00",
        b"\xaa\x33\x00",
    ]
    await device.link.release()


@COMBINED_LAMP
async def test_combined_parts_refuse_a_missing_fresh_mask(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, COMBINED_PARTS))
    await device.refresh()
    lamp.drop[Domain.parts] = 1
    lamp.written.clear()

    with pytest.raises(TimeoutError):
        await device.submit(PartPower("panel", False))
    assert not any(packet[:2] == b"\x33\x33" for packet in lamp.written)
    assert device.state.field(("part", 0)).requested is None
    with pytest.raises(ValueError, match="fresh complete mask"):
        frames(resolve_for(COMBINED_PARTS), PartPower("panel", False))
    await device.link.release()


@COMBINED_LAMP
@pytest.mark.parametrize("unknown", [0x80, 0x91])
async def test_combined_parts_read_an_unknown_mask_as_all_off(hass, lamp, unknown) -> None:
    device = heard(Device(hass, ADDRESS, COMBINED_PARTS))
    await device.refresh()
    lamp.part_mask_override = unknown
    lamp.written.clear()

    assert await device.submit(PartPower("ring", False))
    assert [packet[:3] for packet in lamp.written if packet[:2] == b"\x33\x33"] == [b"\x33\x33\x00"]
    assert [device.state.value(("part", n)) for n in (0, 4)] == [False, False]
    await device.link.release()


@COMBINED_LAMP
async def test_part_mask_read_without_combined_writer(hass, lamp) -> None:
    model = replace(COMBINED_PARTS, describe=partial(_combined, mask=False))
    lamp.parts = [True, False]
    device = heard(Device(hass, ADDRESS, model))
    await device.refresh()
    assert device.state.field(("part", 0)).observed is True
    assert device.state.field(("part", 4)).observed is False
    await device.link.release()


@COMBINED_LAMP
async def test_combined_parts_confirm_both_values(hass, lamp, monkeypatch) -> None:
    lamp.parts[0] = False
    device = heard(Device(hass, ADDRESS, COMBINED_PARTS))
    await device.refresh()
    apply = lamp.apply_command

    def alter_sibling(command, data):
        apply(command, data)
        if command.opcode.name == "combined_enable":
            lamp.parts[1] = False

    monkeypatch.setattr(lamp, "apply_command", alter_sibling)
    assert not await device.submit(PartPower("panel", False))
    assert not device.state.field(("part", 0)).confirmed
    lamp.parts[1] = True
    await device.commands.read([Query(Read.PARTS)])
    assert device.state.field(("part", 0)).confirmed
    await device.link.release()


@COMBINED_LAMP
async def test_deferred_part_write_succeeds_after_a_missing_ack(hass, lamp, monkeypatch) -> None:
    device = heard(Device(hass, ADDRESS, COMBINED_PARTS))
    await device.refresh()
    handle = lamp.handle

    def drop_command(client, data: bytes) -> None:
        if data[0] != COMMAND_PREFIX:
            handle(client, data)

    try:
        with monkeypatch.context() as patcher:
            patcher.setattr(lamp, "handle", drop_command)
            await device.submit(PartPower("panel", False))
        generation = device.link.generation
        assert await device.submit(PartPower("panel", False))
        assert device.link.generation == generation
    finally:
        await device.link.release()


@COMBINED_LAMP
@pytest.mark.parametrize("cancel", [False, True])
async def test_a_late_part_reply_cannot_answer_the_next_part_read(hass, lamp, monkeypatch, cancel) -> None:
    device = heard(Device(hass, ADDRESS, COMBINED_PARTS))
    await device.refresh()
    old_client = lamp.clients[-1]
    started = asyncio.Event()
    handle = lamp.handle

    def withhold_parts(client, data: bytes) -> None:
        if data[:2] == bytes((QUERY_PREFIX, Domain.parts)):
            started.set()
        else:
            handle(client, data)

    with monkeypatch.context() as patcher:
        patcher.setattr(lamp, "handle", withhold_parts)
        task = asyncio.create_task(device.submit(PartPower("panel", False)))
        await asyncio.wait_for(started.wait(), 1)
        if cancel:
            task.cancel()
        with pytest.raises(asyncio.CancelledError if cancel else TimeoutError):
            await task
    assert device.link.connected
    old_client.notify(frame(QUERY_PREFIX, Domain.parts, 0x11))  # the withheld reply, late
    lamp.parts = [True, False]
    assert await device.submit(PartPower("panel", False))
    assert lamp.clients == [old_client]
    assert device.state.value(("part", 0)) is False
    assert device.state.value(("part", 4)) is False
    assert lamp.parts == [False, False]
    await device.link.release()


async def test_a_version_reply_is_read_while_no_rules_can_be_chosen(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, HRGBIC))
    await device.refresh()
    device.advertisement({0x8803: bytes.fromhex("ec000b01")})
    with pytest.raises(IdentityUnresolvedError):
        _ = device.identity.current
    lamp.clients[-1].notify(frame(QUERY_PREFIX, Domain.firmware, b"1.07.02"))
    assert device.identity.firmware == "1.07.02"
    await device.link.release()


@COMBINED_LAMP
async def test_relative_swap_is_not_retried_and_refreshes_after_missing_ack(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, COMBINED_PARTS))
    lamp.segments[0] = (100, (255, 0, 0))
    await device.refresh()
    assert (baseline := device.state.baseline) is not None and baseline["colour", 1] == (255, 0, 0)
    lamp.written.clear()
    lamp.swap_ack = False

    with pytest.raises(TimeoutError, match="may have happened"):
        await device.submit(RunAction("swap_bars"))
    assert sum(packet[:2] == b"\x33\x34" for packet in lamp.written) == 1
    assert (baseline := device.state.baseline) is not None and baseline["colour", 10] == (255, 0, 0)
    await device.link.release()


@COMBINED_LAMP
async def test_two_relative_swap_requests_are_not_coalesced(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, COMBINED_PARTS))
    await device.refresh()
    lamp.written.clear()
    assert all(await asyncio.gather(device.submit(RunAction("swap_bars")), device.submit(RunAction("swap_bars"))))
    assert sum(packet[:2] == b"\x33\x34" for packet in lamp.written) == 2
    await device.link.release()


@COMBINED_LAMP
async def test_relative_swap_with_incomplete_readback_cannot_restore_stale_colours(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, COMBINED_PARTS))
    await device.refresh()
    await device.submit(SegmentColour((((1,), (255, 0, 0)),)))
    assert device.state.baseline is not None
    lamp.drop[Domain.segments] = 1
    assert await device.submit(RunAction("swap_bars"))
    assert device.static_snapshot() is None
    assert device.state.value(("colour", 1)) is None
    await device.link.release()


@pytest.fixture
async def device(hass, lamp):
    device = heard(Device(hass, ADDRESS, FAST))
    yield device
    await device.link.release()


def _presets_kept_apart(sku: str) -> bool | None:
    """Whether the lamp lists colours and scenes separately; None without presets."""
    presets = lamp_for(sku).model.device_presets
    return (presets.request(()) or b"")[1] not in (Domain.lamp_presets, 4) if presets else None


PRESET_LAMP = pytest.mark.parametrize(
    "lamp", [sku for sku in MODELS if _presets_kept_apart(sku) is False], indirect=True
)
RED_PRESET = bytes.fromhex("00 04 00 ff 00 00")
BLUE_PRESET = bytes.fromhex("00 04 00 00 00 ff")


@pytest.fixture
async def preset_device(hass, lamp):
    device = heard(Device(hass, ADDRESS, paced(lamp.speaks.model.product, FAST.pacing)))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    inventories: list[bytes] = []
    handle = lamp.handle

    def respond(client: FakeClient, data: bytes) -> None:
        if data[:3] == bytes((QUERY_PREFIX, Domain.lamp_presets, 0)):
            client.notify(frame(QUERY_PREFIX, Domain.lamp_presets, 0, -(-len(inventories[0]) // len(RED_PRESET))))
        elif data[:2] == bytes((QUERY_PREFIX, Domain.lamp_presets)):
            records = [bytes(record) for record in batched(inventories.pop(0), len(RED_PRESET), strict=False)]
            if all(len(record) == len(RED_PRESET) for record in records):
                page = b"".join(record[:1] + record[2:] for record in records)
                client.notify(frame(QUERY_PREFIX, Domain.lamp_presets, 1, data[3], page))
        elif data == frame(BULK_PREFIX, 4):
            inventory = inventories.pop(0)
            client.notify(frame(BULK_PREFIX, 0, 1, 0, len(inventory), 4, 0, inventory))
        elif data[0] == COMMAND_PREFIX:
            assert data == frame(COMMAND_PREFIX, 0x7C, 0, 0, 255, 0, 0)
            lamp.written.append(data)
            if lamp.ack_delay.get(data[1], 0) is not None:
                client.notify(frame(COMMAND_PREFIX, data[1], 0))
        else:
            handle(client, data)

    with patch.object(lamp, "handle", respond):
        yield device, inventories
        await device.link.release()


@PRESET_LAMP
async def test_lamp_presets_follow_confirmed_order_without_publishing_inventory(lamp, preset_device) -> None:
    device, inventories = preset_device
    presets = device.commands.lamp_presets
    red = {"type": "colour", "rgb_color": [255, 0, 0]}
    blue = {"type": "colour", "rgb_color": [0, 0, 255]}
    inventories.append(RED_PRESET)
    assert await presets() == [red]
    inventories.extend([RED_PRESET, RED_PRESET + BLUE_PRESET])
    assert await presets(PresetEdit(colour=(0, 0, 255))) == [red, blue]
    assert lamp.written[-2:] == fragment_byte_indexed(11, bytes.fromhex("03 00 00 00 00 ff"))
    inventories.extend([RED_PRESET + BLUE_PRESET, BLUE_PRESET + RED_PRESET])
    assert await presets(PresetEdit(order=(2, 1))) == [blue, red]
    assert lamp.written[-2:] == fragment_byte_indexed(11, bytes.fromhex("04 02 00 00 00 00 ff 00 00 ff 00 00"))
    inventories.extend([BLUE_PRESET + RED_PRESET, BLUE_PRESET])
    assert await presets(PresetEdit(remove=2)) == [blue]
    assert not inventories
    assert device.state.value(Read.LAMP_PRESETS.value) is None


@PRESET_LAMP
async def test_lamp_presets_require_fresh_inventory_and_confirmation(lamp, preset_device) -> None:
    device, inventories = preset_device
    presets = device.commands.lamp_presets
    inventories.extend([RED_PRESET, RED_PRESET])
    with pytest.raises(UnansweredError, match="order not confirmed"):
        await presets(PresetEdit(remove=1))
    lamp.ack_delay[lamp.written[-1][1]] = None
    inventories.append(RED_PRESET)
    with pytest.raises(UnansweredError, match="change not acknowledged"):
        await presets(PresetEdit(remove=1))
    inventories.append(RED_PRESET[:-1])
    with pytest.raises(UnansweredError, match="No complete lamp preset inventory"):
        await presets()


class StoredPresets:
    """Colours and scenes as a lamp stores them, changed only by what it is sent."""

    def __init__(self, lamp: Lamp) -> None:
        self.lamp, self.handle = lamp, lamp.handle
        presets = lamp.speaks.model.device_presets
        assert presets is not None
        self.count = (presets.request(()) or b"")[1]
        projector = self.count == 0x24
        self.delete, self.per_page, self.scene_size = (0x28, 5, 3) if projector else (0x77, 4, 4)
        sku = lamp.speaks.model.sku
        self.keeps_colours, self.keeps_scenes = not projector, sku not in NO_SCENE_PRESETS
        self.only_whites = sku in WHITE_ONLY_PRESETS
        self.colours: list[bytes] = []
        self.scenes: list[bytes] = []

    def respond(self, client: FakeClient, data: bytes) -> None:
        match data[0], data[1]:
            case 0xAA, self.count:
                counts = [len(self.colours)] * self.keeps_colours + [len(self.scenes)] * self.keeps_scenes
                client.notify(frame(QUERY_PREFIX, data[1], *counts))
            case 0xAA, opcode if opcode in (self.count + 1, self.count + 2):
                kept = self.colours if opcode == self.count + 1 else self.scenes
                page = kept[(data[2] - 1) * self.per_page : data[2] * self.per_page]
                client.notify(frame(QUERY_PREFIX, data[1:3], b"".join(page)))
            case 0x33, self.delete:
                self.scenes = [scene for scene in self.scenes if scene[:2] != data[2:4]]
                client.notify(frame(COMMAND_PREFIX, data[1], 0))
            case 0x33, opcode if opcode == self.delete + 1:
                codes = [data[index : index + 2] for index in range(3, 3 + 2 * data[2], 2)]
                self.scenes.sort(key=lambda scene: codes.index(scene[:2]))
                client.notify(frame(COMMAND_PREFIX, data[1], 0))
            case _:
                self.handle(client, data)
                if data[:2] == b"\xa3\xff":
                    self._store(list(uploads(self.lamp.written))[-1][1])

    def _store(self, envelope: bytes) -> None:
        assert envelope[2] == 11
        if envelope[3] == 2:
            self.colours = [envelope[5 + 4 * index : 9 + 4 * index] for index in range(envelope[4])]
        else:
            self.scenes.append(envelope[4 : 4 + self.scene_size])


@pytest.mark.parametrize("lamp", [sku for sku in MODELS if _presets_kept_apart(sku)], indirect=True)
async def test_separate_presets_are_stored_moved_and_removed(hass, lamp) -> None:
    model, stored = lamp.speaks.model, StoredPresets(lamp)
    device = heard(Device(hass, ADDRESS, paced(model.product, FAST.pacing)))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    presets = device.commands.lamp_presets
    offered = [name for name, scene in model.scenes.by_name.items() if model.scenes.accepts(scene)]
    names = [offered[0], *offered[-5:]]
    expected: list[dict[str, Any]] = []
    with patch.object(lamp, "handle", stored.respond):
        assert await presets() == []
        if stored.keeps_scenes:
            for name in names:
                code = model.scenes.by_name[name].code
                listed = await presets(PresetEdit(scene=name))
                sound = int.from_bytes(stored.scenes[-1][2:], "little")
                expected.append({"type": "scene", "scene_code": code, "music_code": sound})
                assert listed == expected
            expected[:2] = expected[1::-1]
            assert await presets(PresetEdit(order=(2, 1, *range(3, 7)))) == expected
        if stored.keeps_colours:
            red: dict[str, object] = {"type": "colour", "rgb_color": [255, 0, 0]}
            white = {"type": "white", "color_temp_kelvin": 3000}
            first: int | tuple[int, int, int] = (255, 0, 0)
            if stored.only_whites:
                red, first = {"type": "white", "color_temp_kelvin": 2700}, 2700
            assert await presets(PresetEdit(colour=first)) == [red, *expected]
            assert await presets(PresetEdit(colour=3000)) == [red, white, *expected]
            swapped = (2, 1, *range(3, 3 + len(expected)))
            assert await presets(PresetEdit(order=swapped)) == [white, red, *expected]
            assert await presets(PresetEdit(remove=1)) == [red, *expected]
            expected = [red, *expected]
        assert await presets(PresetEdit(remove=len(expected))) == expected[:-1]
    await device.link.release()


@pytest.mark.parametrize(("lamp", "colours", "scenes"), OVER_LIMIT_PRESETS, indirect=["lamp"])
async def test_a_list_past_its_limit_is_shown_and_can_be_shortened(hass, lamp, colours, scenes) -> None:
    model, stored = lamp.speaks.model, StoredPresets(lamp)
    stored.colours = [bytes([1, 0x0A, 0x8C + index, 0]) for index in range(colours)]
    stored.scenes = [(100 + index).to_bytes(2, "little").ljust(stored.scene_size, b"\0") for index in range(scenes)]
    device = heard(Device(hass, ADDRESS, paced(model.product, FAST.pacing)))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    presets = device.commands.lamp_presets
    name = next(name for name, scene in model.scenes.by_name.items() if model.scenes.accepts(scene))
    with patch.object(lamp, "handle", stored.respond):
        listed = await presets()
        assert len(listed) == colours + scenes
        written = len(lamp.written)
        with pytest.raises(ValueError, match="inventory is full"):
            await presets(PresetEdit(scene=name))
        assert not [data for data in lamp.written[written:] if data[0] != QUERY_PREFIX]
        assert await presets(PresetEdit(remove=len(listed))) == listed[:-1]
        if colours:
            assert await presets(PresetEdit(remove=1)) == listed[1:-1]
    await device.link.release()


async def test_unsupported_lamp_presets_do_not_connect(device, lamp) -> None:
    with pytest.raises(ValueError, match="does not expose presets"):
        await device.commands.lamp_presets()
    assert not lamp.clients


def queries(lamp: Lamp, domain: int) -> int:
    return sum(data[:2] == bytes([QUERY_PREFIX, domain]) for data in lamp.written)


async def test_identity_and_baseline_survive_a_lost_link(hass, device, lamp) -> None:
    await device.refresh()
    await device.submit(SegmentColourTemp((1,), 3000))
    baseline = device.state.baseline
    assert baseline is not None and baseline["colour", 1] == 3000  # the delivered write keeps its Kelvin intent

    lamp.clients[-1].lost(lamp.clients[-1])  # the lamp ends the link
    await hass.async_block_till_done()
    assert not lamp.clients[-1].connected
    assert device.identity.missing == []
    assert device.state.baseline == baseline


async def test_a_request_no_longer_current_is_never_confirmed(device) -> None:
    old = device.state.request({"power": True})
    newer = device.state.request({"power": False})
    device.state.confirm(old)
    device.state.confirm(newer)

    assert device.state.confirmed(old) is False


@pytest.mark.parametrize(
    "intent",
    [
        MusicIntent("rhythm", sensitivity=-1),
        MusicIntent("energetic", calm=True),
        MusicIntent("rhythm", sensitivity_only=True),
        MusicIntent("rhythm", colour_target="left", auto_colour=True),
        MusicIntent("rhythm", part_palettes=(("left", ((255, 0, 0),)),)),
        SetLightCount(1),
        PaletteDiy(((0, 0),), 50, (), False, 1),
        PaletteDiy(((0, 0),), 50, ((1, 2, 3),), False, 1, own_body=b"\x00"),
    ],
)
async def test_incompatible_edits_send_neither_power_nor_partial_effect(device, lamp, intent) -> None:
    await device.refresh()
    lamp.written.clear()
    with pytest.raises(ValueError, match=r"music|colour|palette|light count"):
        await device.submit(intent)
    assert not lamp.written


async def test_a_new_connection_reads_in_the_reference_order(device, lamp) -> None:
    await device.refresh()

    asked = list(dict.fromkeys(data[1] for data in lamp.written if data[0] == QUERY_PREFIX))
    order = [Domain.firmware, Domain.hardware, Domain.power, Domain.brightness, Domain.colour_mode, Domain.segments]
    assert asked == order


ONE_PAGE = 3  # segments: the standard lamp's page holds three


def _variable_sections():
    def describe(unit, spec, via, read):
        for item in MODEL.describe(unit, spec, via, read):
            if isinstance(item, Sections) and not unit.firmware.at_least("9.00.00"):
                yield replace(item, count=ONE_PAGE)
                continue
            yield item

    return replace(FAST, describe=describe)


async def test_queued_segment_rechecks_geometry_on_an_open_link(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, paced(_variable_sections(), SLOW.pacing)))
    try:
        await device.refresh()
        device.identity.firmware = "9.00.00"
        mark = len(lamp.written)
        async with lamp.pause_poll(device):
            pending = asyncio.create_task(device.submit(SegmentColour((((resolve_for(FAST).segments,), (1, 2, 3)),))))
            await asyncio.sleep(0)
            device.identity.firmware = "1.00.00"
        with pytest.raises(ValueError, match="out of range"):
            await pending
        assert all(packet[0] == QUERY_PREFIX for packet in lamp.written[mark:])
    finally:
        await device.link.release()


async def test_rebuilding_after_reconnect_preserves_a_newer_edit(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, _variable_sections()))
    try:
        await device.refresh()
        await device.link.release()
        lamp.versions[Domain.firmware] = b"9.00.00"
        lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
        first = asyncio.create_task(device.submit(Brightness(40)))
        await asyncio.wait_for(lamp.write_started.wait(), 1)
        newer = asyncio.create_task(device.submit(Brightness(60)))
        await asyncio.sleep(0)
        assert device.state.value("brightness") == 60
        lamp.write_gate.set()
        await asyncio.gather(first, newer)
        await hass.async_block_till_done()
        assert device.identity.current.segments == resolve_for(FAST).segments
        item = device.state.field("brightness")
        assert item.requested == 60 and item.confirmed and not item.pending
        assert lamp.brightness == 60
    finally:
        await device.link.release()


async def test_the_baseline_takes_its_geometry_from_the_lamps_identity(hass, lamp) -> None:
    """A rule may give some lamps of a model fewer segments: the baseline waits only for this lamp's."""
    device = heard(Device(hass, ADDRESS, _variable_sections()))

    await device.refresh()

    baseline = device.state.baseline
    assert baseline is not None and ("colour", ONE_PAGE + 1) not in baseline
    await device.link.release()


@pytest.mark.parametrize(
    ("intent", "key", "requested", "also"),
    [
        (Power(True), "power", True, 0),
        (Brightness(40), "brightness", 40, 0),
        (SegmentColourTemp((1, 2), 3001), ("colour", 2), 3000, 1),  # normalised Kelvin; a lit section may switch on
    ],
    ids=["power", "brightness", "segment-kelvin"],
)
@pytest.mark.parametrize("applied", [True, False], ids=["confirm", "mismatch"])
async def test_confirmation_needs_matching_readback(device, lamp, intent, key, requested, also, applied) -> None:
    await device.refresh()
    lamp.ignore_writes = not applied
    before = len(lamp.written)

    await device.submit(intent)

    item = device.state.field(key)
    assert (item.requested, item.confirmed) == (requested, applied)
    # One evidence read, plus one re-read after a mismatch, then what the write may also have changed.
    assert sum(data[0] == QUERY_PREFIX for data in lamp.written[before:]) == (1 if applied else 2) + also
    if not applied:
        assert item.observed not in (None, requested)
        await device.refresh()
        item = device.state.field(key)
        assert (item.requested, item.confirmed) == (None, True)  # a routine read the device contradicts wins


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(PARTS), "ihoment_HPART_EEFF", b"1.00.00", b"1.00.00", "segments", 3)],
    indirect=True,
)
@pytest.mark.parametrize(
    ("initial", "applied", "dropped", "confirmed"),
    [(0, True, 0, True), (0, False, 0, False), (1, True, MAX_CONSECUTIVE_MISSES + 1, False)],
    ids=["fresh-match", "ack-with-mismatch", "ack-with-cached-match"],
)
async def test_current_limit_confirmation_needs_fresh_readback(
    hass, lamp, initial, applied, dropped, confirmed
) -> None:
    def describe(unit, spec, via, read):
        yield from PARTS.describe(unit, spec, via, read)
        yield spec.settings(
            via.current_limit(
                CURRENT_LIMIT,
                is_on=exactly_one,
                recover=True,
                required=False,
                readable=True,
                trusts_ack=False,
                ack_each=False,
            )
        )

    model = paced(replace(PARTS, describe=describe), replace(PACING, reply=0.02, read=0.02))
    device = heard(Device(hass, ADDRESS, model))
    lamp.current_limit = initial
    try:
        await device.refresh()
        assert device.state.field("current_limit").observed == initial
        lamp.ignore_writes = not applied
        lamp.drop[Domain.current_limit] = dropped
        before = len(lamp.written)

        assert await device.submit(SetRegister(Register.CURRENT_LIMIT, 1)) is confirmed

        item = device.state.field("current_limit")
        assert (item.requested, item.confirmed) == (1, confirmed)
        assert frame(0xAA, 0x0E) in lamp.written[before:]
    finally:
        await device.link.release()


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(BORDER_VIDEO), "synthetic", b"1.10.04", b"3.02.01", "segments", 4)],
    indirect=True,
)
@pytest.mark.parametrize("response", ["match", "mismatch", "cached", "wrong-selector", "invalid"])
async def test_black_border_needs_fresh_matching_selector_readback(hass, lamp, response) -> None:
    device = heard(Device(hass, ADDRESS, BORDER_VIDEO))
    lamp.black_border = bytes([int(response == "cached")])
    try:
        await device.refresh()
        lamp.ignore_writes = response == "mismatch"
        if response == "cached":
            lamp.drop[Domain.display_setting] = MAX_CONSECUTIVE_MISSES + 1
        reply = lamp.query_reply

        def read(domain: int, group: int) -> bytes | None:
            if domain == Domain.display_setting and response == "wrong-selector":
                return reply(domain, 0x0A)
            if domain == Domain.display_setting and response == "invalid":
                return frame(QUERY_PREFIX, domain, group, 1, 2)
            return reply(domain, group)

        before = len(lamp.written)
        with patch.object(lamp, "query_reply", read):
            assert await device.submit(BlackBorder(True)) is (response == "match")
        item = device.state.field("black_border")
        assert (item.requested, item.confirmed) == (True, response == "match")
        assert frame(COMMAND_PREFIX, Domain.display_setting, 0x0B, 1, 1) in lamp.written[before:]
        assert frame(QUERY_PREFIX, Domain.display_setting, 0x0B) in lamp.written[before:]
    finally:
        await device.link.release()


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(BORDER_VIDEO), "synthetic", b"1.10.04", b"3.02.01", "segments", 4)],
    indirect=True,
)
async def test_black_border_unknown_state_and_firmware_admission_do_not_write(hass, lamp) -> None:
    def describe(unit, spec, via, read):
        for item in BORDER_VIDEO.describe(unit, spec, via, read):
            if isinstance(item, Video) and not unit.wifi_firmware.at_least("1.00.11"):
                yield replace(item, border=None)
                continue
            yield item

    model = replace(BORDER_VIDEO, describe=describe)
    device = heard(Device(hass, ADDRESS, model))
    try:
        assert device.state.reported("black_border") is None
        before = len(lamp.written)
        with pytest.raises(ValueError, match="black_border"):
            await device.submit(BlackBorder(True))
        assert not any(data[0] == COMMAND_PREFIX for data in lamp.written[before:])
        assert frame(QUERY_PREFIX, Domain.display_setting, 0x0B) not in lamp.written[before:]
        assert VideoSetting.BLACK_BORDER not in device.identity.current.video_settings
    finally:
        await device.link.release()


@pytest.mark.parametrize("length", [0, 1, 255])
@pytest.mark.parametrize("value", [0, 1, 2, 255])
def test_black_border_reply_uses_fixed_offset_and_is_on_only_for_one(length, value) -> None:
    event = decode(resolve_for(BORDER_VIDEO), frame(QUERY_PREFIX, Domain.display_setting, 0x0B, length, value))
    assert isinstance(event, Reply)
    assert event.key == ("display_setting", 0x0B)
    assert event.fields == {"black_border": value == 1}


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(DIRECT_VIDEO), "synthetic", b"1.10.04", b"3.02.01", "segments", 4)],
    indirect=True,
)
@pytest.mark.parametrize("response", ["match", "mismatch", "cached", "wrong-selector", "invalid"])
async def test_direct_white_balance_needs_fresh_position_readback(hass, lamp, response) -> None:
    device = heard(Device(hass, ADDRESS, DIRECT_VIDEO))
    lamp.white_balance_position = bytes([50])
    try:
        await device.refresh()
        lamp.ignore_writes = response == "mismatch"
        if response == "cached":
            lamp.drop[Domain.display_setting] = MAX_CONSECUTIVE_MISSES + 1
        reply = lamp.query_reply

        def read(domain: int, group: int) -> bytes | None:
            if domain == Domain.display_setting and response == "wrong-selector":
                return reply(domain, 0)
            if domain == Domain.display_setting and response == "invalid":
                return frame(QUERY_PREFIX, domain, group, 1, 101)
            return reply(domain, group)

        position = 50 if response == "cached" else 100
        with patch.object(lamp, "query_reply", read):
            assert await device.submit(WhiteBalance(position)) is (response == "match")
        item = device.state.field("white_balance")
        assert (item.requested, item.confirmed) == (position, response == "match")
        assert frame(QUERY_PREFIX, Domain.display_setting, 6) in lamp.written
    finally:
        await device.link.release()


def test_video_does_not_inherit_a_saved_profile() -> None:
    def saved(_intent):
        return VideoIntent("movie", saturation=70, softness=75, settings=(WhiteBalance(50),))

    def reported(key):
        return 60 if key == "video_saturation" else None

    intent = VideoIntent("movie", softness=45)
    completed = VideoIntent("movie", saturation=60, softness=45)
    assert complete(intent, reported, saved, model=resolve_for(DIRECT_VIDEO)) == completed
    assert complete(intent, reported, saved, model=resolve_for(HVIDEO, protocol="3/1")) == completed
    assert complete(VideoIntent("movie"), reported, saved, model=resolve_for(HVIDEO, protocol="3/1")) == VideoIntent(
        "movie", saturation=60
    )


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(DIRECT_VIDEO), "synthetic", b"1.10.04", b"3.02.01", "segments", 4)],
    indirect=True,
)
@pytest.mark.parametrize("response", ["match", "mismatch", "timeout", "unsolicited"])
async def test_direct_white_balance_queued_reply_cannot_confirm_a_later_write(hass, lamp, response) -> None:
    device = heard(Device(hass, ADDRESS, DIRECT_VIDEO))
    lamp.white_balance_position = bytes([50])
    try:
        await device.refresh()
        lamp.ignore_writes = response != "match"
        if response == "timeout":
            lamp.drop[Domain.display_setting] = MAX_CONSECUTIVE_MISSES + 1
        handle = lamp.handle

        def sent(client, packet):
            handle(client, packet)
            if response == "unsolicited" and packet[0] == COMMAND_PREFIX:
                client.notify(frame(QUERY_PREFIX, Domain.display_setting, 6, 1, 100))
                assert not device.state.field("white_balance").confirmed

        async with lamp.pause_poll(device):
            pending = asyncio.create_task(device.submit(WhiteBalance(100)))
            await asyncio.sleep(0)
            lamp.clients[-1].notify(frame(QUERY_PREFIX, Domain.display_setting, 6, 1, 100))
            item = device.state.field("white_balance")
            assert item.requested == 100
            assert not item.confirmed
        with patch.object(lamp, "handle", sent):
            assert await pending is (response == "match")
        assert item.confirmed is (response == "match")
        if response in ("mismatch", "unsolicited"):
            assert item.observed == 50
    finally:
        await device.link.release()


async def test_preflight_guard_can_stop_a_command_after_link_setup(device, lamp) -> None:
    assert not await device.submit(Brightness(40), when=lambda: True, still_current=lambda: False)
    assert not any(packet[0] == COMMAND_PREFIX for packet in lamp.written)
    assert device.state.field("brightness").requested is None


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(DIRECT_VIDEO), "synthetic", b"1.10.04", b"3.02.01", "segments", 4)],
    indirect=True,
)
@pytest.mark.parametrize("prewrite_reply", [False, True])
async def test_direct_white_balance_awaits_confirmation(hass, lamp, prewrite_reply) -> None:
    device = heard(Device(hass, ADDRESS, DIRECT_VIDEO))
    lamp.mode = bytes([0, 0, 0, 30, 0, 40, 70])
    lamp.white_balance_position = bytes([50])
    waiting, resume = asyncio.Event(), asyncio.Event()
    read = device.commands.read

    async def delayed(queries, **kwargs):
        if queries[0].read == Read.WHITE_BALANCE:
            waiting.set()
            await resume.wait()
        return await read(queries, **kwargs)

    try:
        await device.refresh()
        with patch.object(device.commands, "read", delayed):
            pending = asyncio.create_task(device.submit(WhiteBalance(100)))
            await waiting.wait()
            try:
                assert lamp.white_balance_position == bytes([100])
                if prewrite_reply:
                    lamp.clients[-1].notify(frame(QUERY_PREFIX, Domain.display_setting, 6, 1, 50))
                assert not device.state.field("white_balance").confirmed
            finally:
                resume.set()
                assert await pending
        assert lamp.white_balance_position == bytes([100])
        assert device.state.field("white_balance").observed == 100
    finally:
        await device.link.release()


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(DIRECT_VIDEO), "synthetic", b"1.10.04", b"3.02.01", "segments", 4)],
    indirect=True,
)
@pytest.mark.parametrize("matches", [False, True])
async def test_direct_white_balance_refresh_cannot_settle_a_queued_or_running_write(hass, lamp, matches) -> None:
    device = heard(Device(hass, ADDRESS, DIRECT_VIDEO))
    lamp.mode = bytes([0, 0, 0, 30, 0, 40, 70])
    lamp.white_balance_position = bytes([50])
    confirming, resume_confirm = asyncio.Event(), asyncio.Event()
    read = device.commands.read

    async def delayed(queries, **kwargs):
        if queries == [Query(Read.WHITE_BALANCE)] and any(p[0] == COMMAND_PREFIX for p in lamp.written):
            confirming.set()
            await resume_confirm.wait()
        return await read(queries, **kwargs)

    try:
        await device.refresh()
        lamp.ignore_writes = not matches
        device.commands.power_changed_outside()
        with patch.object(device.commands, "read", delayed):
            async with lamp.pause_poll(device):
                pending = asyncio.create_task(device.submit(WhiteBalance(100)))
                await asyncio.sleep(0)
                item = device.state.field("white_balance")
                assert item.pending and item.requested == 100
            await asyncio.wait_for(confirming.wait(), 1)
            try:
                device.state.settle()
                assert item.pending and not item.confirmed and item.requested == 100
            finally:
                resume_confirm.set()
                assert await pending is matches
        item = device.state.field("white_balance")
        assert not item.pending
        assert item.confirmed is matches
        if not matches:
            device.commands.power_changed_outside()
            await device.refresh()
            item = device.state.field("white_balance")
            assert item.confirmed and item.requested is None
        assert device.state.field("white_balance").observed == (100 if matches else 50)
    finally:
        await device.link.release()


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(DIRECT_VIDEO), "synthetic", b"1.10.04", b"3.02.01", "segments", 4)],
    indirect=True,
)
async def test_direct_white_balance_superseded_confirmation_cannot_release_a_newer_guard(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, DIRECT_VIDEO))
    older = device.state.request({"white_balance": 100})
    newer = device.state.request({"white_balance": 75})

    device.state.observe({"white_balance": 100})
    device.state.confirm(older)
    assert not device.state.confirmed(older)
    device.state.finish(older)
    device.state.withdraw(older)
    device.state.settle()
    item = device.state.field("white_balance")
    assert item.pending and not item.confirmed and item.requested == 75
    device.state.observe({"white_balance": 75})
    assert not device.state.confirmed(newer)
    device.state.confirm(newer)
    device.state.finish(newer)
    assert device.state.confirmed(newer)


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(DIRECT_VIDEO), "synthetic", b"1.10.04", b"3.02.01", "segments", 4)],
    indirect=True,
)
async def test_direct_white_balance_cancel_before_lock_withdraws_only_its_generation(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, DIRECT_VIDEO))
    lamp.white_balance_position = bytes([50])
    try:
        await device.refresh()
        mark = len(lamp.written)
        async with lamp.pause_poll(device):
            older = asyncio.create_task(device.submit(WhiteBalance(100)))
            await asyncio.sleep(0)
            newer = asyncio.create_task(device.submit(WhiteBalance(75)))
            await asyncio.sleep(0)
            older.cancel()
            with pytest.raises(asyncio.CancelledError):
                await older
            item = device.state.field("white_balance")
            assert item.pending and item.requested == 75 and not item.confirmed
            newer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await newer
            item = device.state.field("white_balance")
            assert not item.pending and item.requested is None
        assert not any(data[0] == COMMAND_PREFIX for data in lamp.written[mark:])
    finally:
        await device.link.release()


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(DIRECT_VIDEO), "synthetic", b"1.10.04", b"3.02.01", "segments", 4)],
    indirect=True,
)
@pytest.mark.parametrize("outcome", ["match", "mismatch", "failure"])
async def test_direct_white_balance_cancel_newer_request_preserves_an_older_inflight_barrier(
    hass, lamp, outcome
) -> None:
    device = heard(Device(hass, ADDRESS, DIRECT_VIDEO))
    lamp.mode = bytes([0, 0, 0, 30, 0, 40, 70])
    lamp.white_balance_position = bytes([50])
    confirming, resume = asyncio.Event(), asyncio.Event()
    read = device.commands.read

    async def delayed(queries, **kwargs):
        confirming.set()
        await resume.wait()
        if outcome == "failure":
            raise RuntimeError("confirmation failed")
        return await read(queries, **kwargs)

    try:
        await device.refresh()
        lamp.ignore_writes = outcome == "mismatch"
        with patch.object(device.commands, "read", delayed):
            older = asyncio.create_task(device.submit(WhiteBalance(100)))
            await confirming.wait()
            older_generation = device.state.field("white_balance").generation
            try:
                newer = asyncio.create_task(device.submit(WhiteBalance(75)))
                await asyncio.sleep(0)
                lamp.clients[-1].notify(frame(QUERY_PREFIX, Domain.display_setting, 6, 1, 50))
                newer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await newer
                item = device.state.field("white_balance")
                assert item.pending == {older_generation} and item.requested is None
                device.state.settle()
            finally:
                resume.set()
                if outcome == "failure":
                    with pytest.raises(RuntimeError, match="confirmation failed"):
                        await older
                else:
                    assert not await older
        item = device.state.field("white_balance")
        assert not item.pending and item.stale
        device.state.settle()
        device.commands.power_changed_outside()
        await device.refresh()
        assert device.state.field("white_balance").observed == (50 if outcome == "mismatch" else 100)
    finally:
        await device.link.release()


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(DIRECT_VIDEO), "synthetic", b"1.10.04", b"3.02.01", "segments", 4)],
    indirect=True,
)
@pytest.mark.parametrize("error", [RuntimeError, asyncio.CancelledError, UnansweredError])
@pytest.mark.parametrize("phase", ["write", "confirm"])
async def test_direct_white_balance_error_after_write_keeps_uncertainty_until_later_refresh(
    hass, lamp, error, phase
) -> None:
    device = heard(Device(hass, ADDRESS, DIRECT_VIDEO))
    lamp.mode = bytes([0, 0, 0, 30, 0, 40, 70])
    lamp.white_balance_position = bytes([50])

    write = device.link.write

    async def failed(*args, **kwargs):
        if phase == "write":
            await write(*args, **kwargs)
        device.state.observe({"white_balance": 50})
        raise error()

    try:
        await device.refresh()
        target, method = (device.link, "write") if phase == "write" else (device.commands, "read")
        with patch.object(target, method, failed):
            if phase == "confirm" and error is UnansweredError:
                assert not await device.submit(WhiteBalance(100))
            else:
                with pytest.raises(error):
                    await device.submit(WhiteBalance(100))
        assert lamp.white_balance_position == bytes([100])
        item = device.state.field("white_balance")
        assert not item.pending and not item.confirmed and item.requested == 100
        device.state.settle()
        assert not device.state.confirmed({"white_balance": item.generation})
        device.commands.power_changed_outside()
        await device.refresh()
        item = device.state.field("white_balance")
        assert item.confirmed and item.requested is None
        assert device.state.field("white_balance").observed == 100
    finally:
        await device.link.release()


@pytest.mark.parametrize("length", [0, 1, 255])
@pytest.mark.parametrize("position", [0, 1, 50, 100, 101, 255])
def test_direct_white_balance_reply_is_fixed_offset_and_isolated_from_gains(length, position) -> None:
    packet = frame(QUERY_PREFIX, Domain.display_setting, 6, length, position)
    event = decode(resolve_for(DIRECT_VIDEO), packet)
    assert isinstance(event, Reply)
    assert event.key == ("display_setting", 6)
    if 1 <= position <= 100:
        assert event.fields == {"white_balance": position}
    else:
        assert event.fields == {"white_balance": None}
    gains_event = decode(
        resolve_for(
            HVIDEO,
            protocol="3/1",
            firmware="1.10.04",
            hardware="3.02.01",
            wifi_firmware="1.00.30",
            wifi_hardware="1.03.00",
        ),
        packet,
    )
    assert not isinstance(gains_event, Reply) or "white_balance" not in gains_event.fields
    gain_packet = frame(QUERY_PREFIX, Domain.display_setting, 0, 6, bytes([0, 0, 0, 1, 255, 255]))
    direct_event = decode(resolve_for(DIRECT_VIDEO), gain_packet)
    assert not isinstance(direct_event, Reply) or "white_balance" not in direct_event.fields


async def test_ack_and_colour_mode_echo_do_not_confirm_segment_kelvin(device, lamp) -> None:
    await device.refresh()
    lamp.ignore_writes = True  # acknowledges, and the colour-mode reply echoes the Kelvin

    await device.submit(SegmentColourTemp((1,), 3000))
    assert not device.state.field(("colour", 1)).confirmed
    await device.refresh()

    assert device.state.field("mode").observed == ("static", 3000)
    item = device.state.field(("colour", 1))
    assert item.requested is None  # never confirmed by the echo; the pages contradicted it, so the device wins


async def test_group_brightness_expands_the_write_and_requires_every_section(hass, lamp) -> None:
    groups = ((1, 2, 3), (4, 5, 6, 7), (8, 9, 10), (11, 12, 13, 14, 15))

    def describe(unit, spec, via, read):
        for item in FAST.describe(unit, spec, via, read):
            if isinstance(item, Sections):
                yield replace(item, brightness=via.set_section_levels.together(*groups))
                continue
            yield item

    model = replace(FAST, describe=describe)
    device = heard(Device(hass, ADDRESS, model))
    await device.refresh()
    try:
        assert await device.submit(SegmentBrightness((3, 8, 9), 37))
        assert [level for level, _ in lamp.segments] == [37] * 3 + [100] * 4 + [37] * 3 + [100] * 5
        initial_baseline = device.state.baseline
        assert initial_baseline is not None

        lamp.ignore_writes = True
        lamp.segments[3] = (55, lamp.segments[3][1])
        assert not await device.submit(SegmentBrightness((4,), 55))
        assert not device.state.field(("level", 7)).confirmed
        assert device.state.baseline is None
        with pytest.raises(ValueError, match="out of range"):
            await device.submit(SegmentBrightness((3, 16), 55))
    finally:
        await device.link.release()


async def test_two_bar_kelvin_uses_fresh_mode_before_segment_confirmation(hass, lamp) -> None:
    model = paced(pair(size=4, page=2), FAST.pacing)
    device = Device(hass, ADDRESS, model)
    device.advertisement(advertisement("1/1"), "Govee_HPAIR_EEFF")
    await device.link.connect()
    notify = lamp.clients[-1].notify
    requested = device.state.request({("colour", 1): 4000})
    device.state.finish(requested)
    notify(frame(QUERY_PREFIX, Domain.colour_mode, 0x15, bytes.fromhex("0000000000")))
    notify(frame(QUERY_PREFIX, Domain.segments, 1, bytes.fromhex("64ffd5a164ffd5a1")))
    assert not device.state.confirmed(requested)

    notify(frame(QUERY_PREFIX, Domain.colour_mode, 0x15, bytes.fromhex("000fa00000")))
    assert not device.state.confirmed(requested)
    notify(frame(QUERY_PREFIX, Domain.segments, 1, bytes.fromhex("64ff000064ff0000")))
    assert device.state.confirmed(requested)
    assert device.state.field(("colour", 1)).observed == 4000

    next_request = device.state.request({("colour", 1): 4000})
    device.state.finish(next_request)
    notify(frame(QUERY_PREFIX, Domain.segments, 1, bytes.fromhex("64ffd5a164ffd5a1")))
    assert not device.state.confirmed(next_request)
    await device.link.release()


async def test_bar_mask_guard_and_paired_kelvin_freshness_coexist(hass) -> None:
    model = replace(COMBINED_PARTS, describe=partial(_combined, kelvin=True))
    device = Device(hass, ADDRESS, model)
    device.advertisement(advertisement("1/1"), "Govee_HPART_EEFF")
    state = device.state
    part = ("part", 0)
    power = state.request({part: False}, guarded={part})
    colour = state.request({("colour", 1): 4000})
    state.require(power, {part: False, ("part", 4): True})
    state.finish(power)
    state.finish(colour)

    state.observe({"mode": ("static", None), ("colour", 1): 4000, part: False, ("part", 4): False})
    assert not state.confirmed(power)
    assert not state.confirmed(colour)
    state.observe({part: False})
    assert not state.confirmed(power)
    state.observe({part: False, ("part", 4): True})
    assert state.confirmed(power)
    state.observe({("colour", 1): 4000})
    assert state.confirmed(colour)
    await device.link.release()


async def test_a_poll_reads_power_until_power_changes_outside(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, SLOW))
    await device.refresh()
    lamp.written.clear()

    await device.refresh()
    assert [data[1] for data in lamp.written] == [Domain.power]

    lamp.power = not lamp.power  # a remote, the lamp's button or a schedule
    lamp.written.clear()
    await device.refresh()
    read = {data[1] for data in lamp.written}
    assert {Domain.power, Domain.brightness, Domain.colour_mode, Domain.segments} <= read
    await device.link.release()


def _power_heartbeat(unit, spec, via, read):
    for item in MODEL.describe(unit, spec, via, read):
        if isinstance(item, Observations):
            yield spec.reports(*(source for source in item.sources if source.name != "polled"))
        else:
            yield item
    yield spec.reports(
        read.polled(every_poll=(Read.POWER,), state=(), segments=()), read.after_power_change(Read.COLOUR_MODE)
    )


async def test_a_power_heartbeat_reads_the_mode_alone_after_power_changes_outside(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, replace(FAST, describe=_power_heartbeat)))
    await device.refresh()
    lamp.written.clear()

    await device.refresh()
    assert [data[1] for data in lamp.written] == [Domain.power]

    for _ in range(2):  # off and back on
        lamp.power = not lamp.power
        lamp.written.clear()
        await device.refresh()
        assert [data[1] for data in lamp.written] == [Domain.power, Domain.colour_mode]
    await device.link.release()


@COMBINED_LAMP
async def test_a_poll_refreshes_external_changes_for_combined_parts(hass, lamp) -> None:
    model = paced(COMBINED_PARTS, replace(COMBINED_PARTS.pacing, state_poll=0, segment_poll=0))
    device = heard(Device(hass, ADDRESS, model))
    await device.refresh()
    lamp.power, lamp.brightness = True, 37
    lamp.written.clear()

    await device.refresh()

    assert {Domain.power, Domain.brightness, Domain.colour_mode, Domain.segments} <= {data[1] for data in lamp.written}
    assert device.state.reported("power") is True
    assert device.state.reported("brightness") == 37
    await device.link.release()


async def test_a_poll_reads_the_segment_pages_when_their_clock_comes_round(hass, lamp) -> None:
    clock = 0.2
    device = heard(Device(hass, ADDRESS, paced(SLOW, replace(SLOW.pacing, segment_poll=clock))))
    await device.refresh()
    lamp.written.clear()

    await device.refresh()
    assert Domain.segments not in {data[1] for data in lamp.written}
    await asyncio.sleep(clock)  # the clock itself is what the poll waits for
    await device.refresh()
    assert Domain.segments in {data[1] for data in lamp.written}
    await device.link.release()


async def test_runtime_trace_distinguishes_timeout_stale_notification_and_matched_ack(
    device, lamp, caplog, monkeypatch
) -> None:
    logger = "custom_components.ha_govee_led_ble"
    caplog.set_level(logging.DEBUG, logger=logger)
    await device.refresh()
    retired = lamp.clients[-1]
    first = device.link.generation
    upload = PaletteDiy(((0, 0),), 50, ((255, 0, 0),), combined=False, code=1)
    lamp.uploads = "unanswered"
    with pytest.raises(UnansweredError):
        await device.submit(upload)
    await device.link.release()
    lamp.uploads = "accepted"
    handle = lamp.handle

    def notify_later(client, data):
        if data[0] == BYTE_INDEX_UPLOAD_PREFIX:
            asyncio.get_running_loop().call_soon(handle, client, data, context=Context())
        else:
            handle(client, data)

    monkeypatch.setattr(lamp, "handle", notify_later)
    assert await device.submit(upload)
    trace = device.link.trace
    unrelated = trace.begin(device.link.generation, "Unrelated")
    try:
        retired.callback(None, bytearray(frame(BYTE_INDEX_UPLOAD_PREFIX, 1, 0)))
        lamp.clients[-1].notify(frame(BYTE_INDEX_UPLOAD_PREFIX, 1, 0))
    finally:
        trace.end(unrelated, device.link.generation, "success")

    def events(generation):
        return [
            record.args
            for record in caplog.records
            if record.name == logger and record.msg == "Runtime trace: %s" and record.args["connection"] == generation
        ]

    timed_out = events(first)
    timeout = next(event for event in timed_out if event["event"] == "wait_ended")
    stale = next(event for event in timed_out if event["event"] == "stale_callback")
    assert timeout["reason"] == "timeout"
    assert stale["sequence"] > timeout["sequence"]
    assert not {"response_hex", "operation", "command", "stage"} & stale.keys()
    matched = events(device.link.generation)
    ack = next(
        index
        for index, event in enumerate(matched)
        if event["event"] == "ack" and event["prefix"] == BYTE_INDEX_UPLOAD_PREFIX
    )
    assert [event["event"] for event in matched[ack - 4 : ack + 1]] == [
        "waiter_armed",
        "write_start",
        "write_return",
        "notification",
        "ack",
    ]
    assert "operation" not in matched[ack - 1]
    assert matched[ack]["matched"] is True
    for field in ("operation", "command", "stage"):
        assert matched[ack][field] == matched[ack - 4][field]
    assert matched[ack]["stage"] == "upload"
    unmatched = next(event for event in matched[ack + 1 :] if event["event"] == "ack" and not event["matched"])
    assert not {"operation", "command", "stage"} & unmatched.keys()
    assert all("operation" not in event for event in matched if event["event"] == "notification")


def test_a_later_success_keeps_the_first_failure() -> None:
    trace = Trace()
    trace.end(trace.begin(1, "Scene"), 1, "rejected")
    failed = trace.snapshot()["first_failure"]
    token = trace.begin(2, "Power")
    trace.failure(2, "wait_ended", "unconfirmed", reason="timeout")
    trace.end(token, 2, "success")
    assert trace.snapshot()["first_failure"] == failed


@pytest.mark.parametrize(
    ("answer", "error"), [("refused", RejectedError), ("unanswered", TimeoutError)], ids=["refused", "unanswered"]
)
async def test_an_upload_the_lamp_does_not_accept_is_never_started(device, lamp, answer, error) -> None:
    await device.refresh()
    lamp.uploads = answer
    before = len(lamp.written)

    with pytest.raises(error):
        await device.submit(PaletteDiy(((0, 0),), 50, ((255, 0, 0),), combined=False, code=1))

    assert lamp.written[before][0] == BYTE_INDEX_UPLOAD_PREFIX
    assert not [data for data in lamp.written[before:] if data[0] == COMMAND_PREFIX]  # the selector never went out
    assert lamp.mode is None
    assert device.state.field("mode").requested is None


async def test_an_upload_ack_may_come_well_after_the_reply_wait(device, lamp) -> None:
    await device.refresh()
    lamp.upload_ack_delay = 0.3
    before = len(lamp.written)
    assert await device.submit(PaletteDiy(((0, 0),), 50, ((255, 0, 0),), combined=False, code=1))
    assert lamp.written[before][0] == BYTE_INDEX_UPLOAD_PREFIX
    assert any(data[0] == COMMAND_PREFIX for data in lamp.written[before:])


@pytest.mark.parametrize("answered", [False, True])
async def test_a_cancelled_upload_ends_the_link_only_while_its_answer_is_owed(device, lamp, answered) -> None:
    await device.refresh()
    lamp.uploads = "unanswered"
    written = asyncio.Event()
    lamp.on_write = lambda data: written.set() if data[:2] == bytes((BYTE_INDEX_UPLOAD_PREFIX, 0xFF)) else None
    palette = 4  # the upload subtype the lamp echoes
    task = asyncio.create_task(device.submit(PaletteDiy(((0, 0),), 50, ((255, 0, 0),), combined=False, code=1)))
    await asyncio.wait_for(written.wait(), 2)
    await asyncio.sleep(0)
    if answered:
        lamp.clients[-1].notify(frame(BYTE_INDEX_UPLOAD_PREFIX, palette, 0))
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert device.link.connected is answered


async def test_an_upload_refused_before_its_first_packet_keeps_the_link(device, lamp, monkeypatch) -> None:
    await device.refresh()
    write = device.link.write

    async def refuse(data: bytes, **kwargs) -> None:
        if data[0] == BYTE_INDEX_UPLOAD_PREFIX:
            raise IdentityChangedError("rules changed")
        await write(data, **kwargs)

    monkeypatch.setattr(device.link, "write", refuse)
    with pytest.raises(IdentityChangedError):
        await device.submit(PaletteDiy(((0, 0),), 50, ((255, 0, 0),), combined=False, code=1))
    assert device.link.connected


async def test_upload_accepted_but_activation_write_failed(hass, lamp, monkeypatch) -> None:
    device = heard(Device(hass, ADDRESS, FAST))
    scene = CatalogueScene("Test", 23, SceneType.GRAFFITI, bytes.fromhex("01000000000000000100000000"))
    monkeypatch.setattr("custom_components.ha_govee_led_ble.models.scenes.scenes", lambda _catalogue: {"test": scene})
    await device.refresh()
    handle = lamp.handle
    sent: list[float] = []

    def fail_activation(client, data: bytes) -> None:
        sent.append(monotonic())
        if data[0] == COMMAND_PREFIX:
            raise BleakError("activation write failed")
        handle(client, data)
        client.notify(frame(QUERY_PREFIX, Domain.colour_mode, 4, 23, 0))
        mode = device.state.field("mode")
        assert mode.observed == mode.requested == ("scene", 23)
        assert not mode.confirmed

    monkeypatch.setattr(lamp, "handle", fail_activation)
    try:
        with pytest.raises(BleakError):
            await device.submit(Scene("test"))
    finally:
        await device.link.release()
    assert len(sent) > 1
    assert not device.state.field("mode").confirmed
    snapshot = device.link.trace.snapshot()
    failure, events = snapshot["first_failure"], snapshot["events"]
    assert isinstance(failure, dict) and isinstance(events, list)
    assert failure["stage"] == "activation"
    assert failure["event"] == "write_error"
    armed = [
        event for event in events if event["event"] == "waiter_armed" and event.get("operation") == failure["operation"]
    ]
    assert [(event["prefix"], event["stage"]) for event in armed] == [
        (BYTE_INDEX_UPLOAD_PREFIX, "upload"),
        (COMMAND_PREFIX, "activation"),
    ]


def timeline(lamp, monkeypatch) -> list[float | int]:
    """Each write's prefix and each requested pause, in order."""
    handle, sleep = lamp.handle, asyncio.sleep
    events: list[float | int] = []

    def write(client, data: bytes) -> None:
        if data[0] != QUERY_PREFIX:
            events.append(data[0])
        handle(client, data)

    async def pause(delay: float) -> None:
        if delay:
            events.append(delay)
        await sleep(delay)

    monkeypatch.setattr(lamp, "handle", write)
    monkeypatch.setattr(asyncio, "sleep", pause)
    return events


async def test_a_music_interval_precedes_every_write_of_the_request(hass, lamp, monkeypatch) -> None:
    def music_interval(unit, spec, via, read):
        for item in MODEL.describe(unit, spec, via, read):
            yield replace(item, before_write_interval=0.02) if isinstance(item, MusicDeclaration) else item

    device = heard(Device(hass, ADDRESS, replace(FAST, describe=music_interval)))
    await device.refresh()
    events = timeline(lamp, monkeypatch)
    try:
        await device.submit(MusicIntent("separation"))
    finally:
        await device.link.release()
    writes = [index for index, event in enumerate(events) if event != 0.02]
    assert len(writes) > 2
    assert all(index and events[index - 1] == 0.02 for index in writes)


async def test_a_scene_interval_precedes_every_write_of_a_scene_upload(hass, lamp, monkeypatch) -> None:
    def scene_interval(unit, spec, via, read):
        for item in MODEL.describe(unit, spec, via, read):
            yield replace(item, before_write_interval=0.02) if isinstance(item, SceneOffer) else item

    device = heard(Device(hass, ADDRESS, replace(FAST, describe=scene_interval)))
    scene = CatalogueScene("Test", 23, SceneType.GRAFFITI, bytes.fromhex("01000000000000000100000000"))
    monkeypatch.setattr("custom_components.ha_govee_led_ble.models.scenes.scenes", lambda _catalogue: {"test": scene})
    await device.refresh()
    events = timeline(lamp, monkeypatch)
    try:
        await device.submit(Scene("test"))
    finally:
        await device.link.release()
    writes = [index for index, event in enumerate(events) if event != 0.02]
    assert len(writes) > 2 and events[writes[-1]] == COMMAND_PREFIX
    assert all(index and events[index - 1] == 0.02 for index in writes)


async def test_a_scene_confirmed_by_its_ack_reads_nothing_back(hass, lamp, monkeypatch) -> None:
    def scenes_confirmed_by_ack(unit, spec, via, read):
        for item in MODEL.describe(unit, spec, via, read):
            yield replace(item, confirm=read.ack) if isinstance(item, SceneOffer) else item

    device = heard(Device(hass, ADDRESS, replace(FAST, describe=scenes_confirmed_by_ack)))
    scenes = {"402": CatalogueScene("402", 402, SceneType.PLAIN, b"")}
    monkeypatch.setattr("custom_components.ha_govee_led_ble.models.scenes.scenes", lambda _catalogue: scenes)
    await device.refresh()
    lamp.written.clear()
    try:
        assert await device.submit(Scene("402"))
    finally:
        await device.link.release()
    assert all(data[0] != QUERY_PREFIX for data in lamp.written)
    mode = device.state.field("mode")
    assert mode.confirmed and device.state.value("mode") == ("scene", 402)


@pytest.mark.parametrize("fragment", [0, 1, 255])
async def test_interrupted_upload_withdraws_unsent_activation(device, lamp, monkeypatch, fragment) -> None:
    scene = CatalogueScene("Test", 23, SceneType.GRAFFITI, bytes([1, *bytes(7), 1, 32]) + bytes(35))
    monkeypatch.setattr("custom_components.ha_govee_led_ble.models.scenes.scenes", lambda _catalogue: {"test": scene})
    await device.refresh()
    handle = lamp.handle
    writes = []

    def interrupt(client, data: bytes) -> None:
        writes.append(data)
        if data[:2] == bytes((BYTE_INDEX_UPLOAD_PREFIX, fragment)):
            raise asyncio.CancelledError
        handle(client, data)

    monkeypatch.setattr(lamp, "handle", interrupt)
    with pytest.raises(asyncio.CancelledError):
        await device.submit(Scene("test"))
    assert all(data[0] != COMMAND_PREFIX for data in writes)
    assert device.state.field("mode").requested is None


async def test_a_refused_graffiti_upload_does_not_start_its_scene(device, lamp, monkeypatch) -> None:
    scene = CatalogueScene("Test", 23, SceneType.GRAFFITI, bytes.fromhex("01000000000000000100000000"))
    monkeypatch.setattr("custom_components.ha_govee_led_ble.models.scenes.scenes", lambda _catalogue: {"test": scene})
    await device.refresh()
    lamp.uploads = "refused"
    lamp.written.clear()
    with pytest.raises(RejectedError):
        await device.submit(Scene("test"))
    assert lamp.written[-1][:2] == b"\xa3\xff"
    assert all(data[0] != COMMAND_PREFIX for data in lamp.written)


@COUNTED_UPLOAD_LAMP
async def test_counted_upload_paces_each_write_and_waits_for_trailer_ack_before_activation(
    hass, lamp, monkeypatch
) -> None:
    device = heard(Device(hass, ADDRESS, COUNTED_UPLOAD_MODEL))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    lamp.uploads = "unanswered"
    handle = lamp.handle
    trailer = asyncio.Event()
    sent: list[tuple[bytes, float]] = []

    def capture(client, data: bytes) -> None:
        sent.append((data, monotonic()))
        handle(client, data)
        if data[:3] == b"\xa1\x02\xff":
            trailer.set()

    monkeypatch.setattr(lamp, "handle", capture)
    started = monotonic()
    task = asyncio.create_task(device.submit(COUNTED_UPLOAD_EFFECT))
    try:
        await asyncio.wait_for(trailer.wait(), 2)
        assert all(data[0] == COUNTED_UPLOAD_PREFIX for data, _ in sent)
        acknowledged = monotonic()
        lamp.clients[-1].notify(frame(0xA1, 0x02, 0, 0xFE))
        assert await task
        writes = [(data, sent_at) for data, sent_at in sent if data[0] in (COUNTED_UPLOAD_PREFIX, COMMAND_PREFIX)]
        assert [data[:3] for data, _ in writes] == [
            b"\xa1\x02\x00",
            b"\xa1\x02\x01",
            b"\xa1\x02\x02",
            b"\xa1\x02\xff",
            b"\x33\x05\x0a",
        ]
        assert writes[-1][0][3:5] == b"\x11\x00"
        clock = [started, *(sent_at for _, sent_at in writes[:-1])]
        assert all(after - before >= 0.120 for before, after in pairwise(clock))
        assert writes[-1][1] - acknowledged >= 0.120
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await device.link.release()


@COUNTED_UPLOAD_LAMP
@pytest.mark.parametrize(
    ("ack", "error"),
    [
        pytest.param(frame(0xA1, 0x02, 1), RejectedError, id="refused"),
        pytest.param(frame(0xA1, 0x03, 0), TimeoutError, id="other-opcode"),
        pytest.param(b"\xa1\x02\x00", TimeoutError, id="short"),
        pytest.param(None, TimeoutError, id="premature-only"),
    ],
)
async def test_counted_upload_invalid_or_premature_acks_do_not_activate_the_item(
    hass, lamp, monkeypatch, ack, error
) -> None:
    device = heard(Device(hass, ADDRESS, COUNTED_UPLOAD_MODEL))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    lamp.uploads = "unanswered"
    lamp.written.clear()
    handle = lamp.handle

    def answer(client, data: bytes) -> None:
        handle(client, data)
        if data[:3] == b"\xa1\x02\x00":
            client.notify(frame(0xA1, 0x02, 0))
        elif data[:3] == b"\xa1\x02\xff" and ack is not None:
            client.notify(ack)

    monkeypatch.setattr(lamp, "handle", answer)
    try:
        with pytest.raises(error):
            await device.submit(COUNTED_UPLOAD_EFFECT)
        assert lamp.written[-1][:3] == b"\xa1\x02\xff"
        assert not any(data[0] == COMMAND_PREFIX for data in lamp.written)
    finally:
        await device.link.release()


@COUNTED_UPLOAD_LAMP
async def test_a_late_counted_upload_ack_cannot_answer_a_later_upload(hass, lamp, monkeypatch) -> None:
    device = heard(Device(hass, ADDRESS, COUNTED_UPLOAD_MODEL))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    lamp.uploads = "unanswered"
    try:
        with pytest.raises(TimeoutError):
            await device.submit(COUNTED_UPLOAD_EFFECT)
        first = lamp.clients[-1]
        assert not device.link.connected  # an unanswered upload ends its link
        first.notify(frame(0xA1, 0x02, 0))  # its acceptance, late

        with pytest.raises(TimeoutError):
            await device.submit(COUNTED_UPLOAD_EFFECT)
        assert lamp.clients[-1] is not first
        assert not any(data[0] == COMMAND_PREFIX for data in lamp.written)
    finally:
        await device.link.release()


@pytest.mark.parametrize("arrives", ["before", "while_waiting"])
@pytest.mark.parametrize("second", [402, 403])
@pytest.mark.parametrize("late_success", [False, True])
async def test_late_scene_verdict_cannot_answer_next_selector(
    device, lamp, monkeypatch, second, late_success, arrives
) -> None:
    scenes = {str(code): CatalogueScene(str(code), code, SceneType.PLAIN, b"") for code in (402, 403)}
    monkeypatch.setattr("custom_components.ha_govee_led_ble.models.scenes.scenes", lambda _catalogue: scenes)
    await device.refresh()
    handle = lamp.handle
    selectors = []
    late = frame(0x33, 5, 0 if late_success else 0xFF)
    own = frame(0x33, 5, 0xFF) if late_success else None

    def answer(client, data: bytes) -> None:
        if data[:2] == b"\x33\x05":
            selectors.append(data)
            if len(selectors) == 1:
                return  # the first verdict comes late
            if own is not None:
                client.notify(own)
                return
        handle(client, data)

    monkeypatch.setattr(lamp, "handle", answer)
    await device.submit(Scene("402"))
    client = lamp.clients[-1]
    await device.submit(Brightness(40))
    if arrives == "before":
        client.notify(late)
    else:
        asyncio.get_running_loop().call_later(FAST.pacing.reply / 2, client.notify, late)
    if late_success:
        with pytest.raises(RejectedError):
            await device.submit(Scene(str(second)))
    else:
        assert await device.submit(Scene(str(second)))
    assert lamp.clients == [client]
    assert len(selectors) == 2


async def test_latest_request_wins(device, lamp) -> None:
    await device.refresh()
    lamp.written.clear()

    confirmed = await asyncio.gather(*(device.submit(Brightness(level)) for level in (10, 20, 30, 40)))

    assert confirmed == [True, False, False, True]
    assert [data[2] for data in lamp.written if data[:2] == b"\x33\x04"] == [10, 40]
    item = device.state.field("brightness")
    assert (item.requested, item.observed, item.confirmed) == (40, 40, True)


@pytest.mark.parametrize("lamp", [sku for sku in MODELS if lamp_for(sku).model.white_bars], indirect=True)
@pytest.mark.parametrize("same_target", [False, True])
async def test_queued_bar_kelvin_coalesces_only_with_matching_rgb_target(hass, lamp, same_target) -> None:
    model = lamp.speaks.model
    bar = model.white_bars[0]
    device = heard(Device(hass, ADDRESS, model.product))
    try:
        await device.refresh()
        before = lamp.segments[1][1]
        rgb_target = bar if same_target else (1,)
        colour = (1, 2, 3)
        _, kelvin_confirmed, _ = await asyncio.gather(
            device.submit(Brightness(40)),
            device.submit(SegmentColourTemp((1,), 3000)),
            device.submit(SegmentColour(((rgb_target, colour),))),
        )

        assert lamp.segments[0][1] == colour
        if same_target:
            assert not kelvin_confirmed
            assert lamp.segments[1][1] == colour
        else:
            assert lamp.segments[1][1] != before
            start = next(i for i, packet in enumerate(lamp.written) if packet[:4] == bytes.fromhex("33051501"))
            reads = [packet[1] for packet in lamp.written[start + 1 :] if packet[0] == QUERY_PREFIX]
            assert reads[:2] == [Domain.colour_mode, Domain.segments]
    finally:
        await device.link.release()


def _proxy_error(code: object) -> BleakError:
    error = BleakError("proxy write failed")
    error.__cause__ = _ProxyError(code)
    return error


class _ProxyError(Exception):
    def __init__(self, code: object) -> None:
        self.error = SimpleNamespace(error=code)


@pytest.mark.parametrize(
    ("where", "error", "stale"),
    [
        pytest.param("notify", BleakError("notify failed"), False, id="notify"),
        pytest.param("write", BleakError("characteristic not found"), False, id="message-only"),
        pytest.param("write", BleakCharacteristicNotFoundError(WRITE_UUID), True, id="missing-characteristic"),
        pytest.param("notify", BleakDBusError("org.bluez.Error.DoesNotExist", []), True, id="missing-object"),
        pytest.param("write", KeyError("org.bluez.GattService1"), True, id="missing-service"),
        pytest.param("write", BleakGATTProtocolError(0x12), True, id="out-of-sync"),
        pytest.param("write", _proxy_error(1), True, id="proxy-invalid-handle"),
        pytest.param("write", _proxy_error(True), False, id="proxy-boolean"),
        pytest.param("write", _proxy_error([]), False, id="proxy-unhashable"),
        pytest.param("write", asyncio.CancelledError(), False, id="cancelled"),
    ],
)
async def test_every_failure_closes_the_client(device, lamp, where, error, stale) -> None:
    await device.refresh()
    await device.link.release()
    lamp.fail[where] = error

    with pytest.raises(type(error)):
        await device.submit(Power(True))

    client = lamp.clients[-1]
    assert not client.connected
    assert client.disconnect_count == 1
    assert not device.link.connected
    assert client.cache_cleared == stale
    assert device.state.field("power").requested is None  # nothing was delivered


@pytest.mark.parametrize(
    ("offered", "confirmed"),
    [
        (("write-without-response",), False),
        (("write", "write-without-response"), False),
        (("write",), True),
    ],
)
async def test_writes_ask_for_confirmation_only_when_the_lamp_takes_no_other_kind(
    device, lamp, offered, confirmed
) -> None:
    lamp.write_properties = offered
    await device.refresh()
    assert await device.submit(Power(True))
    assert set(lamp.clients[-1].confirmed) == {confirmed}
    assert device.link.write_evidence()["response"] is confirmed


@pytest.mark.parametrize("wrong", ["service", "write", "read"])
async def test_the_link_uses_only_the_addresses_the_lamp_states(hass, device, lamp, wrong) -> None:
    connection = device.model.connection
    stated = replace(connection, addresses=replace(connection.addresses, **{wrong: ENCRYPTION_UUID}))
    device = heard(Device(hass, ADDRESS, replace(device.model, connection=stated)))
    with pytest.raises(BleakCharacteristicNotFoundError):
        await device.refresh()
    assert not lamp.written


async def test_stale_service_cleanup_and_late_disconnect_do_not_interrupt_reconnection(device, lamp) -> None:
    await device.refresh()
    retired = lamp.clients[-1]

    async def disconnected(*args, **kwargs):
        retired.lost(retired)
        raise BleakCharacteristicNotFoundError(WRITE_UUID)

    with patch.object(retired, "write_gatt_char", disconnected), pytest.raises(BleakCharacteristicNotFoundError):
        await device.submit(Power(True))
    assert retired.cache_cleared and retired.disconnect_count == 1
    await device.refresh()
    current = lamp.clients[-1]
    retired.lost(retired)
    assert current is not retired and current.connected and not current.cache_cleared
    assert await device.submit(Power(True))


async def test_failed_connect_and_disconnect_leave_the_link_reusable(device, lamp) -> None:
    with (
        patch("homeassistant.components.bluetooth.async_ble_device_from_address", return_value=None),
        pytest.raises(BleakError),
    ):
        await device.refresh()
    assert not lamp.clients
    await device.refresh()
    retired = lamp.clients[-1]
    with patch.object(retired, "disconnect", side_effect=BleakError("already gone")):
        await device.link.release()
    with pytest.raises(BleakError, match="Not connected"):
        await device.link.write(frame(QUERY_PREFIX, Domain.power))
    await device.refresh()
    assert lamp.clients[-1] is not retired and device.link.connected


async def test_dropped_replies_retry_until_the_link_is_retired(device, lamp) -> None:
    lamp.drop[Domain.brightness] = MAX_CONSECUTIVE_MISSES
    await device.refresh()
    assert device.state.field("brightness").observed is not None
    assert device.link.connected
    lamp.drop[Domain.brightness] = MAX_CONSECUTIVE_MISSES + 1
    with pytest.raises(TimeoutError, match="brightness"):
        await device.refresh()
    assert not device.link.connected and not lamp.clients[-1].connected
    assert lamp.clients[-1].disconnect_count == 1


async def test_later_reply_confirms_a_request_whose_evidence_was_lost(device, lamp) -> None:
    await device.refresh()
    lamp.drop[Domain.brightness] = MAX_CONSECUTIVE_MISSES + 1
    await device.submit(Brightness(40))
    assert not device.state.field("brightness").confirmed
    assert not device.link.connected
    await device.refresh()
    item = device.state.field("brightness")
    assert (item.requested, item.confirmed) == (40, True)


@pytest.mark.parametrize("arrives", [True, False])
async def test_the_link_survives_a_late_or_missing_acknowledgement(hass, lamp, arrives) -> None:
    device = heard(Device(hass, ADDRESS, SLOW))
    await device.refresh()
    late = SLOW.pacing.reply * 2
    lamp.ack_delay[Domain.power] = late if arrives else None

    await device.submit(Power(True))
    lamp.ack_delay.clear()
    await asyncio.sleep(late * 2)
    await device.submit(Power(False))

    assert len(lamp.clients) == 1
    assert device.state.field("power").confirmed
    await device.link.release()


async def test_a_late_ack_between_frames_of_one_kind_does_not_abort_the_command(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, SLOW))
    await device.refresh()
    before = len(lamp.written)
    lamp.ack_delay[Domain.colour_mode] = SLOW.pacing.reply * 1.5

    await device.submit(SegmentColour((((1,), (255, 0, 0)), ((2,), (0, 0, 255)))))

    assert sum(data[:2] == bytes((COMMAND_PREFIX, Domain.colour_mode)) for data in lamp.written[before:]) == 2
    assert len(lamp.clients) == 1
    await asyncio.sleep(SLOW.pacing.reply * 2)  # the last acknowledgement arrives
    await device.link.release()


async def test_a_late_read_reply_cannot_answer_the_next_poll(hass, lamp, monkeypatch) -> None:
    """The link stalls for a while; meanwhile the lamp is switched by hand.  Its answers then arrive in order."""
    device = heard(Device(hass, ADDRESS, SLOW))
    await device.refresh()
    client = lamp.clients[-1]
    deliver = client.notify
    loop = asyncio.get_running_loop()
    stall = SLOW.pacing.read

    def resume(queued: list[bytes]) -> None:
        client.notify = deliver
        for n, data in enumerate(queued):
            loop.call_later(stall * 0.2 * n, deliver, data)

    def flip() -> None:
        lamp.power = not lamp.power

    queued: list[bytes] = []
    client.notify = queued.append
    loop.call_later(stall * 0.5, flip)
    loop.call_later(stall * 1.5, resume, queued)
    lamp.written.clear()
    await device.refresh()
    await asyncio.sleep(stall)

    assert device.state.reported("power") is lamp.power
    assert {Domain.brightness, Domain.colour_mode} <= {data[1] for data in lamp.written}  # the poll saw the change
    await device.link.release()


@pytest.mark.parametrize("late", [False, True], ids=["missing", "late"])
@pytest.mark.parametrize("during", ["reply", "settlement"])
async def test_power_runs_before_a_poll_retries(hass, lamp, monkeypatch, late, during) -> None:
    device = heard(Device(hass, ADDRESS, FAST))
    lamp.power = False
    try:
        await device.refresh()
        lamp.written.clear()
        poll_sent = asyncio.Event()
        poll_timed_out = asyncio.Event()
        handle = lamp.handle
        failure = device.link.trace.failure
        power_query = bytes((QUERY_PREFIX, Domain.power))
        power_write = bytes((COMMAND_PREFIX, Domain.power))

        def delay_poll_reply(client, data):
            if not poll_sent.is_set() and data.startswith(power_query):
                lamp.written.append(data)
                poll_sent.set()
                return
            handle(client, data)
            if late and data.startswith(power_write):
                client.notify(frame(QUERY_PREFIX, Domain.power, 0))

        def record_failure(connection, event, outcome, error=None, **fields):
            if event == "wait_ended" and fields.get("reason") == "timeout":
                poll_timed_out.set()
            failure(connection, event, outcome, error, **fields)

        with monkeypatch.context() as patches:
            patches.setattr(lamp, "handle", delay_poll_reply)
            patches.setattr(device.link.trace, "failure", record_failure)
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(device.refresh())
                ready = poll_sent if during == "reply" else poll_timed_out
                await asyncio.wait_for(ready.wait(), 1)
                command = tasks.create_task(device.submit(Power(True)))

        assert command.result()
        assert [packet[:2] for packet in lamp.written] == [power_query, power_write, power_query]
        assert lamp.power and device.state.reported("power") is True
        assert len(lamp.clients) == 1 and device.link.connected

        lamp.written.clear()
        await device.refresh()
        assert queries(lamp, Domain.colour_mode) == 1
        assert queries(lamp, Domain.brightness) == 1
    finally:
        await device.link.release()


async def test_an_unconfirmed_write_reads_everything_at_the_next_poll(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, SLOW))
    await device.refresh()
    lamp.ignore_writes = True
    assert not await device.submit(Brightness(40))
    lamp.written.clear()

    await device.refresh()

    assert {Domain.power, Domain.brightness, Domain.colour_mode} <= {data[1] for data in lamp.written}
    assert len(lamp.clients) == 1
    await device.link.release()


async def test_an_outside_power_change_is_still_refreshed_after_the_poll_yields(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, SLOW))
    try:
        await device.refresh()
        lamp.written.clear()
        lamp.drop[Domain.power] = 1
        async with lamp.pause_poll(device):
            queued = asyncio.create_task(device.submit(Brightness(40)))
            await asyncio.sleep(0)  # let the command queue while the poll owns the GATT write
            assert not lamp.written

        assert await queued
        assert queries(lamp, Domain.colour_mode) == 0
        lamp.power = not lamp.power
        lamp.clients[-1].notify(frame(QUERY_PREFIX, Domain.power, lamp.power))
        lamp.written.clear()
        await device.refresh()
        assert queries(lamp, Domain.colour_mode) == 1
        assert len(lamp.clients) == 1 and device.link.connected
    finally:
        await device.link.release()


async def test_an_answer_owed_on_a_released_link_does_not_delay_the_next(hass, lamp) -> None:
    pacing = replace(SLOW.pacing, reply=0.5)
    device = heard(Device(hass, ADDRESS, paced(SLOW, pacing)))
    await device.refresh()
    lamp.ack_delay[Domain.power] = None
    await device.submit(Power(True))
    lamp.ack_delay.clear()
    await device.link.release()

    loop = asyncio.get_running_loop()
    started = loop.time()
    await device.submit(Power(False))

    assert len(lamp.clients) == 2
    assert loop.time() - started < pacing.reply / 2  # no wait for an answer the closed link can never bring
    await device.link.release()


async def test_a_poll_asks_again_for_identity_missing_on_an_open_link(device, lamp) -> None:
    await device.refresh()
    device.identity.firmware = None
    lamp.written.clear()

    await device.refresh()

    assert not device.identity.missing and len(lamp.clients) == 1
    assert queries(lamp, Domain.colour_mode) == 1


async def test_a_command_refused_on_a_new_link_still_reads_the_state(hass, device, lamp, monkeypatch) -> None:
    await device.refresh()
    await device.link.release()
    lamp.written.clear()
    write = device.link.write

    async def refuse(data: bytes, **kwargs) -> None:
        if data[0] == COMMAND_PREFIX:
            raise IdentityChangedError("rules changed")
        await write(data, **kwargs)

    monkeypatch.setattr(device.link, "write", refuse)
    with pytest.raises(IdentityChangedError):
        await device.submit(Power(True))
    await hass.async_block_till_done()

    assert device.link.connected
    assert queries(lamp, Domain.colour_mode) == 1


async def test_a_reconnect_reads_identity_before_the_command_and_state_after(hass, device, lamp) -> None:
    await device.refresh()
    assert queries(lamp, Domain.firmware) == 1
    first = device.connection_evidence()
    assert first and "power" in first["field_revisions"]
    await device.refresh()
    assert queries(lamp, Domain.firmware) == 1
    await device.link.release()
    assert device.connection_evidence() is None
    lamp.versions[Domain.firmware] = b"1.09.00"  # updated while disconnected
    before = len(lamp.written)

    await device.submit(Power(True))
    await device.submit(Brightness(40))

    assert not any(item.pending for item in device.state.fields.values())
    sent = [data[:2].hex() for data in lamp.written[before:]]
    assert sent.index("aa06") < sent.index("3301")  # the lamp's identity is read before the command is built
    assert device.identity.firmware == "1.09.00"
    current = device.connection_evidence()
    assert current and current["generation"] != first["generation"]
    assert current["identity_replies"][Read.FIRMWARE] == "1.09.00"
    assert "aaa5" not in sent  # the call returned before state recovery finished
    await hass.async_block_till_done()
    sent = [data[:2].hex() for data in lamp.written[before:]]
    assert sent.index("3301") < sent.index("3304") < sent.index("aaa5")
    assert sent.count("aa06") == 1  # identity is read once per connection
    assert queries(lamp, Domain.firmware) == 2


async def test_an_unreadable_version_reads_as_0(device, lamp) -> None:
    lamp.versions[Domain.firmware] = b"1.xx.00"
    await device.refresh()
    assert device.identity.missing == []
    assert queries(lamp, Domain.firmware) == 1


@COUNTED_LAMP
async def test_reconnect_needs_a_valid_installed_count_before_a_mask_write(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, COUNTED))
    try:
        await device.refresh()
        await device.link.release()
        lamp.written.clear()
        lamp.drop[Domain.physical_ic_count] = MAX_CONSECUTIVE_MISSES + 1

        with pytest.raises(TimeoutError, match="physical ic count"):
            await device.submit(Colour((1, 2, 3)))

        assert queries(lamp, Domain.physical_ic_count) == MAX_CONSECUTIVE_MISSES + 1
        assert not any(data[0] == COMMAND_PREFIX for data in lamp.written)
        assert not device.link.connected

        lamp.versions[Domain.physical_ic_count] = (12).to_bytes(2)
        lamp.segments = lamp.segments[:6]
        assert await device.submit(Colour((1, 2, 3)))
        with pytest.raises(ValueError, match="segment 10 out of range"):
            await device.submit(SegmentColour((((10,), (4, 5, 6)),)))
        assert [data[12:14] for data in lamp.written if data[:4] == b"\x33\x05\x15\x01"] == [b"\x3f\x00"]
    finally:
        await device.link.release()


@FIXED_COUNTED_LAMP
async def test_fixed_sections_observe_both_count_directions_against_factory_geometry(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, FIXED_COUNTED))
    try:
        assert device.identity.missing == ["firmware version", "hardware version", "installed light count"]
        await device.refresh()
        for count in (37, 45, 13, 50):
            lamp.versions[Domain.physical_ic_count] = count.to_bytes(2)
            assert await device.submit(Query(Read.PHYSICAL_IC_COUNT))
            current = device.identity.current
            assert (current.segments, current.lights) == (14, count)
            assert current.music == Music(
                strip_music(count),
                sensitivity_min=0,
                sensitivity_max=99,
                sensitivity_start=99,
                carry=CarryOver(
                    sensitivity=False,
                    style=NO_EFFECT,
                    colour_mode=NO_EFFECT,
                    colour=NO_EFFECT,
                    colour_under_automatic=False,
                ),
                start_mode="energetic",
                upload_reply="status",
            )
            assert current.layered_presets[0].layers[1].selection == QuantitySelection(count // 5, continuous=True)

        lamp.versions[Domain.firmware] = b"0.99.00"
        assert await device.submit(Query(Read.FIRMWARE))
        assert device.identity.firmware == "0.99.00"
        assert device.identity.factory_geometry().lights == 30
        lamp.versions[Domain.physical_ic_count] = (31).to_bytes(2)
        await device.submit(Query(Read.PHYSICAL_IC_COUNT))
        assert device.identity.physical_ic_count == 30
    finally:
        await device.link.release()


@FIXED_COUNTED_LAMP
async def test_fixed_sections_reject_invalid_count_before_identity_is_ready(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, FIXED_COUNTED))
    lamp.drop[Domain.physical_ic_count] = MAX_CONSECUTIVE_MISSES + 1
    try:
        with pytest.raises(TimeoutError, match="physical ic count"):
            await device.refresh()
        assert device.identity.physical_ic_count is None
        assert device.identity.missing == ["installed light count"]
        assert not any(data[0] == COMMAND_PREFIX for data in lamp.written)
    finally:
        await device.link.release()


@pytest.mark.parametrize(
    "lamp",
    [
        Speaks(
            resolve_for(replace(COUNTED, describe=partial(_counted, capacity=19))),
            "synthetic",
            b"1.00.00",
            b"1.00.00",
            "segments",
            3,
            lights=15,
        )
    ],
    indirect=True,
)
async def test_dynamic_sections_keep_factory_count_below_section_product(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, lamp.speaks.model.product))
    try:
        await device.refresh()
        lamp.versions[Domain.physical_ic_count] = (20).to_bytes(2)
        await device.submit(Query(Read.PHYSICAL_IC_COUNT))
        assert (device.identity.current.lights, device.identity.current.segments) == (19, 10)

        lamp.versions[Domain.physical_ic_count] = (19).to_bytes(2)
        await device.submit(Query(Read.PHYSICAL_IC_COUNT))
        assert (device.identity.current.lights, device.identity.current.segments) == (19, 10)
    finally:
        await device.link.release()


@COUNTED_LAMP
async def test_cancelled_installed_count_read_retires_the_subscription(hass, lamp, monkeypatch) -> None:
    device = heard(Device(hass, ADDRESS, COUNTED))
    try:
        await device.refresh()
        await device.link.release()
        lamp.written.clear()
        queried = asyncio.Event()
        reply = lamp.query_reply

        def notify_count_read(domain, group):
            if domain == Domain.physical_ic_count:
                queried.set()
                return None
            return reply(domain, group)

        monkeypatch.setattr(lamp, "query_reply", notify_count_read)
        refresh = asyncio.create_task(device.refresh())
        await asyncio.wait_for(queried.wait(), 1)
        refresh.cancel()
        with pytest.raises(asyncio.CancelledError):
            await refresh

        assert not device.link.connected
        with pytest.raises(TimeoutError, match="physical ic count"):
            await device.submit(Colour((1, 2, 3)))
        assert not any(data[0] == COMMAND_PREFIX for data in lamp.written)
    finally:
        await device.link.release()


@COUNTED_LAMP
async def test_queued_masks_use_the_confirmed_calibration_on_an_open_link(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, COUNTED))
    try:
        await device.refresh()
        client = lamp.clients[-1]
        lamp.written.clear()
        lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
        calibration = asyncio.create_task(device.submit(SetLightCount(12)))
        await asyncio.wait_for(lamp.write_started.wait(), 1)

        async def queued(intent: Colour | SegmentColour, started: asyncio.Event) -> bool:
            started.set()
            return await device.submit(intent)

        whole_started, section_started = asyncio.Event(), asyncio.Event()
        whole = asyncio.create_task(queued(Colour((1, 2, 3)), whole_started))
        section = asyncio.create_task(queued(SegmentColour((((10,), (4, 5, 6)),)), section_started))
        await asyncio.wait_for(asyncio.gather(whole_started.wait(), section_started.wait()), 1)
        lamp.write_gate.set()

        calibrated, painted, refused = await asyncio.gather(calibration, whole, section, return_exceptions=True)
        assert calibrated is True
        assert painted is True
        assert [data[12:14] for data in lamp.written if data[:4] == b"\x33\x05\x15\x01"] == [b"\x3f\x00"]
        assert isinstance(refused, ValueError)
        assert lamp.clients == [client] and client.connected
    finally:
        await device.link.release()


BRIGHTNESS_QUERY = bytes([QUERY_PREFIX, Domain.brightness])
POWER_COMMAND = bytes([COMMAND_PREFIX, 0x01])


def _queries(lamp) -> list[bytes]:
    return [data[:2] for data in lamp.written if data[0] == QUERY_PREFIX]


@pytest.mark.parametrize("silent", [False, True], ids=["answered", "silent"])
@pytest.mark.parametrize("reading", ["refresh", "after_command"])
async def test_a_command_goes_ahead_of_the_reads_on_a_new_link(hass, lamp, reading: str, silent: bool) -> None:
    device = heard(Device(hass, ADDRESS, paced(MODEL, SLOW.pacing)))
    commands: list[asyncio.Task[bool]] = []

    def queue_a_command(data: bytes) -> None:
        if data[:2] == BRIGHTNESS_QUERY and not commands:
            commands.append(asyncio.create_task(device.submit(Power(False))))

    lamp.drop = {Domain.brightness: int(silent)}
    lamp.on_write = queue_a_command
    try:
        if reading == "refresh":
            await device.refresh()
        else:
            await device.submit(Power(True))
            await hass.async_block_till_done()
        assert await commands[0]
        await hass.async_block_till_done()

        asked = next(n for n, data in enumerate(lamp.written) if data[:2] == BRIGHTNESS_QUERY)
        assert lamp.written[asked + 1][:2] == bytes([COMMAND_PREFIX, 0x01])
        later = [data[:2] for data in lamp.written[asked + 2 :]]
        assert BRIGHTNESS_QUERY in later and bytes([QUERY_PREFIX, Domain.segments]) in later
        assert device.state.reported("brightness") == lamp.brightness
        assert len(lamp.clients) == 1
    finally:
        await device.link.release()


async def test_reads_resume_after_each_queued_command(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, paced(MODEL, SLOW.pacing)))
    commands: list[asyncio.Task[bool]] = []

    def queue_commands(data: bytes) -> None:
        if data[:2] == BRIGHTNESS_QUERY and len(commands) < 3:
            commands.append(asyncio.create_task(device.submit(Power(len(commands) % 2 == 0))))

    lamp.on_write = queue_commands
    try:
        await device.refresh()
        await hass.async_block_till_done()
        assert len(commands) == 3 and all([await command for command in commands])
        assert _queries(lamp).count(BRIGHTNESS_QUERY) == len(commands) + 1
        assert bytes([QUERY_PREFIX, Domain.segments]) in _queries(lamp)
    finally:
        await device.link.release()


async def test_reads_left_by_a_command_do_not_reopen_a_lost_link(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, paced(MODEL, SLOW.pacing)))
    commands: list[asyncio.Task[bool]] = []

    def queue_then_lose(data: bytes) -> None:
        if data[:2] == BRIGHTNESS_QUERY and not commands:
            commands.append(asyncio.create_task(device.submit(Power(False))))
        elif data[0] == COMMAND_PREFIX:
            lamp.clients[-1].lost(lamp.clients[-1])

    lamp.on_write = queue_then_lose
    try:
        await device.refresh()
        with pytest.raises(BleakError):
            await commands[0]
        await hass.async_block_till_done()
        assert len(lamp.clients) == 1
    finally:
        await device.link.release()


async def test_an_explicit_read_finishes_before_a_queued_command(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, paced(MODEL, SLOW.pacing)))
    commands: list[asyncio.Task[bool]] = []

    def queue_a_command(data: bytes) -> None:
        if data[:2] == BRIGHTNESS_QUERY and not commands:
            commands.append(asyncio.create_task(device.submit(Power(False))))

    lamp.on_write = queue_a_command
    try:
        await device.refresh(give_way=False)
        assert await commands[0]
        written = [data[:2] for data in lamp.written]
        command = written.index(bytes([COMMAND_PREFIX, 0x01]))
        assert bytes([QUERY_PREFIX, Domain.segments]) in written[:command]
    finally:
        await device.link.release()


@pytest.mark.parametrize("due", ["everything", "routine"])
async def test_a_check_on_an_open_released_link_gives_way(hass, lamp, due: str) -> None:
    device = heard(Device(hass, ADDRESS, paced(MODEL, replace(SLOW.pacing, state_poll=0))))  # brightness always due
    await device.refresh()
    if due == "everything":
        device.commands.power_changed_outside()
    commands: list[asyncio.Task[bool]] = []

    def queue_a_command(data: bytes) -> None:
        if data[:2] == BRIGHTNESS_QUERY and not commands:
            commands.append(asyncio.create_task(device.submit(Power(False))))

    lamp.drop = {Domain.brightness: 1}
    lamp.on_write = queue_a_command
    mark = len(lamp.written)

    try:
        await device.refresh()

        assert await commands[0]
        written = [data[:2] for data in lamp.written[mark:]]
        assert written[written.index(BRIGHTNESS_QUERY) + 1] == POWER_COMMAND
        assert len(lamp.clients) == 1
    finally:
        await device.link.release()


@pytest.mark.parametrize("link", ["new", "open"])
async def test_reads_that_give_way_do_not_settle_an_unconfirmed_request(device, lamp, link: str) -> None:
    await device.refresh()
    lamp.ignore_writes = True
    assert not await device.submit(Brightness(40))
    lamp.ignore_writes = False
    if link == "new":
        await device.link.release()
    else:
        device.commands.power_changed_outside()
    commands: list[asyncio.Task[bool]] = []

    def queue_a_command(data: bytes) -> None:
        if data[:2] == BRIGHTNESS_QUERY and not commands:
            commands.append(asyncio.create_task(device.submit(Power(False))))

    lamp.on_write = queue_a_command

    await device.refresh()

    assert device.state.field("brightness").requested == 40  # settled only by a pass that read everything
    assert await commands[0]


async def test_a_command_cancelled_as_the_reads_wake_does_not_stall_them(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, paced(MODEL, SLOW.pacing)))
    commands: list[asyncio.Task[bool]] = []
    record, passes = device.link.trace.record, []

    def bounded(connection: int, event: str, **fields):
        if event == "poll_yielded":
            passes.append(event)
            assert len(passes) < 10, "the reads give way without ever letting the cancelled request leave"
        return record(connection, event, **fields)

    def answer_and_cancel() -> None:
        reply = lamp.query_reply(Domain.brightness, 0)
        assert reply is not None
        lamp.clients[-1].notify(reply)
        commands[0].cancel()

    def queue_then_cancel(data: bytes) -> None:
        if data[:2] == BRIGHTNESS_QUERY and not commands:
            commands.append(asyncio.create_task(device.submit(Power(False))))
            asyncio.get_running_loop().call_soon(answer_and_cancel)

    lamp.drop = {Domain.brightness: 1}  # only the reply sent with the cancel arrives
    lamp.on_write = queue_then_cancel
    try:
        with patch.object(device.link.trace, "record", bounded):
            await device.submit(Power(True))
            await hass.async_block_till_done()
        with pytest.raises(asyncio.CancelledError):
            await commands[0]
        assert bytes([QUERY_PREFIX, Domain.segments]) in _queries(lamp)
    finally:
        await device.link.release()


def _refusing(lamp, error: BaseException, times: int, opcode: bytes):
    """A write that fails `times` times for frames starting `opcode`, and records each attempt at them."""
    send, attempts = FakeClient.write_gatt_char, []

    async def write(client, characteristic, data, response=False):
        if bytes(data[:2]) == opcode:
            attempts.append(bytes(data))
            if len(attempts) <= times:
                raise error
        await send(client, characteristic, data, response)

    return patch.object(FakeClient, "write_gatt_char", write), attempts


FIRMWARE_QUERY = bytes([QUERY_PREFIX, Domain.firmware])


@pytest.mark.parametrize(
    "refusal", [BleakError("refused"), BleakDBusError("org.bluez.Error.Failed", [])], ids=["plain", "bluez"]
)
async def test_a_send_refused_on_a_live_link_is_sent_again(device, lamp, refusal: BleakError) -> None:
    await device.refresh()
    refuse, attempts = _refusing(lamp, refusal, 2, POWER_COMMAND)
    mark = len(lamp.written)

    with refuse:
        assert await device.submit(Power(True))

    assert len(attempts) == 3 and len(set(attempts)) == 1
    assert [data[:2] for data in lamp.written[mark:]].count(POWER_COMMAND) == 1


@pytest.mark.parametrize("opcode", [POWER_COMMAND, FIRMWARE_QUERY], ids=["command", "read"])
async def test_a_send_always_refused_fails_after_its_resends(device, lamp, opcode: bytes) -> None:
    refuse, attempts = _refusing(lamp, BleakError("refused"), sys.maxsize, opcode)

    with refuse, pytest.raises(BleakError, match="refused"):
        await device.submit(Power(True))

    assert len(attempts) == 4
    assert not device.link.connected


async def test_a_refusal_for_a_stale_service_cache_is_not_resent(device, lamp) -> None:
    await device.refresh()
    refuse, attempts = _refusing(lamp, BleakCharacteristicNotFoundError(WRITE_UUID), sys.maxsize, POWER_COMMAND)

    with refuse, pytest.raises(BleakCharacteristicNotFoundError):
        await device.submit(Power(True))

    assert len(attempts) == 1


async def test_a_resend_stops_when_the_link_changes_while_it_waits(device, lamp) -> None:
    await device.refresh()
    send, attempts = FakeClient.write_gatt_char, []

    async def refuse_as_the_link_drops(client, characteristic, data, response=False):
        if bytes(data[:2]) != POWER_COMMAND:
            return await send(client, characteristic, data, response)
        attempts.append(data)
        asyncio.get_running_loop().call_soon(client.lost, client)  # during the wait before the resend
        raise BleakError("refused")

    with patch.object(FakeClient, "write_gatt_char", refuse_as_the_link_drops), pytest.raises(BleakError):
        await device.submit(Power(True))

    assert len(attempts) == 1


@pytest.mark.parametrize("failure", ["timeout", "disconnect", "no_reply"])
async def test_a_send_that_may_have_arrived_is_not_repeated(device, lamp, failure: str) -> None:
    await device.refresh()
    send, attempts = FakeClient.write_gatt_char, []

    async def write(client, characteristic, data, response=False):
        if bytes(data[:2]) != POWER_COMMAND:
            return await send(client, characteristic, data, response)
        attempts.append(data)
        if failure == "timeout":
            raise TimeoutError
        if failure == "no_reply":  # the link stays up
            raise BleakDBusError("org.freedesktop.DBus.Error.NoReply", [])
        client.connected = False
        raise BleakError("gone")

    with patch.object(FakeClient, "write_gatt_char", write), pytest.raises((BleakError, TimeoutError)):
        await device.submit(Power(True))

    assert len(attempts) == 1


@pytest.mark.parametrize("stuck", ["start_notify", "write_gatt_char"])
async def test_a_stuck_send_frees_the_light_for_the_next_command(device, lamp, stuck: str) -> None:
    await device.refresh()
    await device.link.release()
    send = getattr(FakeClient, stuck)
    hung: list[FakeClient] = []

    async def hang_once(client, *args, **kwargs):
        if not hung:
            hung.append(client)
            await asyncio.get_running_loop().create_future()
        await send(client, *args, **kwargs)

    with (
        patch.object(FakeClient, stuck, hang_once),
        patch("custom_components.ha_govee_led_ble.runtime.link.GATT_TIMEOUT", 0.05),
    ):
        async with asyncio.timeout(2):
            with pytest.raises(TimeoutError):
                await device.submit(Power(True))
            assert await device.submit(Power(True))
    assert not hung[0].connected
