"""Indexed head writes use opcode acknowledgements without inventing reported state."""

import asyncio
from dataclasses import replace

import pytest
from bleak.exc import BleakError

from custom_components.ha_govee_led_ble.models.identity import connect_reads
from custom_components.ha_govee_led_ble.models.product import Observations
from custom_components.ha_govee_led_ble.models.status import NO_PART_STATUS, ConnectRead, Pacing, PartStatus, Read
from custom_components.ha_govee_led_ble.runtime.commands import MAX_CONSECUTIVE_MISSES, RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import PartPower
from custom_components.ha_govee_led_ble.runtime.status import Ack, Reply, decode
from tests.fake_lamp import ADDRESS, Domain, FakeClient, Speaks, frame, heard
from tests.identified import resolve_for
from tests.lamps import INDEXED_PARTS

MODEL = replace(
    INDEXED_PARTS,
    connection=replace(
        INDEXED_PARTS.connection,
        pacing=Pacing(reply=0.02, read=0.02, identity_interval=0.0),
        optional_reads=(Read.POWER, Read.PARTS),
    ),
)
RESOLVED = resolve_for(MODEL)
INDEXED_LAMP = pytest.mark.parametrize(
    "lamp", [Speaks(RESOLVED, "synthetic", b"1.00.00", b"1.00.00", "segments", 3)], indirect=True
)


@pytest.mark.parametrize(
    ("packet", "fields"),
    [
        ("aa360103ff8800000000000000000000000000e9", {("part", 0): True, ("part", 1): False, ("part", 2): False}),
        (
            "ee30ff95000000000000000000000000000000b4",
            {"power": True, ("part", 0): False, ("part", 1): True, ("part", 2): False},
        ),
        (
            "ee30006a9900000000000000000000000000002d",
            {"power": False, ("part", 0): True, ("part", 1): False, ("part", 2): True},
        ),
    ],
)
def test_indexed_replies_and_reports_keep_independent_fields(packet, fields) -> None:
    event = decode(RESOLVED, bytes.fromhex(packet))
    assert isinstance(event, Reply) and event.fields == fields
    if packet.startswith("aa"):
        assert event.key == ("parts", 0)


@pytest.mark.parametrize("prefix", [b"\xaa\x36\x01\x00\x01", b"\xee\x30\xff\x0f", b"\x33\x36\x00"])
def test_indexed_short_and_bad_checksum_frames_leave_no_state(prefix) -> None:
    assert decode(RESOLVED, prefix) is None
    damaged = bytearray(frame(prefix))
    damaged[-1] ^= 1
    assert decode(RESOLVED, bytes(damaged)) is None


def test_indexed_status_needs_explicit_dialect() -> None:
    kept = tuple(d for d in RESOLVED.declarations if not isinstance(d, Observations | PartStatus))
    model = replace(RESOLVED, declarations=(*kept, NO_PART_STATUS))
    event = decode(model, frame(0xAA, Domain.indexed_parts, 1, 0, 1))
    assert isinstance(event, Reply) and not event.fields
    ack = decode(RESOLVED, frame(0x33, Domain.indexed_parts, 0, 2, 255))
    assert isinstance(ack, Ack) and ack.key == ("ack", 0x33, Domain.indexed_parts) and ack.ok
    assert RESOLVED.status.part_status.individual


@INDEXED_LAMP
async def test_hardware_opcode_waits_through_silence_and_keeps_identity_on_empty(hass, lamp) -> None:
    step = ConnectRead(Read.HARDWARE, reply_interval=0.001, optional=False, unless_known=False)
    model = replace(MODEL, identity_reads=(step,))
    device = heard(Device(hass, ADDRESS, model))
    lamp.drop[Domain.hardware] = MAX_CONSECUTIVE_MISSES + 1
    with pytest.raises(UnansweredError, match="hardware"):
        await device.refresh()
    assert not device.link.connected and lamp.clients[-1].disconnect_count == 1
    lamp.drop[Domain.hardware] = 1
    for payload, expected in (
        (b"\x00ignored", None),
        (b"\x02 1.02.03 \x00tail", "1.02.03"),
        (b" \x03\x00", "1.02.03"),
        (b"new identifier", "new identifier"),
    ):
        lamp.versions[Domain.hardware] = payload
        async with asyncio.timeout(2):
            await device.refresh()
        assert device.identity.hardware == expected
        assert not device.identity.missing
        assert lamp.written[-1][:2] == b"\xaa\x36"
        await device.link.release()
    assert sum(packet[:2] == b"\xaa\x07" for packet in lamp.written) == MAX_CONSECUTIVE_MISSES + 6


@INDEXED_LAMP
async def test_hardware_send_failure_propagates(hass, lamp, monkeypatch) -> None:
    step = ConnectRead(Read.HARDWARE, reply_interval=0.001, optional=False, unless_known=False)
    device = heard(
        Device(
            hass,
            ADDRESS,
            replace(MODEL, identity_reads=(step,)),
        )
    )
    attempts = 0

    async def fail_write(client, uuid, data, response=False):
        nonlocal attempts
        attempts += 1
        await asyncio.sleep(0.01)
        raise BleakError("send failed")

    monkeypatch.setattr(FakeClient, "write_gatt_char", fail_write)
    with pytest.raises(BleakError, match="send failed"):
        await device.refresh()
    assert attempts == 4  # the send and its resends, then no further identity interval
    await device.link.release()


@INDEXED_LAMP
async def test_optional_indexed_read_seeds_only_heads_and_silence_stays_unknown(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, MODEL))
    lamp.parts = [True, False, True]
    lamp.drop[Domain.power] = 1
    await device.refresh()
    assert [device.state.field(("part", n)).observed for n in range(3)] == [True, False, True]
    assert device.state.value("power") is None
    await device.link.release()
    lamp.drop[Domain.indexed_parts] = 1
    device = heard(Device(hass, ADDRESS, MODEL))
    await device.refresh()
    assert [device.state.value(("part", n)) for n in range(3)] == [None, None, None]
    await device.link.release()


@INDEXED_LAMP
async def test_indexed_ack_updates_master_without_read(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, MODEL))
    lamp.drop[Domain.power] = 1
    await device.refresh()
    lamp.written.clear()
    assert await device.submit(PartPower("middle", False))
    assert lamp.written == [bytes.fromhex("3336010000000000000000000000000000000004")]
    field = device.state.field(("part", 1))
    assert field.confirmed and field.requested is False and field.observed is True
    assert device.state.value(("part", 1)) is False
    assert [device.state.value(("part", n)) for n in (0, 2)] == [True, True]
    assert device.state.value("power") is True
    assert device.state.field("power").observed is None
    await device.link.release()


@INDEXED_LAMP
async def test_indexed_unknown_heads_cannot_prove_all_off(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, MODEL))
    lamp.drop[Domain.power] = 1
    lamp.drop[Domain.indexed_parts] = 1
    await device.refresh()
    assert await device.submit(PartPower("top", False))
    assert device.state.value("power") is None
    assert await device.submit(PartPower("middle", True))
    assert device.state.value("power") is True
    assert device.state.value(("part", 0)) is None
    await device.link.release()


@INDEXED_LAMP
@pytest.mark.parametrize("report_first", [True, False])
async def test_indexed_last_event_wins_even_within_one_write(hass, lamp, monkeypatch, report_first) -> None:
    device = heard(Device(hass, ADDRESS, MODEL))
    await device.refresh()

    def respond(client, packet) -> None:
        assert packet[:4] == b"\x33\x36\x01\x00"
        report = frame(0xEE, 0x30, 0, 5)
        ack = frame(0x33, 0x36, 0)
        for event in (report, ack) if report_first else (ack, report):
            client.notify(event)

    monkeypatch.setattr(lamp, "handle", respond)
    assert await device.submit(PartPower("middle", False))
    assert device.state.value("power") is not report_first
    assert device.state.value(("part", 1)) is not report_first
    assert device.state.field(("part", 1)).observed is True
    await device.link.release()


@INDEXED_LAMP
@pytest.mark.parametrize("cancelled", [False, True])
@pytest.mark.parametrize("next_key", ["bottom", "top"])
async def test_indexed_report_is_not_ack_and_a_late_ack_cannot_answer_the_next_write(
    hass, lamp, monkeypatch, cancelled, next_key
) -> None:
    device = heard(Device(hass, ADDRESS, MODEL))
    await device.refresh()
    old_client = lamp.clients[-1]
    handle = lamp.handle
    started = asyncio.Event()

    def without_ack(client, packet) -> None:
        if packet[:2] == b"\x33\x36":
            lamp.written.append(packet)
            client.notify(frame(0xEE, 0x30, 255, 15))
            started.set()
        else:
            handle(client, packet)

    monkeypatch.setattr(lamp, "handle", without_ack)
    first = asyncio.create_task(device.submit(PartPower("bottom", True)))
    await started.wait()
    if cancelled:
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
    else:
        assert not await first
        assert not device.state.field(("part", 0)).confirmed
    assert device.link.connected
    old_client.notify(frame(0x33, 0x36, 0))  # the first write's acknowledgement, late
    started.clear()
    second = asyncio.create_task(device.submit(PartPower(next_key, False)))
    await started.wait()
    assert not await second
    assert lamp.clients == [old_client]
    next_index = next(part.enable for part in RESOLVED.parts if part.key == next_key)
    assert not device.state.field(("part", next_index)).confirmed
    assert sum(packet[:2] == b"\x33\x36" for packet in lamp.written) == 2
    await device.link.release()


@INDEXED_LAMP
async def test_indexed_competing_writes_keep_newer_generation_and_refusal(hass, lamp, monkeypatch) -> None:
    device = heard(Device(hass, ADDRESS, MODEL))
    await device.refresh()
    lamp.written.clear()
    handle = lamp.handle
    first_ack = asyncio.Event()

    def delayed_ack(client, packet) -> None:
        if packet[:2] == b"\x33\x36":
            lamp.written.append(packet)
            if packet[3] == 0:
                asyncio.get_running_loop().call_soon(client.notify, frame(0x33, 0x36, 0))
                first_ack.set()
            else:
                assert not device.state.field(("part", 0)).confirmed
                client.notify(frame(0x33, 0x36, 1))
        else:
            handle(client, packet)

    monkeypatch.setattr(lamp, "handle", delayed_ack)
    results = await asyncio.gather(
        device.submit(PartPower("bottom", False)),
        device.submit(PartPower("bottom", True)),
        return_exceptions=True,
    )
    assert first_ack.is_set() and results[0] is True and isinstance(results[1], RejectedError)
    assert device.state.field(("part", 0)).requested is None
    assert len(lamp.written) == 2
    await device.link.release()


@INDEXED_LAMP
@pytest.mark.parametrize("superseded", [False, True])
async def test_cancelled_queued_head_withdraws_only_its_unsent_generation(hass, lamp, monkeypatch, superseded) -> None:
    device = heard(Device(hass, ADDRESS, MODEL))
    await device.refresh()
    lamp.written.clear()
    sent = asyncio.Event()
    queued = asyncio.Event()
    newer = asyncio.Event()
    handle = lamp.handle
    request = device.state.request

    def hold_first(client, packet) -> None:
        if packet[:3] == b"\x33\x36\x00":
            lamp.written.append(packet)
            sent.set()
        else:
            handle(client, packet)

    def track_request(values, **kwargs):
        generations = request(values, **kwargs)
        if ("part", 1) in values:
            (newer if values["part", 1] else queued).set()
        return generations

    monkeypatch.setattr(lamp, "handle", hold_first)
    monkeypatch.setattr(device.state, "request", track_request)
    first = asyncio.create_task(device.submit(PartPower("bottom", False)))
    await sent.wait()
    cancelled = asyncio.create_task(device.submit(PartPower("middle", False)))
    await queued.wait()
    replacement = None
    if superseded:
        replacement = asyncio.create_task(device.submit(PartPower("middle", True)))
        await newer.wait()
    cancelled.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled
    field = device.state.field(("part", 1))
    assert field.requested is (True if superseded else None)
    assert field.confirmed is not superseded
    assert len(lamp.written) == 1
    lamp.clients[-1].notify(frame(0x33, 0x36, 0))
    assert await first
    if replacement is not None:
        assert await replacement
        assert not device.state.field(("part", 1)).pending
    assert device.state.value(("part", 1)) is True
    await device.link.release()


@INDEXED_LAMP
@pytest.mark.parametrize("phase", ["await_ack", "gatt_await", "gatt_failure"])
async def test_interrupted_head_attempt_stays_requested_until_fresh_observation(hass, lamp, monkeypatch, phase) -> None:
    lamp.parts = [False, True, True]
    lamp.drop[Domain.power] = 1
    device = heard(Device(hass, ADDRESS, MODEL))
    await device.refresh()
    lamp.written.clear()
    sent = asyncio.Event()
    handle = lamp.handle

    def apply_without_ack(client, packet) -> None:
        if packet[:2] == b"\x33\x36":
            lamp.written.append(packet)
            lamp.parts[packet[2]] = bool(packet[3])
            sent.set()
        else:
            handle(client, packet)

    monkeypatch.setattr(lamp, "handle", apply_without_ack)
    if phase != "await_ack":
        client = lamp.clients[-1]
        write = client.write_gatt_char
        gate = asyncio.Event()

        async def accepted_write(uuid, packet, response=False) -> None:
            await write(uuid, packet, response=response)
            if phase == "gatt_failure":
                client.connected = False  # a refusal on a live link would be sent again
                raise BleakError("disconnected after transmission")
            await gate.wait()

        monkeypatch.setattr(client, "write_gatt_char", accepted_write)
    cancelled = asyncio.create_task(device.submit(PartPower("bottom", True)))
    await sent.wait()
    if phase == "gatt_failure":
        with pytest.raises(BleakError):
            await cancelled
    else:
        cancelled.cancel()
        with pytest.raises(asyncio.CancelledError):
            await cancelled
    field = device.state.field(("part", 0))
    assert field.requested is True and not field.confirmed and field.observed is False
    assert device.state.value(("part", 0)) is True
    assert [device.state.value(("part", n)) for n in (1, 2)] == [True, True]
    assert device.state.value("power") is None
    assert device.link.connected is (phase == "await_ack")
    await device.refresh()
    assert device.state.value(("part", 0)) is True and device.state.field(("part", 0)).observed is True
    assert sum(packet[:2] == b"\x33\x36" for packet in lamp.written) == 1
    await device.link.release()


@INDEXED_LAMP
@pytest.mark.parametrize("cancelled", [False, True])
async def test_interrupted_identity_read_withdraws_unsent_head_request(hass, lamp, monkeypatch, cancelled) -> None:
    model = replace(MODEL, identity_reads=connect_reads(versions=("firmware", "hardware")))
    device = heard(Device(hass, ADDRESS, model))
    device.state.observe({("part", 0): False})
    started = asyncio.Event()
    handle = lamp.handle

    def hold_identity(client, packet) -> None:
        if packet[:2] == b"\xaa\x06":
            lamp.written.append(packet)
            started.set()
        else:
            handle(client, packet)

    monkeypatch.setattr(lamp, "handle", hold_identity)
    request = asyncio.create_task(device.submit(PartPower("bottom", True)))
    await started.wait()
    if cancelled:
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            await request
    else:
        with pytest.raises(TimeoutError):
            await request
    assert lamp.written and all(packet[:2] == b"\xaa\x06" for packet in lamp.written)
    assert device.state.field(("part", 0)).requested is None
    assert device.state.value(("part", 0)) is False
    assert not device.link.connected
    await device.link.release()
