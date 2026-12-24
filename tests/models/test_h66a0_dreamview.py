"""Existing-group controls use setting-correlated acknowledgement and fresh position readback."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import DREAMVIEW_READS, Pacing, Read
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.status import decode
from tests.fake_lamp import ADDRESS, Domain, Speaks, frame

PRODUCT = MODELS["H66A0"]

SPEAKS = Speaks(
    PRODUCT.resolve(), "H66A0_EEFF", b"1.00.01", b"3.05.01", "segments", 4, wifi=(b"1.00.01", b"6.01.01"), lights=14
)


@pytest.mark.parametrize("lamp", [SPEAKS], indirect=True)
async def test_existing_group_reads_writes_and_target_evidence(hass, lamp, monkeypatch):
    device = Device(
        hass, ADDRESS, replace(PRODUCT, connection=replace(PRODUCT.connection, pacing=Pacing(reply=0.03, read=0.03)))
    )
    handle = lamp.handle
    wire = []

    def record(client, raw):
        wire.append(raw)
        handle(client, raw)

    monkeypatch.setattr(lamp, "handle", record)
    try:
        for read in DREAMVIEW_READS:
            assert await device.submit(intents.Query(read))
        assert not any(raw[:2] == b"\x33\x60" for raw in wire)
        for setting, action, payload in (
            (1, intents.DreamviewSwitch(True), [1, 1]),
            (3, intents.DreamviewMemberBrightness(0, 62), [62, 0]),
            (4, intents.DreamviewSameBrightness(True), [1]),
            (9, intents.DreamviewSaturation(45), [45]),
            (10, intents.DreamviewSample("part", "movie"), [1, 1]),
            (11, intents.DreamviewSound(True, 37), [1, 37]),
        ):
            wire.clear()
            assert await device.submit(action)
            write = wire.index(frame(0x33, 0x60, setting, *payload))
            assert frame(0xAA, 0x60, setting, *([1] if setting == 1 else [])) in wire[write + 1 :]
        lamp.ignore_writes = True
        lamp.dreamview[Domain.dreamview_brightness] = bytes([20, 62])
        assert not await device.submit(intents.DreamviewMemberBrightness(0, 62))
        assert not device.state.field(("dreamview_brightness", 0)).confirmed
        lamp.dreamview[Domain.dreamview_members] = bytes([1, 2] * 5)
        assert await device.submit(intents.Query(Read.DREAMVIEW_MEMBERS))
        wire.clear()
        for unsupported in (intents.DreamviewMemberBrightness(1, 62), intents.DreamviewMemberConnection(0, True)):
            with pytest.raises(ValueError, match="no evidenced"):
                await device.submit(unsupported)
        assert not any(raw[:2] == b"\x33\x60" for raw in wire)
    finally:
        await device.release()


@pytest.mark.parametrize("lamp", [SPEAKS], indirect=True)
@pytest.mark.parametrize("matching", [None, 1, 0])
async def test_only_matching_setting_ack_can_start_readback(hass, lamp, monkeypatch, matching):
    device = Device(
        hass, ADDRESS, replace(PRODUCT, connection=replace(PRODUCT.connection, pacing=Pacing(reply=0.03, read=0.03)))
    )
    handle = lamp.handle
    writes = []

    def answer(client, raw):
        if raw[:3] == b"\x33\x60\x09":
            writes.append(raw)
            client.notify(frame(0x33, 0x60, 4, 1))
            if matching is not None:
                client.notify(frame(0x33, 0x60, 9, matching))
            return
        handle(client, raw)

    monkeypatch.setattr(lamp, "handle", answer)
    lamp.dreamview[Domain.dreamview_saturation] = bytes([41])
    try:
        action = intents.DreamviewSaturation(41)
        if matching == 0:
            assert await device.submit(action)
        else:
            with pytest.raises(UnansweredError if matching is None else RejectedError):
                await device.submit(action)
        assert writes == [frame(0x33, 0x60, 9, 41)]
    finally:
        await device.release()


@pytest.mark.parametrize("lamp", [SPEAKS], indirect=True)
async def test_late_same_selector_ack_cannot_confirm_retry(hass, lamp, monkeypatch):
    device = Device(
        hass, ADDRESS, replace(PRODUCT, connection=replace(PRODUCT.connection, pacing=Pacing(reply=0.03, read=0.03)))
    )
    handle = lamp.handle
    writes = []

    def answer(client, raw):
        if raw[:3] == b"\x33\x60\x09":
            writes.append(raw)
            return
        handle(client, raw)

    monkeypatch.setattr(lamp, "handle", answer)
    lamp.dreamview[Domain.dreamview_saturation] = bytes([41])
    try:
        with pytest.raises(UnansweredError, match="DreamView setting"):
            await device.submit(intents.DreamviewSaturation(41))
        lamp.clients[-1].notify(frame(0x33, 0x60, 9, 0))  # the first write's acknowledgement, late
        with pytest.raises(UnansweredError, match="DreamView setting"):
            await device.submit(intents.DreamviewSaturation(41))
        assert len(writes) == 2
        assert len(lamp.clients) == 1
        assert frame(0xAA, 0x60, 9) not in lamp.written
    finally:
        await device.release()


@pytest.mark.parametrize("lamp", [SPEAKS], indirect=True)
async def test_old_observation_and_other_setting_reply_do_not_confirm(hass, lamp, monkeypatch):
    device = Device(
        hass, ADDRESS, replace(PRODUCT, connection=replace(PRODUCT.connection, pacing=Pacing(reply=0.03, read=0.01)))
    )
    action = intents.DreamviewSaturation(41)
    handle = lamp.handle
    try:
        assert await device.submit(action)

        def answer(client, raw):
            if raw[:3] == b"\xaa\x60\x09":
                client.notify(frame(0xAA, 0x60, 3, 41))
                return
            handle(client, raw)

        monkeypatch.setattr(lamp, "handle", answer)
        assert not await device.submit(action)
        assert not device.state.field("dreamview_saturation").confirmed
    finally:
        await device.release()


def test_unknown_selector_and_damaged_frames_are_not_replies():
    valid = frame(0xAA, 0x60, 9, 41)
    for invalid in (valid[:-1], valid[:-1] + bytes([valid[-1] ^ 1]), frame(0xAA, 0x60, 13)):
        assert decode(SPEAKS.model, invalid) is None
