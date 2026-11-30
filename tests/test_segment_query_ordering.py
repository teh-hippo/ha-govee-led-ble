"""Uncorrelated segment replies must finish before another transaction writes."""

import asyncio
from contextlib import suppress
from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock

import pytest
from bleak.exc import BleakError
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ha_govee_led_ble import coordinator as coordinator_module
from custom_components.ha_govee_led_ble import select, switch
from custom_components.ha_govee_led_ble.const import DOMAIN, ReadDomain, device_profile
from custom_components.ha_govee_led_ble.control_arbiter import ControlIntent
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_refresh import RefreshRequest
from custom_components.ha_govee_led_ble.generated_protocol_adapter import (
    StripCalibrationRequest,
    build_brightness_query,
    build_colour_mode_query,
    build_configured_strings_query,
    build_physical_ic_count_query,
    build_power_on_behaviour,
    build_power_on_behaviour_query,
    build_power_query,
    build_segment_query,
    build_strip_calibration,
    build_strip_calibration_cancel,
    parse_command,
    require_profile_packet,
    table_kelvin_rgb,
)
from custom_components.ha_govee_led_ble.govee_encryption.session import GoveeEncryptionSession
from custom_components.ha_govee_led_ble.light import GoveeBLELight
from custom_components.ha_govee_led_ble.light_commands import build_color_rgb, build_segment_brightness
from custom_components.ha_govee_led_ble.native_scenes import build_native_scene_packets
from custom_components.ha_govee_led_ble.scenes import MODEL_SCENES
from tests.coordinator_test_support import _confirm_identity, _packet


@pytest.fixture
async def device(hass, monkeypatch, request):
    c = GoveeBLECoordinator(hass, "11:22:33:44:55:66", getattr(request, "param", "H617A"), configuration_url=None)
    if c.model in {"H7020", "H7029", "H705A"}:
        c.pact_type = 1
        c.pact_code = 2 if c.model == "H705A" else 1
        c._resolve_device_profile()
    client = MagicMock(is_connected=True, start_notify=AsyncMock(), disconnect=AsyncMock())
    c._client = client
    await c._start_notify()
    _confirm_identity(c)
    receive = client.start_notify.call_args.args[1]
    monkeypatch.setattr(c, "_renew_foreground_lease", MagicMock())
    yield c, client, receive
    await c.disconnect()


def pages(levels):
    return [
        _packet(0xAA, 0xA5, [group, *(v for i in range((group - 1) * 3, group * 3) for v in (levels[i], i, 96, 160))])
        for group in range(1, len(levels) // 3 + 1)
    ]


async def test_segment_collection_keeps_non_scene_observations_during_scene_identity_change(device):
    c, client, receive = device
    c._observe_identity_field("fw_version", "1.00.01")
    c._observe_identity_field("hw_version", "1.00.01")
    c.is_on = True
    c.brightness_pct = 23
    c._music_calm = True
    generation, authorization = c._profile_generation, c._authorization_generation

    async def write(_uuid, packet, **_kwargs):
        if packet == build_segment_query(5):
            c._observe_identity_field("fw_version", "3.02.24")
            c._observe_identity_field("hw_version", "3.01.01")
            for reply in pages([50] * 15):
                receive(None, bytearray(reply))

    client.write_gatt_char = AsyncMock(side_effect=write)
    assert await c.async_refresh_segments()
    assert [call.args[1] for call in client.write_gatt_char.call_args_list] == [
        build_power_query(),
        *(build_segment_query(group) for group in range(1, 6)),
    ]
    assert c.segment_brightness == [50] * 15 and c.segment_state_source == "observed"
    assert c.is_on is True and c.brightness_pct == 23 and c._music_calm is True
    assert (c._profile_generation, c._authorization_generation) == (generation, authorization)


@pytest.mark.parametrize("device", ["H7020"], indirect=True)
@pytest.mark.parametrize(("cached", "fresh"), [(1, 2), (2, 1)])
async def test_configured_layout_precedes_whole_device_packet_construction(device, cached, fresh, monkeypatch):
    c, client, receive = device
    c._apply_configured_strings(cached)
    c.is_on = True
    sent = []

    async def write(_uuid, packet, **_kwargs):
        sent.append(packet)
        if packet == build_configured_strings_query(c.profile):
            receive(None, bytearray(_packet(0xAA, 0x0F, [fresh])))

    client.write_gatt_char = AsyncMock(side_effect=write)
    monkeypatch.setattr(c, "async_observe_effect", AsyncMock(return_value=True))
    light = GoveeBLELight(c)
    monkeypatch.setattr(light, "async_write_ha_state", MagicMock())
    await light.async_turn_on(rgb_color=(1, 2, 3))
    assert len(sent) == 2
    command = parse_command(sent[1], "H7020")
    assert command.body.sub_body.static_body.mask.bits == (1 << (fresh * 15)) - 1
    assert c.configured_strings == fresh and c.control_write_attempts == 1
    assert c._mask_transaction is None


@pytest.mark.parametrize("device", ["H7020"], indirect=True)
async def test_configuration_change_invalidates_prepared_masks_at_physical_boundary(device):
    c, client, receive = device

    async def write(_uuid, packet, **_kwargs):
        if packet == build_configured_strings_query(c.profile):
            receive(None, bytearray(_packet(0xAA, 0x0F, [1])))

    client.write_gatt_char = AsyncMock(side_effect=write)
    async with c.async_mask_transaction():
        packet = build_color_rgb(1, 2, 3, profile=c.profile)
        with pytest.raises(ValueError, match="layout changed"):
            await c._async_write_packet(
                client,
                packet,
                arm_expected=True,
                before_write=lambda: receive(None, bytearray(_packet(0xAA, 0x0F, [2]))),
            )
    assert client.write_gatt_char.await_count == 1 and c.control_write_attempts == 0
    assert c.segment_state_source == "initial"


@pytest.mark.parametrize("device", ["H61F5"], indirect=True)
@pytest.mark.parametrize(("reported_count", "expected_count"), [(21, 5), (80, 16)])
@pytest.mark.parametrize("overlap", [False, True])
async def test_reported_layout_change_while_waiting_invalidates_prepared_upper_masks(
    device, monkeypatch, reported_count, expected_count, overlap
):
    c, client, receive = device
    receive(None, bytearray(_packet(0xAA, 0x40, [0, 100])))
    client.write_gatt_char = AsyncMock()
    queued = asyncio.Event()
    concurrent = None

    async def competing_transaction():
        queued.set()
        async with c.async_mask_transaction():
            assert c._has_mask_transaction()
            assert c.profile.segment_count == expected_count

    try:
        async with c.async_mask_transaction():
            packet = build_segment_brightness([1, 20], 37, c.model, profile=c.profile)

            async def wait():
                nonlocal concurrent
                if overlap:
                    concurrent = asyncio.create_task(competing_transaction())
                    await queued.wait()
                    assert not concurrent.done()
                    assert c._has_mask_transaction()
                receive(None, bytearray(_packet(0xAA, 0x40, [0, reported_count])))

            monkeypatch.setattr(c._reply_gate, "wait", AsyncMock(side_effect=wait))
            with pytest.raises(ValueError, match="layout changed"):
                await c._async_write_packet(client, packet, arm_expected=True)
        if concurrent is not None:
            await concurrent
    finally:
        if concurrent is not None:
            concurrent.cancel()
            with suppress(asyncio.CancelledError):
                await concurrent
    client.write_gatt_char.assert_not_awaited()
    assert c.profile.segment_count == expected_count and c.control_write_attempts == 0
    assert c._mask_transaction is None


@pytest.mark.parametrize("device", ["H1AB2", "H61F5", "H612A", "H705A"], indirect=True)
async def test_mask_transaction_qualifies_declared_physical_geometry(device, monkeypatch):
    c, client, receive = device
    if c.model == "H612A":
        c.pact_type, c.pact_code = 1, 1
        c._confirmed_identity_fields.add("pact")
        c._resolve_device_profile()
    if c.profile.configured_string_counts:
        c.configured_strings = c.profile.configured_string_counts[-1]
        c._configured_strings_confirmed = True
        monkeypatch.setattr(c, "_read_configured_strings", AsyncMock(return_value=True))
    reported_count = 12
    nominal_count = c.profile.physical_ic_count
    assert nominal_count is not None and not c._physical_ic_count_confirmed
    assert c.effect_authorization_profile.physical_ic_count is None

    async def write(_uuid, packet, **_kwargs):
        if packet == build_physical_ic_count_query(c.model, profile=c.profile):
            receive(None, bytearray(_packet(0xAA, 0x40, reported_count.to_bytes(2, "big"))))

    client.write_gatt_char = AsyncMock(side_effect=write)
    async with c.async_mask_transaction():
        assert c._physical_ic_count_confirmed
        assert c.effect_authorization_profile.physical_ic_count == 12
        assert c.profile.physical_ic_count == reported_count
        assert c.profile.physical_ic_count != nominal_count

    assert [call.args[1] for call in client.write_gatt_char.await_args_list] == [
        build_physical_ic_count_query(c.model, profile=c.profile)
    ]


@pytest.mark.parametrize("device", ["H612A"], indirect=True)
async def test_scene_application_qualifies_declared_physical_geometry(device, monkeypatch):
    c, client, receive = device
    c.pact_type, c.pact_code = 1, 2
    c._confirmed_identity_fields.add("pact")
    c._resolve_device_profile()
    c.is_on = True
    scene = MODEL_SCENES["H612A"]["afternoon"]

    async def write(_uuid, packet, **_kwargs):
        if packet == build_physical_ic_count_query(c.model, profile=c.profile):
            receive(None, bytearray(_packet(0xAA, 0x40, [0, 12])))

    client.write_gatt_char = AsyncMock(side_effect=write)
    write_effect = AsyncMock()
    monkeypatch.setattr(c, "async_admit_effect_selection", AsyncMock())
    monkeypatch.setattr(c, "async_write_effect_sequence", write_effect)

    await c.async_apply_native_scene("afternoon", verify=False)

    assert c._physical_ic_count_confirmed and c.effect_authorization_profile.physical_ic_count == 12
    assert [call.args[1] for call in client.write_gatt_char.await_args_list] == [
        build_physical_ic_count_query(c.model, profile=c.profile)
    ]
    assert write_effect.await_args.args[0] == build_native_scene_packets(
        "H612A", scene, profile=c.effect_authorization_profile
    )


@pytest.mark.parametrize("device", ["H1AB2", "H61F5", "H612A", "H705A"], indirect=True)
async def test_mask_transaction_reuses_only_current_subscription_geometry(device, monkeypatch):
    c, client, receive = device
    if c.model == "H612A":
        c.pact_type, c.pact_code = 1, 1
        c._confirmed_identity_fields.add("pact")
        c._resolve_device_profile()
    if c.profile.configured_string_counts:
        c.configured_strings = c.profile.configured_string_counts[-1]
        c._configured_strings_confirmed = True
        monkeypatch.setattr(c, "_read_configured_strings", AsyncMock(return_value=True))
    receive(None, bytearray(_packet(0xAA, 0x40, [0, 12])))
    client.write_gatt_char = AsyncMock()
    assert c._physical_ic_count_confirmed

    async with c.async_mask_transaction():
        assert c.profile.physical_ic_count == 12

    client.write_gatt_char.assert_not_awaited()
    c._clear_client_state(client)
    assert not c._physical_ic_count_confirmed
    assert c.effect_authorization_profile.physical_ic_count is None


@pytest.mark.parametrize("device", ["H1AB2", "H61F5", "H612A", "H705A"], indirect=True)
async def test_missing_current_geometry_cannot_rely_on_declared_nominal_count(device, monkeypatch):
    c, client, _receive = device
    if c.model == "H612A":
        c.pact_type, c.pact_code = 1, 1
        c._confirmed_identity_fields.add("pact")
        c._resolve_device_profile()
    if c.profile.configured_string_counts:
        c.configured_strings = c.profile.configured_string_counts[-1]
        c._configured_strings_confirmed = True
        monkeypatch.setattr(c, "_read_configured_strings", AsyncMock(return_value=True))
    nominal_count = c.profile.physical_ic_count
    assert nominal_count is not None and not c._physical_ic_count_confirmed
    client.write_gatt_char = AsyncMock()
    monkeypatch.setattr(c, "_wait_for_revisions", AsyncMock(return_value=False))

    with pytest.raises(ValueError, match="Cannot confirm installed geometry"):
        async with c.async_mask_transaction():
            pytest.fail("nominal geometry was admitted without subscription confirmation")

    assert c.profile.physical_ic_count == nominal_count
    assert not c._physical_ic_count_confirmed
    assert client.write_gatt_char.await_args_list[0].args[1] == build_physical_ic_count_query(
        c.model, profile=c.profile
    )


@pytest.mark.parametrize("device", ["H7020"], indirect=True)
@pytest.mark.parametrize("strings", [1, 2])
async def test_configured_pages_complete_only_current_geometry(device, strings):
    c, client, receive = device
    replies = pages([37] * (strings * 15))
    sent = asyncio.Event()

    async def write(_uuid, packet, **_kwargs):
        if packet == build_configured_strings_query(c.profile):
            receive(None, bytearray(_packet(0xAA, 0x0F, [strings])))
        elif packet == build_segment_query(strings * 5, profile=c.profile):
            sent.set()

    client.write_gatt_char = AsyncMock(side_effect=write)
    task = asyncio.create_task(c.async_refresh_segments())
    try:
        await asyncio.wait_for(sent.wait(), 1)
        for reply in list(reversed(replies[:-1])) + replies[:1]:
            receive(None, bytearray(reply))
        assert c.segment_state_source != "observed" and not task.done()
        receive(None, bytearray(replies[-1]))
        assert await task
        assert c.segment_brightness == [37] * (strings * 15)
        assert c.segment_state_source == "observed"
        revision = c._field_revisions["segment_colors"]
        receive(None, bytearray(_packet(0xAA, 0x0F, [3 - strings])))
        for reply in replies:
            receive(None, bytearray(reply))
        assert c._field_revisions["segment_colors"] == revision
        assert c.segment_state_source == "initial"
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


@pytest.mark.parametrize("device", ["H612A"], indirect=True)
@pytest.mark.parametrize(
    ("installed", "operation"),
    [
        (12, "refresh"),
        (20, "refresh"),
        (12, "poll"),
        (20, "unsolicited"),
        (12, "recovery"),
        (12, "missing"),
        (12, "recovery_stall"),
    ],
)
async def test_installed_geometry_qualifies_segment_readback(device, installed, operation, virtual_clock):
    c, client, receive = device
    c.pact_type, c.pact_code = 1, 2
    c._confirmed_identity_fields.add("pact")
    c._observe_identity_field("fw_version", "1.03.01")
    c._observe_identity_field("hw_version", "3.05.00")
    c._resolve_device_profile()
    c._present = True
    basics = {
        build_power_query(): _packet(0xAA, 1, [1]),
        build_brightness_query(): _packet(0xAA, 4, [15]),
        build_colour_mode_query(c.model, profile=c.profile): _packet(0xAA, 5, [0x15, 0, 0x0F, 0xA0]),
    }
    rgb = table_kelvin_rgb(4000)

    def palette(count):
        return [
            _packet(0xAA, 0xA5, [index // 4 + 1, *([37, *rgb] * min(4, count - index))]) for index in range(0, count, 4)
        ]

    replies = palette(installed // 2)
    geometry_query = build_physical_ic_count_query(c.model, profile=c.profile)
    queries = [build_segment_query(i, c.model, profile=c.profile) for i in range(1, 4)]
    sent = []

    async def write(_uuid, packet, **_kwargs):
        sent.append(packet)
        if packet in basics:
            receive(None, bytearray(basics[packet]))
        elif packet == geometry_query and operation in {"refresh", "recovery"}:
            receive(None, bytearray(_packet(0xAA, 0x40, [0, installed])))
        elif packet == geometry_query and operation == "recovery_stall":
            await asyncio.sleep(60)
        elif packet in queries[: len(replies)] and operation in {"refresh", "recovery"}:
            receive(None, bytearray(replies[queries.index(packet)]))

    client.write_gatt_char = AsyncMock(side_effect=write)
    if operation == "poll":
        async with c._control_arbiter.hold(ControlIntent.BACKGROUND):
            assert await c.refresh_state(
                RefreshRequest(refresh_all=True, required_domains=c.profile.setup_required_read_domains, timeout=0.1)
            )
        assert c.is_on and c.brightness_pct == 15
        assert not c._segment_query_incomplete
        assert not set(sent).intersection(queries)
        assert await c._ensure_connected() is client
    elif operation in {"refresh", "recovery"}:
        if operation == "recovery":
            async with c._control_arbiter.hold(ControlIntent.USER), c.async_mode_transition() as transition:
                await c.async_admit_effect_selection()
                assert transition.snapshot.segment_kelvin == (4000,) * 6
                assert transition.snapshot.segment_colors == (rgb,) * 6
        else:
            assert await c.async_refresh_segments(timeout=0.1)
        assert sent.index(geometry_query) < sent.index(queries[0])
        assert [packet for packet in sent if packet in queries] == queries[: len(replies)]
        assert c.segment_brightness == [37] * (installed // 2)
        assert c.segment_state_source == "observed"
    elif operation == "missing":
        assert not await c.async_refresh_segments(timeout=0.1)
        assert not set(sent).intersection(queries)
        assert not c._segment_query_incomplete
    elif operation == "recovery_stall":
        started = asyncio.get_running_loop().time()
        with pytest.raises(HomeAssistantError, match="recovery_not_ready"):
            async with c._control_arbiter.hold(ControlIntent.USER), c.async_mode_transition():
                await c.async_admit_effect_selection()
        assert asyncio.get_running_loop().time() - started < 5
        assert geometry_query in sent and not set(sent).intersection(queries)
        assert not c._lock.locked() and c._control_arbiter.current_task_intent is None
    else:
        for reply in replies:
            receive(None, bytearray(reply))
        assert c.segment_state_source == "initial"
        assert c._field_revisions.get("segment_colors", 0) == 0


@pytest.mark.parametrize("device", ["H7020", "H705A"], indirect=True)
@pytest.mark.parametrize(("ack", "readback"), [(0, 2), (1, 1), (0, 1), (0, None)])
async def test_count_setting_needs_ack_and_matching_fresh_readback(device, ack, readback, monkeypatch):
    c, client, receive = device
    c._apply_configured_strings(1)

    async def write(_uuid, packet, **_kwargs):
        if packet[0] == 0x33:
            receive(None, bytearray(_packet(0x33, 0x0F, [ack])))
        elif packet == build_configured_strings_query(c.profile) and readback is not None:
            domain, body = (0x40, [0, readback * 12]) if c.profile.configured_string_ic_count else (0x0F, [readback])
            receive(None, bytearray(_packet(0xAA, domain, body)))

    client.write_gatt_char = AsyncMock(side_effect=write)
    monkeypatch.setattr(c, "async_refresh_segments", AsyncMock(return_value=True))
    if readback is None:
        monkeypatch.setattr(c, "_wait_for_revisions", AsyncMock(return_value=False))
    if ack == 0 and readback == 2:
        await c.async_set_configured_strings(2)
        assert c.configured_strings == 2
        c.async_refresh_segments.assert_awaited_once()
    else:
        with pytest.raises(ValueError, match="rejected|fresh|confirm"):
            await c.async_set_configured_strings(2)
        assert c.configured_strings == 1
        c.async_refresh_segments.assert_not_awaited()
    assert sum(packet.args[1][0] == 0x33 for packet in client.write_gatt_char.await_args_list) == 1


@pytest.mark.parametrize("device", ["H705A"], indirect=True)
@pytest.mark.parametrize("ack", [0, 1])
async def test_installation_refresh_requires_ack_then_independent_geometry(device, ack, monkeypatch):
    c, client, receive = device
    c.pact_code = 1
    c._resolve_device_profile()
    sent = []

    async def write(_uuid, packet, **_kwargs):
        sent.append(packet)
        if packet[0] == 0x33:
            assert packet == bytes.fromhex("3342000000000000000000000000000000000071")
            receive(None, bytearray(_packet(0x33, 0x42, [ack])))
        elif packet[1] == 0x40:
            receive(None, bytearray(_packet(0xAA, 0x40, [0, 72])))

    client.write_gatt_char = AsyncMock(side_effect=write)
    monkeypatch.setattr(c, "async_refresh_segments", AsyncMock(return_value=True))
    if ack:
        with pytest.raises(ValueError, match="rejected"):
            await c.async_refresh_ic()
        assert c.profile.physical_ic_count is None
        c._resolve_device_profile()
        assert c.profile.physical_ic_count is None
    else:
        await c.async_refresh_ic()
        assert (c.profile.physical_ic_count, c.profile.segment_count) == (72, 18)
        assert sent[1][0:2] == bytes((0xAA, 0x40))
    assert sum(packet[0] == 0x33 for packet in sent) == 1
    c.pact_code = 2
    c._resolve_device_profile()
    with pytest.raises(ValueError, match="not supported"):
        await c.async_refresh_ic()
    assert sum(packet[0] == 0x33 for packet in sent) == 1


@pytest.mark.parametrize("device", ["H1AB2"], indirect=True)
@pytest.mark.parametrize("length,final_ic", [(1, None), (5, None), (2, 17)])
async def test_strip_calibration_uses_complete_wire_sequence_then_observed_geometry(
    device, monkeypatch, length, final_ic
):
    c, client, receive = device
    request = StripCalibrationRequest(length, final_ic)
    expected_count = final_ic if final_ic is not None else length * 10
    expected_bodies = (
        [[6, 1, 0, expected_count]] if final_ic is None else [[5, 1, 0, length * 10], [0], [1, 0, 0, final_ic], [4]]
    )
    expected_packets = tuple(_packet(0x33, 0x5A, body) for body in expected_bodies)
    assert build_strip_calibration(request, c.profile) == expected_packets
    for packet in expected_packets:
        require_profile_packet(packet, c.profile)
        with pytest.raises(ValueError):
            require_profile_packet(packet, replace(c.profile, strip_length_metres=()))
    c.segment_state_source = "observed"
    c.segment_state_observed_at = 1
    c._static_rgb_known = True

    async def write(_uuid, packet, **_kwargs):
        if packet[0] == 0x33:
            assert c.profile.physical_ic_count is None
            assert c.segment_state_source == "initial"
            assert not c._static_rgb_known and c.segment_state_observed_at is None
            receive(None, bytearray(_packet(0x33, 0x5A, [0])))
        elif packet[1] == 0x40:
            receive(None, bytearray(_packet(0xAA, 0x40, [0, expected_count])))

    client.write_gatt_char = AsyncMock(side_effect=write)
    monkeypatch.setattr(c, "async_refresh_segments", AsyncMock(return_value=True))
    await c.async_calibrate_strip(request)
    assert (
        tuple(call.args[1] for call in client.write_gatt_char.await_args_list if call.args[1][0] == 0x33)
        == expected_packets
    )
    assert c._physical_ic_count_confirmed and c.profile.physical_ic_count == expected_count
    assert c.profile.segment_count == min(expected_count, 10)
    c.async_refresh_segments.assert_awaited_once()


@pytest.mark.parametrize("final_ic", [None, 9, 20])
def test_h612a_strip_calibration_uses_shared_geometry_contract(final_ic):
    profile = device_profile("H612A", 1, 1)
    request = StripCalibrationRequest(5, final_ic)
    expected_count = 20 if final_ic is None else final_ic
    packets = build_strip_calibration(request, profile)

    assert packets == (
        _packet(0x33, 0x46, [0, 0, 0, 0]),
        _packet(0x33, 0x46, [1, 0, 0, expected_count]),
        _packet(0x33, 0x46, [4, 0, 0, 0]),
    )
    for packet in packets:
        require_profile_packet(packet, profile)
    assert build_strip_calibration_cancel(profile) == _packet(0x33, 0x46, [2, 0, 0, 0])


def test_h612a_power_on_behaviour_uses_exact_setting_frames():
    profile = device_profile("H612A", 1, 1)

    assert build_power_on_behaviour("previous", profile).hex() == "3341020000000000000000000000000000000070"
    assert build_power_on_behaviour("on", profile).hex() == "3341020100000000000000000000000000000071"
    assert build_power_on_behaviour("off", profile).hex() == "3341020200000000000000000000000000000072"
    assert build_power_on_behaviour_query(profile).hex() == "aa410000000000000000000000000000000000eb"


@pytest.mark.parametrize("device", ["H1AB2"], indirect=True)
@pytest.mark.parametrize("outcome", ["rejected", "ambiguous", "mismatch", "missing"])
async def test_calibration_failures_do_not_replay_or_reuse_previous_geometry(device, monkeypatch, outcome):
    c, client, receive = device
    request = StripCalibrationRequest(2, 17)
    packets = build_strip_calibration(request, c.profile)
    cancel = build_strip_calibration_cancel(c.profile)
    expected = [*packets[:3], cancel] if outcome in {"rejected", "ambiguous"} else list(packets)
    original_error = TimeoutError("ambiguous endpoint attempt")

    async def write(_uuid, packet, **_kwargs):
        if packet == packets[2] and outcome == "ambiguous":
            raise original_error
        if packet[0] == 0x33:
            status = 1 if packet == packets[2] and outcome == "rejected" else 0
            receive(None, bytearray(_packet(0x33, 0x5A, [status])))
        elif packet[1] == 0x40 and outcome != "missing":
            receive(None, bytearray(_packet(0xAA, 0x40, [0, 18])))

    client.write_gatt_char = AsyncMock(side_effect=write)
    monkeypatch.setattr(c, "_send_state_queries", AsyncMock(return_value=True))
    monkeypatch.setattr(c, "async_refresh_segments", AsyncMock(return_value=True))
    if outcome == "missing":
        monkeypatch.setattr(c, "_wait_for_revisions", AsyncMock(return_value=False))
    with pytest.raises((ValueError, TimeoutError)) as error:
        await c.async_calibrate_strip(request)
    if outcome == "ambiguous":
        assert error.value is original_error
    assert [call.args[1] for call in client.write_gatt_char.await_args_list if call.args[1][0] == 0x33] == expected
    assert c._setting_ack is None
    assert c.segment_state_source == "initial" and c.segment_state_observed_at is None
    assert c.profile.physical_ic_count == (None if outcome == "missing" else 18)
    c.async_refresh_segments.assert_not_awaited()


@pytest.mark.parametrize("device", ["H1AB2"], indirect=True)
@pytest.mark.parametrize("length,final_ic", [(0, None), (6, None), (True, None), (2, 0), (2, 21), (2, True)])
async def test_invalid_calibration_preserves_active_work_without_writing(device, monkeypatch, length, final_ic):
    c, client, _receive = device
    client.write_gatt_char = AsyncMock()
    monkeypatch.setattr(c, "_async_supersede_effect_preview", AsyncMock())
    original_profile = c.profile
    with pytest.raises(ValueError):
        await c.async_calibrate_strip(StripCalibrationRequest(length, final_ic))
    assert c.profile == original_profile
    client.write_gatt_char.assert_not_awaited()
    c._async_supersede_effect_preview.assert_not_awaited()


@pytest.mark.parametrize("device", ["H1AB2"], indirect=True)
async def test_interrupted_calibration_does_not_invalidate_a_replacement_subscription(device, monkeypatch):
    c, client, receive = device
    request = StripCalibrationRequest(2, 17)
    packets = build_strip_calibration(request, c.profile)
    replacement_client = MagicMock(is_connected=True, write_gatt_char=AsyncMock(), disconnect=AsyncMock())
    replacement_profile = c.profile
    replacement_generation = None

    async def write(_uuid, packet, **_kwargs):
        nonlocal replacement_generation
        if packet == packets[2]:
            c._client = replacement_client
            c._notification_token = object()
            c.profile = replacement_profile
            c._profile_generation += 1
            replacement_generation = c._profile_generation
            c.segment_state_source = "observed"
            c.segment_state_observed_at = 2
            c._static_colour_known = True
            raise TimeoutError("old subscription lost during calibration")
        receive(None, bytearray(_packet(0x33, 0x5A, [0])))

    client.write_gatt_char = AsyncMock(side_effect=write)
    monkeypatch.setattr(c, "async_refresh_segments", AsyncMock(return_value=True))
    with pytest.raises(ValueError) as caught:
        await c.async_calibrate_strip(request)
    assert isinstance(caught.value.__cause__, TimeoutError)
    assert c._profile_generation == replacement_generation and c.profile == replacement_profile
    assert c.segment_state_source == "observed" and c.segment_state_observed_at == 2
    assert c._static_colour_known
    assert [call.args[1] for call in client.write_gatt_char.await_args_list] == list(packets[:3])
    replacement_client.write_gatt_char.assert_not_awaited()
    c.async_refresh_segments.assert_not_awaited()


@pytest.mark.parametrize("device", ["H705A"], indirect=True)
async def test_unknown_installation_cannot_admit_masks_after_zero_count_reply(device, monkeypatch):
    c, client, receive = device
    c.pact_code = 1
    c._resolve_device_profile()
    c.profile = replace(c.profile, physical_ic_count=None)
    baseline = dict(c._field_revisions)

    async def write(_uuid, packet, **_kwargs):
        receive(None, bytearray(_packet(0xAA, 0x40, [0, 0])))

    client.write_gatt_char = AsyncMock(side_effect=write)
    monkeypatch.setattr(c, "_wait_for_revisions", AsyncMock(return_value=True))
    with pytest.raises(ValueError, match="Cannot confirm installed geometry"):
        async with c.async_mask_transaction():
            pytest.fail("Unknown installation admitted a masked write")
    assert c.profile.physical_ic_count is None and c._field_revisions == baseline
    assert all(call.args[1][0] == 0xAA for call in client.write_gatt_char.await_args_list)


@pytest.mark.parametrize("device", ["H7020"], indirect=True)
@pytest.mark.parametrize("strings", [1, 2])
async def test_exact_configured_profile_queries_every_declared_read_domain(device, strings, hass):
    c, client, receive = device
    c.config_entry = MockConfigEntry(domain=DOMAIN, entry_id="h7020-status")
    c.config_entry.add_to_hass(hass)
    c.fw_version = c.hw_version = None
    basic = {
        1: [1],
        4: [37],
        5: [0x15, 1, 0x0F, 0xA0],
        6: list(b"1.00.14\0"),
        7: [3, *b"3.01.01\0"],
        0x0F: [strings],
        0x41: [1],
    }

    async def write(_uuid, packet, **_kwargs):
        assert packet[0] == 0xAA
        reply = (
            pages([37] * (strings * 15))[packet[2] - 1]
            if packet[1] == 0xA5
            else _packet(0xAA, packet[1], basic[packet[1]])
        )
        receive(None, bytearray(reply))

    client.write_gatt_char = AsyncMock(side_effect=write)
    await c._send_identity_queries()
    async with c._control_arbiter.hold(ControlIntent.USER):
        assert await c._send_state_queries()
    assert set(c._domain_revisions) == c.profile.read_domains | {ReadDomain.OTHER}
    assert (c.is_on, c.brightness_pct, c.color_temp_kelvin) == (True, 37, 4000)
    assert (c.fw_version, c.hw_version) == ("1.00.14", "3.01.01")
    assert c.boolean_control_state == {"power_off_memory": True}
    assert c.segment_brightness == [37] * (strings * 15)
    revisions = dict(c._domain_revisions)
    for frame in (
        _packet(0x33, 1, [0]),
        _packet(0x33, 0x0F, [0]),
        _packet(0xAA, 4, [101]),
        _packet(0xAA, 0x0F, [3]),
    ):
        receive(None, bytearray(frame))
    assert c._domain_revisions == revisions


@pytest.mark.parametrize("device", ["H7020"], indirect=True)
async def test_unknown_configured_count_blocks_masks_not_power(device, monkeypatch):
    c, client, receive = device
    c._apply_configured_strings(1)
    client.write_gatt_char = AsyncMock()
    monkeypatch.setattr(c, "_wait_for_revisions", AsyncMock(return_value=False))
    with pytest.raises(ValueError, match="Cannot confirm"):
        async with c.async_mask_transaction():
            pytest.fail("unknown geometry authorised a mask transaction")
    assert c.configured_strings == 1 and not c._configured_strings_confirmed
    from custom_components.ha_govee_led_ble.generated_protocol_adapter import build_power

    await c.send_command(build_power(True, "H7020"))
    assert c.control_write_attempts == 1


@pytest.mark.parametrize("device", ["H7020"], indirect=True)
async def test_configured_string_entities_expose_only_explicit_user_changes(device, monkeypatch):
    c, client, receive = device
    entry = MagicMock(runtime_data=c)
    entities = []
    await select.async_setup_entry(c.hass, entry, entities.extend)
    await switch.async_setup_entry(c.hass, entry, entities.extend)
    selector = next(entity for entity in entities if isinstance(entity, select.GoveeBLEConfiguredStringsSelect))
    memory = next(entity for entity in entities if isinstance(entity, switch.GoveeBLEControlSwitch))
    assert selector.options == ["1", "2"] and selector.current_option is None
    assert memory.is_on is None
    client.write_gatt_char.assert_not_called()
    c._apply_configured_strings(2)
    assert selector.current_option == "2"
    monkeypatch.setattr(c, "async_set_configured_strings", AsyncMock())
    await selector.async_select_option("1")
    c.async_set_configured_strings.assert_awaited_once_with(1)
    with pytest.raises(ServiceValidationError):
        await selector.async_select_option("3")
    c.async_set_configured_strings.assert_awaited_once()
    c._clear_client_state(client)
    assert selector.current_option == "2" and not c._configured_strings_confirmed


@pytest.mark.parametrize("device", ["H7029"], indirect=True)
async def test_h7029_bulb_geometry_drives_masks_and_configuration_entity(device, monkeypatch):
    c, client, _receive = device
    c._apply_configured_strings(23)
    assert c.profile.segment_count == c.profile.physical_ic_count == 23
    assert c.configured_strings == 23 and not c._configured_strings_confirmed

    entry = MagicMock(runtime_data=c)
    entities = []
    await select.async_setup_entry(c.hass, entry, entities.extend)
    selector = next(entity for entity in entities if isinstance(entity, select.GoveeBLEConfiguredStringsSelect))
    assert selector.options == ["8", "16", "23", "24"]
    assert selector.translation_key == "configured_bulbs"
    assert selector.current_option == "23"
    monkeypatch.setattr(c, "async_set_configured_strings", AsyncMock())
    await selector.async_select_option("24")
    c.async_set_configured_strings.assert_awaited_once_with(24)


@pytest.mark.parametrize("device", ["H7029"], indirect=True)
async def test_h7029_basic_setup_poll_skips_quarantined_geometry(device, monkeypatch):
    c, client, receive = device
    c._bootstrap_geometry_ambiguous_token = c._notification_token
    sent = []

    async def write(_uuid, packet, **_kwargs):
        sent.append(packet)
        if packet == build_power_query():
            receive(None, bytearray(_packet(0xAA, 0x01, [1])))

    client.write_gatt_char = AsyncMock(side_effect=write)
    assert await c._send_state_queries(full_query=True, query_segments=False)
    assert build_power_query() in sent
    assert build_configured_strings_query(c.profile) not in sent


@pytest.mark.parametrize("device", ["H7029"], indirect=True)
@pytest.mark.parametrize("count", [8, 16, 23, 24])
async def test_h7029_complete_segment_readback_for_every_bulb_layout(device, count):
    c, client, receive = device
    c._observe_pact(1, 1)
    c._pact_identity.marker_pact = (1, 1)
    c._pact_identity.marker_seen = True
    c._resolve_pact_identity()

    async def write(_uuid, packet, **_kwargs):
        if packet[1] == 0x01:
            receive(None, bytearray(_packet(0xAA, 0x01, [1])))
        elif packet[1] == 0x0F:
            receive(None, bytearray(_packet(0xAA, 0x0F, [count])))
        elif packet[1] == 0xA5:
            group = packet[2]
            padded = [37] * count + [0] * (-count % 3)
            receive(None, bytearray(pages(padded)[group - 1]))

    client.write_gatt_char = AsyncMock(side_effect=write)
    assert await c.async_refresh_segments()
    assert c.configured_strings == count
    assert c.segment_brightness == [37] * count
    assert c.segment_state_source == "observed"
    assert c.profile.segment_count_capacity == 24


@pytest.mark.parametrize("producer", ["keepalive", "refresh", "observe", "segments"])
@pytest.mark.parametrize("applied", [True, False])
async def test_old_poll_gates_control_until_all_pages_arrive(device, monkeypatch, producer, applied):
    c, client, receive = device
    levels = [0, 50, 75, 25, 50, 75, 25, 50, 75, 25, 50, 75, 25, 50, 0]
    old_pages = pages(levels)
    for reply in old_pages:
        receive(None, bytearray(reply))
    colors = list(c.segment_colors)
    sent, control_started = asyncio.Event(), asyncio.Event()
    control_writes = []
    query_count = 0
    command = build_segment_brightness([2, 7, 14], 100)
    basic = {
        build_power_query(): _packet(0xAA, 1, [1]),
        build_brightness_query(): _packet(0xAA, 4, [15]),
        build_colour_mode_query(): _packet(0xAA, 5, [0x15]),
    }

    async def write(_uuid, packet, **kwargs):
        nonlocal query_count
        if packet == command:
            control_writes.append(packet)
            if applied:
                for index in (1, 6, 13):
                    levels[index] = 100
        elif packet in basic:
            receive(None, bytearray(basic[packet]))
        else:
            assert packet in [build_segment_query(g) for g in range(1, 6)]
            query_count += 1
            if query_count == 5:
                sent.set()
            elif query_count > 5:
                receive(None, bytearray(pages(levels)[packet[2] - 1]))

    client.write_gatt_char = AsyncMock(side_effect=write)
    # One real keep-alive iteration, then park until test cleanup.
    sleep = asyncio.sleep
    ticks = 0

    async def tick(delay):
        nonlocal ticks
        if delay == 5:
            ticks += 1
            if ticks > 1:
                await asyncio.Event().wait()
        else:
            await sleep(delay)

    monkeypatch.setattr("custom_components.ha_govee_led_ble.coordinator.asyncio.sleep", tick)
    c._keep_alive_ticks = 2
    poll = asyncio.create_task(
        c._keep_alive_loop()
        if producer == "keepalive"
        else c.refresh_state(RefreshRequest(refresh_all=True))
        if producer == "refresh"
        else c.async_observe_effect({"is_on": True, "brightness_pct": 15, "color_mode": c.color_mode})
        if producer == "observe"
        else c.async_refresh_segments()
    )

    async def control():
        control_started.set()
        await c.async_set_segment_brightness([2, 7, 14], 100)

    task = None
    try:
        await asyncio.wait_for(sent.wait(), 1)
        task = asyncio.create_task(control())
        await control_started.wait()
        await sleep(0)
        assert not control_writes and not task.done()
        revision = c._field_revisions["segment_colors"]
        for reply in old_pages[:4] + old_pages[:1]:  # a duplicate is not page five
            receive(None, bytearray(reply))
        corrupt = bytearray(old_pages[4])
        corrupt[-1] ^= 1
        receive(None, corrupt)
        await sleep(0)
        assert c._field_revisions["segment_colors"] == revision
        assert not control_writes and not task.done()
        receive(None, bytearray(old_pages[4]))
        if applied:
            await asyncio.wait_for(task, 1)
        else:
            with pytest.raises(RuntimeError, match="Failed to confirm segment brightness"):
                await asyncio.wait_for(task, 1)
        assert control_writes == [command] and c.control_write_attempts == 1
        assert query_count == 10
        assert c.segment_colors == colors and c.segment_brightness == levels
        assert c.segment_state_source == "observed"
        assert not c._segment_query_incomplete
    finally:
        for pending in (poll, task):
            if pending is not None:
                pending.cancel()
        await asyncio.gather(*(p for p in (poll, task) if p is not None), return_exceptions=True)


@pytest.mark.parametrize("ending", ["timeout", "cancel", "write_error"])
async def test_abandoned_batch_requires_new_connection_even_after_late_pages(
    device, monkeypatch, virtual_clock, ending
):
    c, client, receive = device
    old_pages = pages([50] * 15)
    sent = asyncio.Event()

    async def write(_uuid, packet, **kwargs):
        if packet == build_segment_query(5):
            sent.set()
            if ending == "write_error":
                raise TimeoutError("ambiguous query write")
        else:
            receive(None, bytearray(old_pages[packet[2] - 1]))

    client.write_gatt_char = AsyncMock(side_effect=write)
    task = asyncio.create_task(c.async_refresh_segments(timeout=0.01 if ending == "timeout" else 1))
    await asyncio.wait_for(sent.wait(), 1)
    if ending == "cancel":
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    elif ending == "write_error":
        with pytest.raises(TimeoutError, match="ambiguous"):
            await task
    else:
        assert await task is False
    assert c._segment_query_incomplete
    # A late complete set is not permission to reuse the abandoned connection.
    receive(None, bytearray(old_pages[4]))
    assert c._segment_query_incomplete
    assert c._field_revisions.get("segment_colors", 0) == 0
    attempts = client.write_gatt_char.await_count
    async with c._control_arbiter.hold(ControlIntent.USER):
        assert not await c._send_state_queries()
    with pytest.raises(BleakError, match="Incomplete segment query"):
        await c.async_preview_write(build_segment_brightness([1], 100))
    assert client.write_gatt_char.await_count == attempts and c.control_write_attempts == 0

    # Exercise the normal reconnect decision, stopping at the connection provider.
    connect = AsyncMock(side_effect=BleakError("offline test boundary"))
    monkeypatch.setattr("custom_components.ha_govee_led_ble.coordinator.async_establish_ble_connection", connect)
    async with c._control_arbiter.hold(ControlIntent.USER):
        async with c._lock:
            with pytest.raises(BleakError, match="offline test boundary"):
                await c._ensure_connected()
    client.disconnect.assert_awaited_once()
    connect.assert_awaited_once()
    assert connect.call_args.kwargs["use_services_cache"] is True
    assert not c.fresh_services_required and not c._segment_query_incomplete
    assert c._segment_query_colors is None and not c._segment_groups_observed
    # The old subscription cannot publish into a replacement connection.
    c._client = MagicMock(is_connected=True, disconnect=AsyncMock())
    for reply in pages([100] * 15):
        receive(None, bytearray(reply))
    assert c._field_revisions.get("segment_colors", 0) == 0


async def test_optional_segment_timeout_keeps_basic_poll_but_not_connection_reusable(device, virtual_clock):
    c, client, receive = device
    c._present = True
    replies = {
        build_power_query(): _packet(0xAA, 1, [1]),
        build_brightness_query(): _packet(0xAA, 4, [15]),
        build_colour_mode_query(): _packet(0xAA, 5, [0x15]),
    }

    async def write(_uuid, packet, **kwargs):
        if packet in replies:
            receive(None, bytearray(replies[packet]))

    client.write_gatt_char = AsyncMock(side_effect=write)
    async with c._control_arbiter.hold(ControlIntent.BACKGROUND):
        assert await c.refresh_state(
            RefreshRequest(refresh_all=True, required_domains=c.profile.setup_required_read_domains, timeout=0.01)
        )
    assert c.is_on and c.brightness_pct == 15 and c.available
    assert c._segment_query_incomplete and c.segment_state_source == "initial"
    assert c._field_revisions.get("segment_colors", 0) == 0
    client.disconnect.assert_not_awaited()
    c._renew_foreground_lease.assert_called_once()
    assert c.control_write_attempts == 0


@pytest.mark.parametrize("producer", ["segments", "refresh", "observe", "background"])
@pytest.mark.parametrize("phase", ["collection", "write", "healthy"])
async def test_one_deadline_rejects_late_pages_even_before_timeout_waiter(device, virtual_clock, producer, phase):
    c, client, receive = device
    start = asyncio.get_running_loop().time()
    basic = {
        build_power_query(): _packet(0xAA, 1, [1]),
        build_brightness_query(): _packet(0xAA, 4, [15]),
        build_colour_mode_query(): _packet(0xAA, 5, [0x15]),
    }
    replies = pages([50] * 15)

    def complete():
        # Model an event-loop stall: callbacks deliver the complete batch before
        # asyncio gets to run its expired timer. No real settling delay is needed.
        virtual_clock.vtime = start + (0.005 if phase == "healthy" else 0.043)
        for reply in replies:
            receive(None, bytearray(reply))

    async def write(_uuid, packet, **kwargs):
        if packet in basic:
            receive(None, bytearray(basic[packet]))
        elif packet == build_segment_query(5):
            if phase == "write":
                complete()  # synchronous write completion already exceeded the budget
            else:
                asyncio.get_running_loop().call_soon(complete)

    client.write_gatt_char = AsyncMock(side_effect=write)
    if producer == "segments":
        result = await c.async_refresh_segments(timeout=0.01)
    elif producer == "refresh":
        result = await c.refresh_state(RefreshRequest(refresh_all=True, timeout=0.01))
    elif producer == "observe":
        result = await c.async_observe_effect(
            {"is_on": True, "brightness_pct": 15, "color_mode": coordinator_module.ParsedMode.COLOUR}, timeout=0.01
        )
    else:
        async with c._control_arbiter.hold(ControlIntent.BACKGROUND):
            result = await c._send_state_queries(deadline=start + 0.01)
    # Basic observations were timely even when optional segment collection expires.
    if producer == "segments":
        assert result is (phase == "healthy")
    else:
        assert result is True
    assert c._segment_query_incomplete is (phase != "healthy")
    assert (c.segment_state_source == "observed") is (phase == "healthy")
    assert c._field_revisions.get("segment_colors", 0) == (1 if phase == "healthy" else 0)
    assert c.control_write_attempts == 0
    assert not c._lock.locked() and not c._control_arbiter.locked()


@pytest.mark.parametrize("producer", ["segments", "refresh", "observe", "background"])
async def test_stalled_segment_query_write_is_bounded_and_releases_locks(device, producer, virtual_clock):
    c, client, receive = device
    cancelled = asyncio.Event()
    basic = {
        build_power_query(): _packet(0xAA, 1, [1]),
        build_brightness_query(): _packet(0xAA, 4, [15]),
        build_colour_mode_query(): _packet(0xAA, 5, [0x15]),
    }

    async def write(_uuid, packet, **kwargs):
        if packet in basic:
            receive(None, bytearray(basic[packet]))
        else:
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

    client.write_gatt_char = AsyncMock(side_effect=write)
    async with asyncio.timeout(1):  # watchdog, not a settling delay
        if producer == "segments":
            assert not await c.async_refresh_segments(timeout=0.01)
        elif producer == "refresh":
            assert await c.refresh_state(RefreshRequest(refresh_all=True, timeout=0.01))
        elif producer == "observe":
            assert (
                await c.async_observe_effect(
                    {"is_on": True, "brightness_pct": 15, "color_mode": coordinator_module.ParsedMode.COLOUR},
                    timeout=0.01,
                )
                is True
            )
        else:
            async with c._control_arbiter.hold(ControlIntent.BACKGROUND):
                assert await c._send_state_queries(deadline=asyncio.get_running_loop().time() + 0.01)
    assert cancelled.is_set() and c._segment_query_incomplete
    assert c.control_write_attempts == 0
    assert not c._lock.locked() and not c._control_arbiter.locked()


async def test_observation_does_not_restart_timeout_after_segment_collection(device, monkeypatch, virtual_clock):
    c, client, receive = device
    start = asyncio.get_running_loop().time()
    replies = pages([50] * 15)

    async def write(_uuid, packet, **kwargs):
        if packet == build_brightness_query():
            receive(None, bytearray(_packet(0xAA, 4, [15])))
        elif packet == build_colour_mode_query():
            receive(None, bytearray(_packet(0xAA, 5, [0x15])))
        elif packet == build_segment_query(5):
            virtual_clock.vtime = start + 0.03
            for reply in replies:
                receive(None, bytearray(reply))

    wait = c._wait_for_revisions
    deadlines = []

    async def wait_with_late_power(fields, domains, deadline, **kwargs):
        deadlines.append(deadline)
        if "is_on" in fields:
            virtual_clock.vtime = start + 0.05
            receive(None, bytearray(_packet(0xAA, 1, [1])))
        return await wait(fields, domains, deadline, **kwargs)

    monkeypatch.setattr(c, "_wait_for_revisions", wait_with_late_power)
    client.write_gatt_char = AsyncMock(side_effect=write)
    assert (
        await c.async_observe_effect(
            {"is_on": True, "brightness_pct": 15, "color_mode": coordinator_module.ParsedMode.COLOUR}, timeout=0.04
        )
        is None
    )
    assert deadlines == [start + 0.04, start + 0.04]
    assert not c._segment_query_incomplete


@pytest.mark.parametrize("producer", ["refresh", "observe"])
async def test_transmission_time_is_subtracted_from_collection_budget(device, monkeypatch, virtual_clock, producer):
    c, client, receive = device
    start = asyncio.get_running_loop().time()
    replies = pages([50] * 15)
    basic = {
        build_power_query(): _packet(0xAA, 1, [1]),
        build_brightness_query(): _packet(0xAA, 4, [15]),
        build_colour_mode_query(): _packet(0xAA, 5, [0x15]),
    }

    async def write(_uuid, packet, **kwargs):
        if packet in basic:
            receive(None, bytearray(basic[packet]))
        elif packet == build_segment_query(5):
            virtual_clock.vtime = start + 0.03

    wait = c._wait_for_revisions
    deadlines = []

    async def collect(fields, domains, deadline, **kwargs):
        deadlines.append(deadline)
        if "segment_colors" in fields:
            virtual_clock.vtime = start + 0.05  # beyond original .04, inside a restarted .03+.04
            for reply in replies:
                receive(None, bytearray(reply))
        return await wait(fields, domains, deadline, **kwargs)

    monkeypatch.setattr(c, "_wait_for_revisions", collect)
    client.write_gatt_char = AsyncMock(side_effect=write)
    if producer == "refresh":
        assert await c.refresh_state(RefreshRequest(refresh_all=True, timeout=0.04))
    else:
        assert await c.async_observe_effect(
            {"is_on": True, "brightness_pct": 15, "color_mode": coordinator_module.ParsedMode.COLOUR}, timeout=0.04
        )
    assert deadlines and all(d == start + 0.04 for d in deadlines)
    assert c._segment_query_incomplete and c.control_write_attempts == 0


@pytest.mark.parametrize("change", ["disconnect", "subscription", "profile"])
async def test_complete_pages_cannot_confirm_changed_connection_or_profile(device, virtual_clock, change):
    c, client, receive = device
    sent = asyncio.Event()

    async def write(_uuid, packet, **kwargs):
        if packet == build_segment_query(5):
            sent.set()

    client.write_gatt_char = AsyncMock(side_effect=write)
    task = asyncio.create_task(c.async_refresh_segments(timeout=0.02))
    await asyncio.wait_for(sent.wait(), 1)
    for reply in pages([50] * 15):
        receive(None, bytearray(reply))
    if change == "disconnect":
        c._disconnected_callback(client)
    elif change == "subscription":
        c._notification_token = object()
    else:
        c._profile_generation += 1
    assert await task is False
    assert not c._control_arbiter.locked() and not c._lock.locked()
    assert c.control_write_attempts == 0


@pytest.mark.parametrize("device", ["H617A", "H7020"], indirect=True)
@pytest.mark.parametrize("external_cancel", [False, True])
async def test_plaintext_query_cancellation_bounds_stalled_disconnect(virtual_clock, device, external_cancel):
    c, client, receive = device
    session = c._encryption = GoveeEncryptionSession()
    client.services = []
    await session.async_select(client, advertised=False)
    assert session.ready and session.version == 0
    writing, disconnecting, disconnected = asyncio.Event(), asyncio.Event(), asyncio.Event()
    revision = c._field_revisions.get("segment_colors", 0)

    async def write(*args, **kwargs):
        writing.set()
        await asyncio.Event().wait()

    async def disconnect():
        disconnecting.set()
        # Invalidation must precede the first potentially stalled cleanup await.
        assert c._notification_token is None
        assert not session.ready and session._key is session._client_iv is session._device_iv is None
        for reply in pages([50] * 15):
            receive(None, bytearray(reply))
        assert c._field_revisions.get("segment_colors", 0) == revision
        try:
            await asyncio.Event().wait()
        finally:
            disconnected.set()

    client.write_gatt_char = AsyncMock(side_effect=write)
    client.disconnect.side_effect = disconnect
    task = asyncio.create_task(c.async_refresh_segments(timeout=0.005))
    try:
        await asyncio.wait_for(writing.wait(), 1)
        if external_cancel:
            task.cancel()
        # asyncio.wait does not cancel the query: a watchdog cancellation must not
        # accidentally rescue the unbounded cleanup being tested.
        done, _ = await asyncio.wait({task}, timeout=0.1)
        assert task in done, "query deadline left cleanup holding the locks"
        if external_cancel:
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            assert await task is False
        assert disconnecting.is_set() and disconnected.is_set()
        client.disconnect.assert_awaited_once()
        assert c._client is None and c._intentional_disconnect_client is None
        assert not c._segment_query_incomplete and c._segment_query_colors is None
        assert not c._lock.locked() and not c._control_arbiter.locked()
        assert c.control_write_attempts == 0
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("page", [1, 2])
async def test_query_transform_rejection_only_latches_after_physical_attempt(device, monkeypatch, page):
    c, client, receive = device
    replies = pages([50] * 15)

    def transform(packet):
        if packet == build_segment_query(page):
            raise ValueError("rejected query transform")
        return packet

    async def write(_uuid, packet, **kwargs):
        if packet == build_power_query():
            receive(None, bytearray(_packet(0xAA, 1, [1])))
            return
        assert c._segment_query_incomplete  # installed before even synchronous RX
        receive(None, bytearray(replies[packet[2] - 1]))

    c.profile = replace(c.profile, outbound_transform=transform)
    client.write_gatt_char = AsyncMock(side_effect=write)
    with pytest.raises(ValueError, match="rejected query transform"):
        await c.async_refresh_segments()
    assert client.write_gatt_char.await_count == page
    assert c._segment_query_incomplete is (page > 1)
    client.disconnect.assert_not_awaited()
    if page == 1:
        connect = AsyncMock(side_effect=AssertionError("no reconnect for a rejected first page"))
        monkeypatch.setattr(coordinator_module, "async_establish_ble_connection", connect)
        async with c._control_arbiter.hold(ControlIntent.USER):
            async with c._lock:
                assert await c._ensure_connected() is client
        connect.assert_not_awaited()
    assert c.control_write_attempts == 0
