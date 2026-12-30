"""Optional identity grants only the writes supported on this connection."""

import asyncio
from dataclasses import replace

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.models.h66a0.video import CALIBRATE_WHITE_BALANCE, OWN_WITH_CALIBRATION
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read, exactly_one
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import BlackBorder, RunAction, VideoIntent
from tests.fake_lamp import ADDRESS, Domain, frame, heard, lamp_for
from tests.lamps import HVIDEO
from tests.lamps.connection import PACING

PACING = replace(PACING, reply=0.05, read=0.05)
PICTURE = MODELS["H6099"]


def _calibration(unit, spec, via, read):
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.light(
        power=via.power,
        confirm_rgb=None,
        confirm_white=None,
        brightness=via.percent(confirm=read.ack),
        confirm_power=read.power,
        power_is_on=exactly_one,
    )
    if unit.wifi_hardware.one_of("6.01.00") and unit.wifi_firmware.below("1.00.22"):
        yield spec.actions(CALIBRATE_WHITE_BALANCE)
        yield OWN_WITH_CALIBRATION
    yield spec.reports(
        read.on_connect(Read.POWER),
        read.polled(every_poll=(Read.POWER,), state=(), segments=()),
    )


CALIBRATION = replace(HVIDEO, describe=_calibration, connection=replace(HVIDEO.connection, pacing=PACING))
START = frame(0x33, 0xA9, 0x12)


@pytest.mark.parametrize(
    ("lamp", "video"),
    [
        ("H6097", bytes([0, 0, 8, 45, 1, 2, 28])),
        ("H6099", bytes([0, 0, 8, 45, 1, 2, 28])),
        ("H6199", bytes([0, 0, 1, 30, 0, 40, 70])),
        ("H605C", bytes.fromhex("0001003200320064646464")),
        ("H66A0", bytes([0, 0, 8, 45, 1, 2, 28])),
    ],
    indirect=["lamp"],
)
async def test_camera_status_follows_fresh_mode_and_survives_reconnect(
    hass, lamp, setup_entry, quick_reads, video
) -> None:
    lamp.white_balance_position = bytes([50])
    lamp.mode = None
    lamp.drop[Domain.camera_status] = 100
    entry = await setup_entry(lamp.speaks.model.sku)
    assert entry.state is ConfigEntryState.LOADED
    sensor = next(
        row.entity_id
        for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if row.translation_key == "camera_status"
    )
    assert hass.states.get(sensor).state == "unknown"
    query = frame(0xAA, Domain.camera_status)
    assert query not in lamp.written

    device = entry.runtime_data.device
    lamp.drop[Domain.camera_status] = 0
    lamp.mode = video
    await device.link.release()
    await entry.runtime_data.async_refresh()
    assert lamp.written.count(query) == 1
    assert hass.states.get(sensor).state == "healthy"

    lamp.mode = None
    lamp.drop[Domain.camera_status] = 100
    await device.link.release()
    await entry.runtime_data.async_refresh()
    assert entry.runtime_data.last_update_success
    assert lamp.written.count(query) == 1
    assert hass.states.get(sensor).state == "healthy"


@pytest.mark.parametrize("lamp", [lamp_for("H6097"), lamp_for("H6099")], indirect=True)
@pytest.mark.parametrize("raw", [8, 9, 10, 127, 128])
async def test_partial_video_edit_uses_signed_capture_policy(hass, lamp, raw) -> None:
    model = lamp.speaks.model
    device = heard(Device(hass, ADDRESS, model.product))
    expected = 9 if raw == 9 or (model.sku == "H6097" and raw in (10, 127)) else 8
    try:
        lamp.mode = bytes([0, 0, raw, 45, 1, 2, 28])
        assert await device.submit(VideoIntent("movie", saturation=70))
        assert lamp.mode == bytes([0, 0, expected, 70, 1, 2, 28])
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", [lamp_for("H6097"), lamp_for("H6099")], indirect=True)
@pytest.mark.parametrize(("reconnect", "changed"), [(False, False), (True, False), (True, True)])
async def test_picture_reentry_retains_settings_for_current_identity(hass, lamp, reconnect, changed) -> None:
    device = heard(Device(hass, ADDRESS, lamp.speaks.model.product))
    lamp.mode = bytes([0, 0, 9, 45, 1, 2, 28])
    try:
        assert await device.submit(VideoIntent("movie", saturation=70))
        lamp.mode = None
        if reconnect:
            await device.link.release()
        if changed:
            lamp.versions[Domain.firmware] = b"9.99.99"
        assert await device.submit(VideoIntent("game"))
        assert lamp.mode == (bytes([0, 1, 8, 50, 0, 2, 50]) if changed else bytes([0, 1, 9, 70, 1, 2, 28]))
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", [lamp_for("H6099")], indirect=True)
async def test_missing_optional_version_allows_picture_but_not_gated_register(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, replace(PICTURE, connection=replace(PICTURE.connection, pacing=PACING))))
    lamp.mode = bytes([0, 0, 8, 45, 1, 2, 28])
    try:
        await device.submit(VideoIntent("movie"))
        lamp.drop[Domain.wifi_firmware] = 100
        with pytest.raises(ValueError, match="black_border"):
            await device.submit(VideoIntent("game", settings=(BlackBorder(True),)))
        assert await device.submit(VideoIntent("game"))
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", [lamp_for("HVIDEO")], indirect=True)
@pytest.mark.parametrize("missing", [Domain.wifi_firmware, Domain.wifi_hardware])
async def test_calibration_cannot_borrow_a_grant_from_the_previous_connection(hass, lamp, missing) -> None:
    device = heard(Device(hass, ADDRESS, CALIBRATION))
    lamp.versions.update({Domain.wifi_firmware: b"1.00.21", Domain.wifi_hardware: b"6.01.00"})
    try:
        await device.refresh()
        assert device.identity.current.actions
        await device.link.release()
        lamp.drop[missing] = 100
        with pytest.raises(ValueError, match="calibrate white balance"):
            await device.submit(RunAction("calibrate_white_balance"))
        assert START not in lamp.written
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", [lamp_for("HVIDEO")], indirect=True)
async def test_queued_calibrations_each_wait_for_a_separate_completion(hass, lamp, monkeypatch) -> None:
    device = heard(Device(hass, ADDRESS, CALIBRATION))
    lamp.versions.update({Domain.wifi_firmware: b"1.00.21", Domain.wifi_hardware: b"6.01.00"})
    await device.refresh()
    writes: asyncio.Queue[bytes] = asyncio.Queue()
    write = device.link.write

    async def record(packet, **kwargs):
        await write(packet, **kwargs)
        if packet == START:
            writes.put_nowait(packet)

    monkeypatch.setattr(device.link, "write", record)
    try:
        async with asyncio.timeout(2), asyncio.TaskGroup() as group:
            calls = [group.create_task(device.submit(RunAction("calibrate_white_balance"))) for _ in range(2)]
            for call in calls:
                await writes.get()
                assert not call.done()
                lamp.clients[-1].notify(frame(0xEE, 0x30, 0x12))
                assert await call
    finally:
        await device.link.release()
