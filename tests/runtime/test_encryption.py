"""Authenticated v2 BLE sessions, downgrade latches and fail-closed errors at the runtime and HA boundaries."""

import asyncio
from dataclasses import replace
from datetime import timedelta

import pytest
from bleak.exc import BleakError
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util.dt import utcnow
from pytest_homeassistant.common import async_fire_time_changed
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import CONF_CONNECTION_MODE, CONNECTION_MODE_HOLD
from custom_components.ha_govee_led_ble.models.vocab import Capability
from custom_components.ha_govee_led_ble.protocol.encryption_v2 import HANDSHAKE_MAGIC, seal
from custom_components.ha_govee_led_ble.protocol.transport import REPORT_PREFIX
from tests.conftest import call, setup_loaded
from tests.fake_lamp import ADDRESS, Speaks, frame, lamp_for
from tests.lamps import SYNTHETIC_MODELS

MODEL = next(
    candidate
    for candidate in SYNTHETIC_MODELS.values()
    if {Capability.POWER, Capability.BRIGHTNESS} <= candidate.capabilities
    and not candidate.parts
    and candidate.video is None
)
ENTITY = f"light.govee_{MODEL.sku.lower()}"
ENCRYPTED_ADV = {0x8843: bytes.fromhex("ec00030100")}
PLAINTEXT_ADV = {0x8803: bytes.fromhex("ec00030100")}
V2_MARKER = b"\x01\x02\x00\x00"
V1_MARKER = b"\x01\x01\x00\x00"
PLAIN_MARKER = b"\x01\x00\x00\x00"


def _speaks(*, advertised: dict[int, bytes] | None = None, marker: bytes | None = None) -> Speaks:
    base = lamp_for(MODEL.sku)
    return replace(base, advertised=ENCRYPTED_ADV if advertised is None else advertised, marker=marker)


@pytest.mark.parametrize("lamp", [_speaks(advertised=PLAINTEXT_ADV, marker=None)], indirect=True)
async def test_service_reconnect_latches_v2_across_reload_and_clears_stale_cache(hass, lamp, setup_entry) -> None:
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.LOADED
    lamp.clients[-1].lost(lamp.clients[-1])
    await hass.async_block_till_done()

    lamp.marker = V2_MARKER
    state = await call(hass, ENTITY, brightness_pct=40)
    assert state.state == STATE_ON
    assert state.attributes["brightness"] == round(40 * 255 / 100)
    assert lamp.clients[-1].cipher is not None

    lamp.marker = None
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    reloaded = hass.config_entries.async_get_entry(entry.entry_id)
    assert reloaded is not None and reloaded.state is ConfigEntryState.SETUP_RETRY
    assert lamp.clients[-1].cache_cleared
    assert lamp.clients[-1].raw_written == []


@pytest.mark.parametrize("lamp", [_speaks(marker=V2_MARKER)], indirect=True)
async def test_valid_encrypted_reports_apply_while_unauthenticated_and_replayed_frames_drop(
    hass, lamp, setup_entry
) -> None:
    lamp.power, lamp.brightness = True, 80
    await setup_loaded(setup_entry, MODEL, **{CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})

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
    ("lamp", "clears_cache"),
    [
        pytest.param(_speaks(marker=None), True, id="missing-marker"),
        pytest.param(_speaks(marker=PLAIN_MARKER), False, id="plaintext-marker-disagrees"),
        pytest.param(_speaks(marker=b"\x00\x00\x00\x00"), False, id="non-marker-disagrees-when-encrypted"),
        pytest.param(_speaks(advertised=PLAINTEXT_ADV, marker=b"\x02\x02\x01"), False, id="truncated-v2-marker"),
        pytest.param(_speaks(advertised=PLAINTEXT_ADV, marker=V1_MARKER), False, id="unsupported-v1"),
    ],
    indirect=["lamp"],
)
async def test_failed_encryption_selection_blocks_setup_and_writes_nothing(
    hass, lamp, clears_cache: bool, setup_entry
) -> None:
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert lamp.clients[-1].cache_cleared is clears_cache
    assert [packet for client in lamp.clients for packet in client.raw_written] == []

    lamp.marker = None
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    reloaded = hass.config_entries.async_get_entry(entry.entry_id)
    assert reloaded is not None and reloaded.state is ConfigEntryState.SETUP_RETRY
    assert lamp.clients[-1].cache_cleared
    assert [packet for client in lamp.clients for packet in client.raw_written] == []


@pytest.mark.parametrize("lamp", [_speaks(advertised=PLAINTEXT_ADV, marker=V2_MARKER)], indirect=True)
async def test_marker_read_error_prevents_plaintext_fallback_when_characteristic_vanishes(
    hass, lamp, setup_entry
) -> None:
    lamp.fail["read"] = BleakError("read failed")
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert lamp.clients[-1].raw_written == []

    lamp.fail.pop("read")
    lamp.marker = None
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    reloaded = hass.config_entries.async_get_entry(entry.entry_id)
    assert reloaded is not None and reloaded.state is ConfigEntryState.SETUP_RETRY
    assert lamp.clients[-1].cache_cleared
    assert lamp.clients[-1].raw_written == []


@pytest.mark.parametrize(
    "lamp",
    [
        pytest.param(_speaks(advertised={}, marker=PLAIN_MARKER), id="explicit-v0-marker"),
        pytest.param(_speaks(advertised={}, marker=b"\x00\x00\x00\x00"), id="non-marker-bytes-without-88ec"),
    ],
    indirect=True,
)
async def test_plaintext_lamps_ignore_ota_2b12_and_accept_non_marker_payloads(hass, lamp, setup_entry) -> None:
    await setup_loaded(setup_entry, MODEL)

    state = await call(hass, ENTITY, brightness_pct=50)
    assert state.state == STATE_ON


@pytest.mark.parametrize("new_marker", [PLAIN_MARKER, V1_MARKER], ids=["to-plaintext", "to-v1"])
@pytest.mark.parametrize("lamp", [_speaks(advertised=PLAINTEXT_ADV, marker=V2_MARKER)], indirect=True)
async def test_downgrade_refusal_translates_service_and_poll_errors_cleanly(
    hass, lamp, new_marker: bytes, setup_entry
) -> None:
    await setup_loaded(setup_entry, MODEL)
    lamp.clients[-1].lost(lamp.clients[-1])
    await hass.async_block_till_done()

    lamp.marker = new_marker
    before = len(lamp.clients)
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY}, blocking=True)
    assert not isinstance(err.value, ServiceValidationError)

    async_fire_time_changed(hass, utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY)
    assert state is not None and state.state == STATE_UNAVAILABLE
    assert [packet for client in lamp.clients[before:] for packet in client.raw_written] == []


@pytest.mark.parametrize("lamp", [_speaks(advertised=PLAINTEXT_ADV, marker=None)], indirect=True)
@pytest.mark.parametrize("hold", [True, False], ids=["hold", "release"])
async def test_encrypted_advertisement_waits_for_plaintext_disconnect_before_reconnecting(
    hass, lamp, hold: bool, setup_entry
) -> None:
    options = {CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD} if hold else {}
    await setup_loaded(setup_entry, MODEL, **options)
    plaintext_client = lamp.clients[-1]
    gate = lamp.disconnect_gate = asyncio.Event()

    lamp.marker = V2_MARKER
    inject_bluetooth_service_info(
        hass,
        BluetoothServiceInfo(lamp.speaks.name, ADDRESS, -55, ENCRYPTED_ADV, {}, [], "local"),
    )
    await plaintext_client.disconnect_started.wait()
    if not hold:
        async_fire_time_changed(hass, utcnow() + timedelta(seconds=MODEL.pacing.idle_release + 1))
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
    if not hold:
        await turn_on
    await hass.async_block_till_done()

    assert not plaintext_client.connected
    assert lamp.clients[-1].cipher is not None


@pytest.mark.parametrize("lamp", [_speaks(marker=V2_MARKER)], indirect=True)
async def test_small_mtu_is_rejected_until_backend_acquires_required_mtu(hass, lamp, setup_entry) -> None:
    lamp.mtu_size = 23
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert lamp.clients[-1].raw_written == []

    lamp.acquired_mtu = 185
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    reloaded = hass.config_entries.async_get_entry(entry.entry_id)
    assert reloaded is not None and reloaded.state is ConfigEntryState.LOADED


@pytest.mark.parametrize("lamp", [_speaks(marker=V2_MARKER)], indirect=True)
@pytest.mark.parametrize(
    ("marker_action", "handshake_action"),
    [
        pytest.param(["stall"], [], id="stalled-marker-read"),
        pytest.param(["drop"], [], id="disconnect-during-marker-read"),
        pytest.param([], ["unanswered"], id="unanswered-handshake"),
        pytest.param([], ["corrupt"], id="corrupt-handshake"),
        pytest.param([], ["drop"], id="disconnect-during-handshake-write"),
        pytest.param([], ["reply_then_drop"], id="disconnect-after-handshake-reply"),
    ],
)
async def test_stalls_and_mid_connect_disconnects_recover_on_reload(
    hass, lamp, quick_reads, setup_entry, marker_action, handshake_action
) -> None:
    lamp.marker_action = list(marker_action)
    lamp.handshake = list(handshake_action)
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not lamp.clients[-1].connected
    assert lamp.written == []

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    reloaded = hass.config_entries.async_get_entry(entry.entry_id)
    assert reloaded is not None and reloaded.state is ConfigEntryState.LOADED
