"""Choosing v1, v2 or plaintext as the reference does, and fail-closed errors at the runtime and HA boundaries."""

import asyncio
from contextlib import suppress
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

import pytest
from bleak.exc import BleakError
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util.dt import utcnow
from pytest_homeassistant.common import async_fire_time_changed
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.vocab import Capability
from custom_components.ha_govee_led_ble.protocol.encryption_v1 import HANDSHAKE_KEY as V1_HANDSHAKE_KEY
from custom_components.ha_govee_led_ble.protocol.encryption_v1 import V1_SCHEME, v1_transform
from custom_components.ha_govee_led_ble.protocol.encryption_v2 import HANDSHAKE_MAGIC, V2_SCHEME, seal
from custom_components.ha_govee_led_ble.protocol.transport import REPORT_PREFIX
from custom_components.ha_govee_led_ble.runtime.encryption import EncryptionLatch, EncryptionSession, SessionError
from tests.conftest import call, setup_loaded
from tests.fake_lamp import ADDRESS, READ_UUID, WRITE_UUID, FakeClient, Speaks, frame, lamp_for
from tests.lamps import SYNTHETIC_MODELS

MODEL = next(
    candidate
    for product in SYNTHETIC_MODELS.values()
    for candidate in product.variants
    if {Capability.POWER, Capability.BRIGHTNESS} <= candidate.capabilities
    and not candidate.parts
    and candidate.video is None
)
ENTITY = f"light.govee_{MODEL.sku.lower()}"
ENCRYPTED_ADV = {0x8843: bytes.fromhex("ec000a0100")}
PLAINTEXT_ADV = {0x8803: bytes.fromhex("ec000a0100")}
V2_MARKER = b"\x01\x02\x00\x00"
V1_MARKER = b"\x01\x01\x00\x00"
PLAIN_MARKER = b"\x01\x00\x00\x00"


POWER_ON = bytes.fromhex("3301010000000000000000000000000000000033")
FORMAT_2_V0 = b"\x02\x00\x01\x00\x03\x01"
FORMAT_2_V2 = b"\x02\x02\x01\x00\x03\x01"


@pytest.mark.parametrize(
    ("marker", "advertised", "chosen", "encrypted_after", "closes_on_flip"),
    [
        (None, False, None, False, True),
        (None, True, V1_SCHEME, True, True),
        (PLAIN_MARKER, True, V1_SCHEME, True, True),
        (b"\x01\x03\x00\x00", True, V1_SCHEME, True, True),
        (b"\x00\x02\x00\x00", True, V1_SCHEME, True, True),
        (FORMAT_2_V0, True, None, False, False),
        (FORMAT_2_V2, False, V2_SCHEME, True, False),
        (V1_MARKER, False, V1_SCHEME, False, False),
        (V2_MARKER, False, V2_SCHEME, False, False),
        (V2_MARKER, True, V2_SCHEME, True, False),
    ],
)
async def test_selection_follows_the_reference(marker, advertised, chosen, encrypted_after, closes_on_flip) -> None:
    latch = EncryptionLatch(encrypted=advertised)
    session = EncryptionSession(ADDRESS, latch)
    session.select(marker)
    assert session.ready is (chosen is None)
    if chosen is not None:
        packets, _ = next(session.handshake(50))
        assert len(packets[0]) == (20 if chosen is V1_SCHEME else 40)
    assert latch.encrypted is encrypted_after
    assert not session.observe_advertisement(encrypted=None)
    assert not session.observe_advertisement(encrypted=encrypted_after)
    assert session.observe_advertisement(encrypted=not encrypted_after) is closes_on_flip


async def test_interrupted_connection_cannot_resume_a_pending_handshake() -> None:
    session = EncryptionSession(ADDRESS, EncryptionLatch())
    session.select(V2_MARKER)
    assert session.decode(POWER_ON) is None
    with pytest.raises(SessionError, match="session_not_ready"):
        session.encode(POWER_ON)
    handshake = session.handshake(20)
    _, waiting = next(handshake)
    session.reset()
    with pytest.raises(SessionError, match="session_reset"):
        await waiting
    with pytest.raises(SessionError, match="session_reset"):
        next(handshake)
    with pytest.raises(SessionError, match="session_not_ready"):
        next(session.handshake(20))


async def test_frames_after_the_final_reply_wait_for_the_cipher_and_drop_one_repeat() -> None:
    session = EncryptionSession(ADDRESS, EncryptionLatch())
    session.select(V1_MARKER)
    key = bytes(range(0x10, 0x20))
    replies = (bytes.fromhex("e701") + key + bytes(2), bytes.fromhex("e702") + bytes(18))
    for plain, (packets, waiter) in zip(replies, session.handshake(20), strict=True):
        assert isinstance(packets, tuple) and len(packets) == 1 and len(packets[0]) == 20
        reply = v1_transform(plain, V1_HANDSHAKE_KEY, encrypt=True)
        assert session.decode(reply) is None
        if plain is replies[-1]:
            session.decode(reply)
            session.decode(v1_transform(POWER_ON, key, encrypt=True))
        await waiter
    assert session.take_held() == [POWER_ON]


def _speaks(*, advertised: dict[int, bytes] | None = None, marker: bytes | None = None) -> Speaks:
    base = lamp_for(MODEL.sku)
    return replace(base, advertised=ENCRYPTED_ADV if advertised is None else advertised, marker=marker)


@pytest.mark.parametrize("lamp", [_speaks(advertised=PLAINTEXT_ADV, marker=None)], indirect=True)
async def test_each_connect_follows_the_marker_it_reads(hass, lamp, setup_entry) -> None:
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.LOADED

    lamp.marker = V2_MARKER
    lamp.defer_notifications = True
    lamp.clients[-1].lost(lamp.clients[-1])
    await hass.async_block_till_done()
    state = await call(hass, ENTITY, brightness_pct=40)
    assert state.state == STATE_ON
    assert state.attributes["brightness"] == round(40 * 255 / 100)
    assert lamp.clients[-1].cipher is not None


@pytest.mark.parametrize("lamp", [_speaks(marker=V2_MARKER)], indirect=True)
async def test_valid_encrypted_reports_apply_while_unauthenticated_and_replayed_frames_drop(
    hass, lamp, setup_entry
) -> None:
    lamp.power, lamp.brightness = True, 80
    await setup_loaded(setup_entry, MODEL)

    client = lamp.clients[-1]
    assert client.cipher is not None
    _client_iv, device_iv, key = client.cipher
    counter = client.next_out_counter()

    client.raw_notify(seal(frame(REPORT_PREFIX, 0x20, 25), device_iv, key, counter))
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY)
    assert state is not None and state.attributes["brightness"] == round(25 * 255 / 100)

    client.raw_notify(HANDSHAKE_MAGIC + bytes(48))
    client.raw_notify(b"\x00\x00\x99\x99" + bytes(36))
    client.raw_notify(seal(frame(REPORT_PREFIX, 0x20, 80), device_iv, key, counter))
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY)
    assert client.connected
    assert state is not None and state.attributes["brightness"] == round(25 * 255 / 100)


@pytest.mark.parametrize(
    ("lamp", "marker_action", "handshake", "split"),
    [
        (_speaks(advertised=PLAINTEXT_ADV, marker=b"\x02\x02\x01"), None, None, False),
        (_speaks(marker=b"\x01"), None, None, False),
        (_speaks(advertised=PLAINTEXT_ADV, marker=V2_MARKER), "error", None, False),
        *((_speaks(marker=V2_MARKER), action, None, False) for action in ("stall", "drop")),
        *(
            (_speaks(marker=V2_MARKER), None, action, False)
            for action in ("unanswered", "corrupt", "drop", "reply_then_drop")
        ),
        *((_speaks(marker=V2_MARKER), None, action, True) for action in ("corrupt", "drop_fragment")),
    ],
    indirect=["lamp"],
)
async def test_failed_handshake_retries_cleanly_on_reload(
    hass, lamp, quick_reads, marker_action, handshake, split, setup_entry
) -> None:
    if split:
        lamp.max_write_without_response_size = lamp.max_notification_size = 20
    if marker_action == "error":
        lamp.fail["read"] = BleakError("read failed")
    elif marker_action:
        lamp.marker_action = [marker_action]
    if handshake:
        lamp.handshake = [handshake]
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    first = lamp.clients[-1]
    assert bool(first.raw_written) == bool(handshake)
    assert first.disconnect_count == 1 and not first.connected
    if split:
        assert [len(packet) for packet in first.raw_written] == [20, 18]
        assert [len(packet) for packet in first.raw_notified] == ([20] if handshake == "drop_fragment" else [20, 20, 9])

    lamp.fail.clear()
    lamp.marker = V2_MARKER
    assert lamp.written == []

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    reloaded = hass.config_entries.async_get_entry(entry.entry_id)
    assert reloaded is not None and reloaded.state is ConfigEntryState.LOADED
    assert lamp.clients[-1] is not first and lamp.clients[-1].cipher is not None


@pytest.mark.parametrize(
    "lamp",
    [
        pytest.param(_speaks(advertised=PLAINTEXT_ADV, marker=PLAIN_MARKER), id="explicit-v0-marker"),
        pytest.param(_speaks(advertised=PLAINTEXT_ADV, marker=b"\x00\x00\x00\x00"), id="non-marker-bytes"),
        pytest.param(_speaks(marker=b"\x02\x00\x01\x00\x03\x01"), id="format-2-v0-overrides-encrypted-flag"),
    ],
    indirect=True,
)
async def test_plaintext_lamps_ignore_ota_2b12_and_accept_non_marker_payloads(hass, lamp, setup_entry) -> None:
    await setup_loaded(setup_entry, MODEL)

    state = await call(hass, ENTITY, brightness_pct=50)
    assert state.state == STATE_ON


@pytest.mark.parametrize("lamp", [_speaks(advertised=PLAINTEXT_ADV, marker=V2_MARKER)], indirect=True)
@pytest.mark.parametrize(
    ("marker", "missing"),
    [
        pytest.param(b"\x02\x02\x01", None, id="truncated-marker"),
        pytest.param(V2_MARKER, READ_UUID, id="ota-only-notify"),
        pytest.param(V2_MARKER, WRITE_UUID, id="ota-only-handshake-write"),
        pytest.param(None, WRITE_UUID, id="ota-only-plaintext-write"),
    ],
)
async def test_failed_reconnect_translates_service_and_poll_errors_cleanly(
    hass, lamp, setup_entry, marker, missing
) -> None:
    await setup_loaded(setup_entry, MODEL)
    lamp.marker = marker
    lamp.missing_light_characteristic = missing
    before = len(lamp.clients)
    lamp.clients[-1].lost(lamp.clients[-1])
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY}, blocking=True)
    assert not isinstance(err.value, ServiceValidationError)

    async_fire_time_changed(hass, utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY)
    assert state is not None and state.state != STATE_UNAVAILABLE  # the lamp is still in range
    assert [packet for client in lamp.clients[before:] for packet in client.raw_written] == []


@pytest.mark.parametrize("lamp", [_speaks(advertised=PLAINTEXT_ADV, marker=None)], indirect=True)
async def test_encrypted_advertisement_waits_for_plaintext_disconnect_before_reconnecting(
    hass, lamp, setup_entry
) -> None:
    await setup_loaded(setup_entry, MODEL)
    plaintext_client = lamp.clients[-1]
    gate = lamp.disconnect_gate = asyncio.Event()

    lamp.marker = V2_MARKER
    inject_bluetooth_service_info(
        hass,
        BluetoothServiceInfo(lamp.speaks.name, ADDRESS, -55, ENCRYPTED_ADV, {}, [], "local"),
    )
    await plaintext_client.disconnect_started.wait()
    cancelled = hass.async_create_task(
        hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "brightness_pct": 10}, blocking=True)
    )
    await asyncio.sleep(0)
    cancelled.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled
    turn_on = hass.async_create_task(
        hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, "brightness_pct": 20}, blocking=True)
    )
    await asyncio.sleep(0)
    assert len(lamp.clients) == 1
    gate.set()
    lamp.disconnect_gate = None
    await turn_on
    await hass.async_block_till_done()

    assert not plaintext_client.connected
    assert lamp.clients[-1].cipher is not None


@pytest.mark.parametrize("lamp", [_speaks(marker=V2_MARKER)], indirect=True)
async def test_v2_rejects_writer_capacity_below_twenty_even_with_large_mtu(hass, lamp, setup_entry) -> None:
    lamp.max_write_without_response_size = 19
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert lamp.clients[-1].raw_written == []
    assert lamp.clients[-1].disconnect_count == 1


@pytest.mark.parametrize("lamp", [_speaks(marker=V2_MARKER)], indirect=True)
@pytest.mark.parametrize(
    ("outbound", "inbound", "request_sizes", "reply_sizes"),
    [(50, 50, [40], [50]), (49, 20, [20, 18], [20, 20, 9]), (20, 20, [20, 18], [20, 20, 9])],
)
async def test_v2_dialect_follows_writer_capacity(
    hass, lamp, setup_entry, outbound, inbound, request_sizes, reply_sizes
) -> None:
    lamp.mtu_size = 23
    lamp.max_write_without_response_size = outbound
    lamp.max_notification_size = inbound
    lamp.power, lamp.brightness = True, 80
    await setup_loaded(setup_entry, MODEL)
    client = lamp.clients[-1]
    assert client.cipher is not None
    assert [len(packet) for packet in client.raw_written[: len(request_sizes)]] == request_sizes
    assert [len(packet) for packet in client.raw_notified[: len(reply_sizes)]] == reply_sizes

    written, notified = len(client.raw_written), len(client.raw_notified)
    state = await call(hass, ENTITY, brightness_pct=40)
    assert state.state == STATE_ON
    assert state.attributes["brightness"] == round(40 * 255 / 100)
    assert lamp.brightness == 40
    if inbound == 20:
        assert client.raw_written[written].startswith(b"\xe7\x1a\x02")
        assert client.raw_written[written + 1].startswith(b"\xff")
        assert client.raw_notified[notified].startswith(b"\xe7\x1a\x02")
        assert client.raw_notified[notified + 1].startswith(b"\xff")


@pytest.mark.parametrize(
    ("lamp", "speaks", "handshake"),
    [
        pytest.param(_speaks(marker=V1_MARKER), None, ["stray_then_accepted"], id="v1-marker-with-stray"),
        pytest.param(_speaks(marker=PLAIN_MARKER), 1, ["repeat_confirm"], id="flag-with-v0-marker-repeats-confirm"),
        pytest.param(_speaks(marker=None), 1, [], id="flag-without-marker"),
    ],
    indirect=["lamp"],
)
async def test_v1_lamps_connect_and_round_trip_encrypted_frames(hass, lamp, speaks, handshake, setup_entry) -> None:
    lamp.encryption = speaks
    lamp.handshake = list(handshake)
    lamp.power, lamp.brightness = True, 80
    await setup_loaded(setup_entry, MODEL)
    assert lamp.clients[-1].v1_key is not None

    state = await call(hass, ENTITY, brightness_pct=40)
    assert state.state == STATE_ON
    assert state.attributes["brightness"] == round(40 * 255 / 100)
    assert lamp.brightness == 40


@pytest.mark.parametrize("lamp", [_speaks(marker=V2_MARKER)], indirect=True)
async def test_a_refused_encrypted_packet_is_resent_unchanged(hass, lamp, setup_entry) -> None:
    await setup_loaded(setup_entry, MODEL)
    send = FakeClient.write_gatt_char
    refused: list[bytes] = []

    async def refuse_once(client, characteristic, data, response=False):
        if not refused:
            refused.append(bytes(data))
            raise BleakError("refused")
        refused.append(bytes(data))
        await send(client, characteristic, data, response)

    with patch.object(FakeClient, "write_gatt_char", refuse_once):
        assert (await call(hass, ENTITY, brightness_pct=40)).attributes["brightness"] == round(40 * 255 / 100)

    assert refused[0] == refused[1]  # the lamp accepts only the next packet count, so nothing was encrypted again


@pytest.mark.parametrize("lamp", [_speaks(marker=V2_MARKER)], indirect=True)
async def test_frames_written_at_once_do_not_mix_their_packets(hass, lamp, setup_entry) -> None:
    lamp.mtu_size = 23
    lamp.max_write_without_response_size = lamp.max_notification_size = 20
    await setup_loaded(setup_entry, MODEL)
    link, client = hass.config_entries.async_entries(DOMAIN)[0].runtime_data.device.link, lamp.clients[-1]
    send = FakeClient.write_gatt_char

    async def take_turns(client, characteristic, data, response=False):
        await asyncio.sleep(0)  # let another write in between packets
        await send(client, characteristic, data, response)

    written = len(client.raw_written)
    with patch.object(FakeClient, "write_gatt_char", take_turns):
        await asyncio.gather(link.write(frame(0xAA, 0x01)), link.write(frame(0xAA, 0x04)))
    assert [packet[:1] for packet in client.raw_written[written:]] == [b"\xe7", b"\xff", b"\xe7", b"\xff"]


@pytest.mark.parametrize("lamp", [_speaks(marker=V2_MARKER)], indirect=True)
@pytest.mark.parametrize("ends", ["cancelled", "failed"])
async def test_a_write_that_does_not_finish_frees_the_link_for_the_next(hass, lamp, setup_entry, ends) -> None:
    await setup_loaded(setup_entry, MODEL)
    link = hass.config_entries.async_entries(DOMAIN)[0].runtime_data.device.link
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    if ends == "failed":
        lamp.fail["write"] = BleakError("gone")
        with pytest.raises(BleakError):
            await link.write(frame(0xAA, 0x01))
        del lamp.fail["write"]
    else:
        first = asyncio.create_task(link.write(frame(0xAA, 0x01)))
        await lamp.write_started.wait()
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
    lamp.write_gate.set()
    async with asyncio.timeout(1):  # a link still held would never let this one in
        with suppress(BleakError, SessionError):  # the link dropped with the first write
            await link.write(frame(0xAA, 0x01))
