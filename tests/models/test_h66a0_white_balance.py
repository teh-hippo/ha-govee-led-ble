"""White balance calibration and its independent diagnostic."""

import asyncio
from dataclasses import replace

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import Query, RunAction, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import ADDRESS, Domain, frame, heard, lamp_for
from tests.identified import resolve_for

PRODUCT = MODELS["H66A0"]

DIAGNOSTIC = "white_balance_calibrated"


@pytest.mark.parametrize("lamp", [replace(lamp_for("H66A0"), wifi=(b"1.01.16", b"6.01.01"), lights=14)], indirect=True)
async def test_calibration_diagnostic_silence_preserves_last_report(
    lamp, setup_entry, quick_reads, monkeypatch
) -> None:
    answer = lamp.query_reply
    reply = None

    def diagnostic(domain, group):
        return reply if (domain, group) == (0xA9, 0x13) else answer(domain, group)

    monkeypatch.setattr(lamp, "query_reply", diagnostic)
    entry = await setup_entry("H66A0")
    assert entry.state is ConfigEntryState.LOADED
    device = entry.runtime_data.device
    assert device.state.reported(DIAGNOSTIC) is None
    query = frame(0xAA, 0xA9, 0x13)
    assert lamp.written.count(query) == 2  # silence is asked about once more
    for value, expected in ((0, False), (None, False), (1, True), (None, True)):
        reply = None if value is None else frame(0xAA, 0xA9, 0x13, 0, value)
        await device.link.release()
        lamp.written.clear()
        await device.refresh()
        assert lamp.written.count(query) == (2 if reply is None else 1)
        assert device.state.reported(DIAGNOSTIC) is expected
    await device.link.release()
    lamp.drop[Domain.power] = 100
    with pytest.raises(UnansweredError, match="power"):
        await device.refresh()


@pytest.mark.parametrize("ble", ["1.00.01", "9.99.99"])
@pytest.mark.parametrize(
    ("firmware", "hardware", "action", "diagnostic"),
    [
        ("1.00.21", "6.01.00", True, False),
        ("1.00.22", "6.01.00", False, False),
        ("1.00.21", "6.01.01", False, False),
        ("1.01.15", None, False, False),
        ("1.01.16", None, False, True),
        (None, "6.01.00", False, False),
        ("bad", "6.01.00", True, False),
        ("1.00.21", "bad", False, False),
    ],
)
def test_independent_calibration_gates(ble, firmware, hardware, action, diagnostic) -> None:
    model = resolve_for(PRODUCT, firmware=ble, hardware=ble, wifi_firmware=firmware, wifi_hardware=hardware)
    if action:
        assert frames(model, RunAction("calibrate_white_balance")) == [frame(0x33, 0xA9, 0x12)]
    else:
        with pytest.raises(ValueError, match="calibrate white balance"):
            frames(model, RunAction("calibrate_white_balance"))
    if diagnostic:
        assert DIAGNOSTIC in model.setting_reads
        assert frames(model, Query(DIAGNOSTIC)) == [frame(0xAA, 0xA9, 0x13)]
        for value in (0, 1):
            event = decode(model, frame(0xAA, 0xA9, 0x13, 0, value))
            assert isinstance(event, Reply) and event.fields[DIAGNOSTIC] is bool(value)
        assert decode(model, frame(0xAA, 0xA9, 0x13, 1, 2)) == Reply(
            ("display_setting", 0x13), {"white_balance_calibrated": False}
        )
    else:
        with pytest.raises(ValueError, match="cannot read"):
            frames(model, Query(DIAGNOSTIC))


@pytest.mark.parametrize("lamp", [replace(lamp_for("H66A0"), wifi=(b"1.00.21", b"6.01.00"), lights=14)], indirect=True)
@pytest.mark.parametrize("result", ["complete", "disconnect", "timeout", "refused", "immediate"])
async def test_calibration_only_finishes_on_its_report(hass, lamp, monkeypatch, result) -> None:
    device = heard(Device(hass, ADDRESS, PRODUCT))
    device.identity.observe((1, 1))
    await device.refresh()
    assert device.state.value(DIAGNOSTIC) is None
    written = asyncio.Event()

    handle = lamp.handle
    start = frame(0x33, 0xA9, 0x12)

    def write(client, packet):
        if packet != start:
            handle(client, packet)
            return
        assert not written.is_set()
        client.notify(frame(0x33, 0xA9, int(result == "refused")))
        if result == "immediate":
            client.notify(frame(0xEE, 0x30, 0x12))
        written.set()

    monkeypatch.setattr(lamp, "handle", write)
    pending = asyncio.create_task(device.submit(RunAction("calibrate_white_balance")))
    async with asyncio.timeout(1):
        await written.wait()
    if result == "refused":
        with pytest.raises(RejectedError):
            await pending
    elif result == "immediate":
        assert await pending
    else:
        client = lamp.clients[-1]
        client.notify(frame(0xEE, 0x30, 0x01))
        assert not pending.done()
        if result in ("disconnect", "timeout"):
            if result == "disconnect":
                client.lost(client)
            else:
                loop = asyncio.get_running_loop()
                now = loop.time
                monkeypatch.setattr(loop, "time", lambda: now() + 31)
            with pytest.raises(UnansweredError):
                await pending
        else:
            client.notify(frame(0xEE, 0x30, 0x12))
            assert await pending
        client.notify(frame(0xEE, 0x30, 0x12))
    await device.link.release()
    assert device.state.value(DIAGNOSTIC) is None


@pytest.mark.parametrize("lamp", [replace(lamp_for("H66A0"), wifi=(b"1.00.21", b"6.01.00"), lights=14)], indirect=True)
async def test_a_refused_calibration_owes_no_completion(hass, lamp, monkeypatch) -> None:
    device = heard(Device(hass, ADDRESS, PRODUCT))
    device.identity.observe((1, 1))
    await device.refresh()
    handle = lamp.handle
    start = frame(0x33, 0xA9, 0x12)
    refusals = [True, False]

    def write(client, packet):
        if packet != start:
            handle(client, packet)
            return
        refused = refusals.pop(0)
        client.notify(frame(0x33, 0xA9, int(refused)))
        if not refused:
            client.notify(frame(0xEE, 0x30, 0x12))

    monkeypatch.setattr(lamp, "handle", write)
    with pytest.raises(RejectedError):
        await device.submit(RunAction("calibrate_white_balance"))
    async with asyncio.timeout(PRODUCT.pacing.reply):
        assert await device.submit(RunAction("calibrate_white_balance"))  # its own report finishes it
    assert len(lamp.clients) == 1
    await device.link.release()
