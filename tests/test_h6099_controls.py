"""Reconstructed standalone controls; no hardware or calibration-display qualification."""

import asyncio
import time
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol
from homeassistant.const import Platform
from homeassistant.core import ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.ha_govee_led_ble.const import DOMAIN, MODEL_PROFILES, ReadDomain, device_profile, get_profile
from custom_components.ha_govee_led_ble.control_arbiter import BLEControlArbiter, ControlIntent
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_refresh import DEFAULT_REFRESH_REQUEST, RefreshRequest
from custom_components.ha_govee_led_ble.coordinator_status import decode_status_frame
from custom_components.ha_govee_led_ble.generated_protocol_adapter import (
    build_camera_health_query,
    build_installation_direction,
    build_installation_direction_query,
    build_power_on_behaviour,
    build_power_on_behaviour_query,
    parse_command,
    require_profile_packet,
)
from custom_components.ha_govee_led_ble.installation_controls import (
    async_read_installation_controls,
    async_refresh_installation_controls,
    async_set_installation_direction,
    installation_control_queries,
    installation_control_status,
    installation_direction_value,
)
from custom_components.ha_govee_led_ble.light_services import async_register_light_services
from tests.coordinator_test_support import frame


@pytest.mark.parametrize("value,code", [("previous", 0), ("on", 1), ("off", 2)])
@pytest.mark.parametrize("reply", ["match", "mismatch", "unavailable", "unknown", "missing"])
async def test_power_on_setting_requires_fresh_ordinary_readback(hass, monkeypatch, value, code, reply):
    model, query_hex = "H6097", "aa4102"
    c = GoveeBLECoordinator(hass, "11:22:33:44:55:66", model, configuration_url=None)
    c.pact_type, c.pact_code = 2, 1
    c._resolve_device_profile()
    c._notify_started_monotonic = time.monotonic()
    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    c._client = client
    monkeypatch.setattr(c, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(c, "_renew_foreground_lease", lambda: None)
    c.power_on_behaviour = value
    write = build_power_on_behaviour(value, c.profile)
    query = build_power_on_behaviour_query(c.profile)
    assert write == frame(f"334102{code:02x}") and query == frame(query_hex)
    for packet in (write, query):
        require_profile_packet(packet, c.profile)
        with pytest.raises(ValueError):
            require_profile_packet(packet, replace(c.profile, supports_power_on_behaviour=False))
    actual = (code + 1) % 3 if reply == "mismatch" else 255 if reply == "unknown" else code

    async def respond(_uuid, packet, **kwargs):
        if packet == query and reply != "missing":
            c._notify_callback(None, bytearray(frame(f"aa41{0 if reply == 'unavailable' else 2:02x}{actual:02x}")))

    client.write_gatt_char.side_effect = respond
    if reply in {"missing", "unknown", "unavailable"}:
        monkeypatch.setattr(c, "_wait_for_revisions", AsyncMock(return_value=False))
    if reply == "match":
        await c.async_set_power_on_behaviour(value)
        assert c.power_on_behaviour == value and c._field_revisions["power_on_behaviour"] > 0
    else:
        with pytest.raises(ValueError, match="did not (confirm|provide)"):
            await c.async_set_power_on_behaviour(value)
        if reply != "mismatch":
            assert c.power_on_behaviour == value and c._field_revisions.get("power_on_behaviour", 0) == 0
    assert [call.args[1] for call in client.write_gatt_char.await_args_list] == [write, query]
    c._clear_client_state(client)
    assert c.power_on_behaviour is None


@pytest.mark.parametrize(
    "model,query_hex",
    [("H6097", "aa4102"), ("H1AB2", "aa4100"), ("H8604", "aa4102"), ("H7025", "aa4100")],
)
def test_power_on_setting_packet_contract_uses_each_profiles_query(model, query_hex):
    profile = device_profile(model, 2, 1)
    for value, code in (("previous", 0), ("on", 1), ("off", 2)):
        write = build_power_on_behaviour(value, profile)
        query = build_power_on_behaviour_query(profile)
        assert write == frame(f"334102{code:02x}") and query == frame(query_hex)
        for packet in (write, query):
            require_profile_packet(packet, profile)
            with pytest.raises(ValueError):
                require_profile_packet(packet, replace(profile, supports_power_on_behaviour=False))


@pytest.mark.parametrize("model", ["H1AB2", "H8604"])
@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("aa410200", "previous"),
        ("aa410201", "on"),
        ("aa410202", "off"),
        ("aa410000", None),
        ("aa4102ff", None),
    ],
)
def test_native_power_on_reply_contract_preserves_availability_and_unknown_state(hass, model, reply, expected):
    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", model, configuration_url=None)
    coordinator.pact_type, coordinator.pact_code = 2, 1
    coordinator._resolve_device_profile()

    coordinator._notify_callback(None, bytearray(frame(reply)))

    assert coordinator.power_on_behaviour == expected
    assert coordinator._field_revisions.get("power_on_behaviour", 0) == int(expected is not None)


@pytest.mark.parametrize(
    ("reply", "expected_state", "expected_open_flag"),
    [
        ("aa410000", "previous", 0),
        ("aa410001", "on", 0),
        ("aa410002", "off", 0),
        ("aa410100", "previous", 1),
        ("aa410102", "off", 1),
        ("aa4101ff", None, None),
    ],
)
def test_h7025_power_on_reply_keeps_open_flag_separate_from_state(hass, reply, expected_state, expected_open_flag):
    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H7025", configuration_url=None)
    coordinator._notify_callback(None, bytearray(frame(reply)))
    assert coordinator.power_on_behaviour == expected_state
    assert coordinator.power_on_open_flag == expected_open_flag
    assert coordinator._field_revisions.get("power_on_behaviour", 0) == int(expected_state is not None)


async def test_h7025_power_on_select_entity_round_trips_ordinary_register(hass, monkeypatch):
    from types import SimpleNamespace

    from custom_components.ha_govee_led_ble.select import GoveeBLEPowerOnBehaviourSelect

    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H7025", configuration_url=None)
    coordinator._notify_started_monotonic = time.monotonic()
    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    coordinator._client = client
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(coordinator, "_renew_foreground_lease", lambda: None)
    entity = GoveeBLEPowerOnBehaviourSelect(SimpleNamespace(runtime_data=coordinator))
    entity.hass = hass
    entity.async_write_ha_state = MagicMock()

    state_code = 0

    async def respond(_uuid, packet, **_kwargs):
        nonlocal state_code
        if packet[:3] == b"\x33\x41\x02":
            state_code = packet[3]
            coordinator._notify_callback(None, bytearray(frame("334100")))
        elif packet[:3] == b"\xaa\x41\x00":
            # Reply carries open_flag=0 independent of state_code.
            coordinator._notify_callback(None, bytearray(frame(f"aa4100{state_code:02x}")))

    client.write_gatt_char.side_effect = respond
    for option, code in (("on", 1), ("off", 2), ("previous", 0)):
        await entity.async_select_option(option)
        assert entity.current_option == option
        assert coordinator.power_on_open_flag == 0
        assert client.write_gatt_char.await_args_list[-2].args[1] == frame(f"334102{code:02x}")
        assert client.write_gatt_char.await_args_list[-1].args[1] == frame("aa4100")


def test_exact_builders_and_generic_status_root() -> None:
    profile = get_profile("H6099")
    domains = {ReadDomain.INSTALLATION_DIRECTION, ReadDomain.CAMERA_HEALTH}
    assert domains <= profile.read_domains
    assert not domains & profile.setup_required_read_domains
    assert build_installation_direction_query("H6099") == frame("aa30")
    assert build_camera_health_query("H6099") == frame("aa32")
    assert installation_control_queries("H6099", profile) == (frame("aa30"), frame("aa32"))
    assert installation_control_queries("H6199", get_profile("H6199")) == ()
    for value in (2, 3, 4, 5):
        packet = build_installation_direction(value, "H6099")
        assert packet == frame(f"3330{value:02x}")
        parsed = parse_command(packet, "H6099")
        assert parsed is not None
        assert parsed.opcode.name == "installation_direction" and parsed.body.value == value
        decoded = decode_status_frame(frame(f"aa30{value:02x}abcd"), "H6099")
        assert decoded is not None
        assert decoded.domain is ReadDomain.INSTALLATION_DIRECTION
        assert decoded.generated.body.unknown_tail.startswith(bytes.fromhex("abcd"))
        assert installation_control_status(decoded, profile) == {"installation_direction": value}
    for value, expected in ((0, "absent"), (1, "healthy"), (2, "incompatible"), (3, "unknown"), (255, "unknown")):
        decoded = decode_status_frame(frame(f"aa32{value:02x}"), "H6099")
        assert decoded is not None
        assert decoded.domain is ReadDomain.CAMERA_HEALTH
        assert installation_control_status(decoded, profile) == {"camera_health": expected}
    for prefix in ("aa3000", "aa3001", "aa30ff"):
        assert installation_control_status(decode_status_frame(frame(prefix), "H6099"), profile) == {
            "installation_direction": None
        }
    assert installation_control_status(decode_status_frame(frame("aa3101"), "H6099"), profile) == {}
    assert decode_status_frame(frame("aa3201")[:-1], "H6099") is None
    assert decode_status_frame(frame("aa3201")[:-1] + b"\0", "H6099") is None


@pytest.mark.parametrize("value", [True, False, 2.0, 2.5, None, -1, 0, 1, 6, 255, "2.0", "02", "left"])
def test_invalid_values_are_not_coerced(value) -> None:
    with pytest.raises(vol.Invalid):
        installation_direction_value(value)
    with pytest.raises(ValueError):
        build_installation_direction(value, "H6099")


def test_profile_gates_and_grammar_direction(monkeypatch) -> None:
    for model in ("H617A", "H6199", "H9999"):
        for builder in (build_installation_direction_query, build_camera_health_query):
            with pytest.raises(ValueError):
                builder(model)
        with pytest.raises(ValueError):
            build_installation_direction(2, model)
    profile = replace(get_profile("H6099"), supports_installation_direction=False)
    monkeypatch.setitem(MODEL_PROFILES, "H6099", profile)
    with pytest.raises(ValueError):
        build_installation_direction(2, "H6099")
    assert build_installation_direction_query("H6099") == frame("aa30")
    monkeypatch.setitem(MODEL_PROFILES, "H6099", replace(profile, command_grammar="H6199"))
    with pytest.raises(ValueError):
        build_camera_health_query("H6099")
    decoded = decode_status_frame(frame("aa3201"), "H6099")
    assert installation_control_status(decoded, profile) == {"camera_health": "healthy"}
    assert (
        installation_control_status(
            decoded, replace(profile, read_domains=frozenset(), setup_required_read_domains=frozenset())
        )
        == {}
    )


def test_light_service_registration(hass) -> None:
    with patch("custom_components.ha_govee_led_ble.light_services.register_device_light_service") as register:
        async_register_light_services(hass)
    calls = {call.args[2]: call.kwargs for call in register.call_args_list}
    write = calls["set_installation_direction"]
    assert write["entity_domain"] is Platform.LIGHT
    assert write["func"] is async_set_installation_direction
    schema = vol.Schema(write["schema"])
    for value in (2, 3, 4, 5):
        assert schema({"value": str(value)}) == {"value": value}
    for data in ({}, {"value": 1}, {"value": 2.5}, {"value": 2, "corner": "left"}):
        with pytest.raises(vol.Invalid):
            schema(data)
    assert calls["read_installation_controls"]["supports_response"] is SupportsResponse.ONLY
    assert calls["read_installation_controls"]["func"] is async_read_installation_controls


async def test_services_preflight_freshness_and_no_optimistic_state(hass, mock_coordinator) -> None:
    coordinator = mock_coordinator
    coordinator.model = "H6099"
    coordinator.profile = get_profile("H6099")
    coordinator._control_arbiter = BLEControlArbiter()
    coordinator.installation_direction = 3
    coordinator.camera_health = "healthy"
    entity = SimpleNamespace(coordinator=coordinator, _async_supersede_preview=AsyncMock())
    call = ServiceCall(hass, DOMAIN, "set_installation_direction", {"value": 4})
    with pytest.raises(ServiceValidationError) as exc:
        await async_set_installation_direction(
            entity, ServiceCall(hass, DOMAIN, "set_installation_direction", {"value": 2.5})
        )
    assert exc.value.translation_domain == DOMAIN
    assert exc.value.translation_key == "invalid_control_request"
    entity._async_supersede_preview.assert_not_awaited()
    coordinator.async_write_effect_sequence.assert_not_awaited()
    assert await async_read_installation_controls(entity, call) == {
        "installation_direction": None,
        "camera_health": "unknown",
    }
    with pytest.raises(HomeAssistantError) as command_exc:
        await async_set_installation_direction(entity, call)
    assert command_exc.value.translation_domain == DOMAIN
    assert command_exc.value.translation_key == "device_command_failed"
    assert coordinator.installation_direction == 3
    coordinator.async_write_effect_sequence.assert_awaited_once_with((frame("333004"),), intent=ControlIntent.USER)

    async def refresh(request=DEFAULT_REFRESH_REQUEST):
        assert request == RefreshRequest(
            refresh_all=True,
            required_domains=frozenset({ReadDomain.INSTALLATION_DIRECTION, ReadDomain.CAMERA_HEALTH}),
        )
        for prefix in ("aa3004", "aa3200"):
            decoded = decode_status_frame(frame(prefix), "H6099")
            for key, value in installation_control_status(decoded, coordinator.profile).items():
                setattr(coordinator, key, value)
            coordinator._domain_revisions[decoded.domain] = coordinator._domain_revisions.get(decoded.domain, 0) + 1
        return True

    coordinator.refresh_state.side_effect = refresh
    await async_set_installation_direction(entity, call)
    assert coordinator.installation_direction == 4 and coordinator.camera_health == "absent"
    coordinator.refresh_state.side_effect = None
    assert await async_read_installation_controls(entity, call) == {
        "installation_direction": None,
        "camera_health": "unknown",
    }

    async def direction_only(_request):
        coordinator._domain_revisions[ReadDomain.INSTALLATION_DIRECTION] += 1
        return False

    coordinator.refresh_state.side_effect = direction_only
    assert await async_read_installation_controls(entity, call) == {
        "installation_direction": 4,
        "camera_health": "unknown",
    }
    coordinator.async_write_effect_sequence.side_effect = RuntimeError("transport failed")
    with pytest.raises(RuntimeError, match="transport failed"):
        await async_set_installation_direction(entity, call)
    assert coordinator.installation_direction == 4
    coordinator.profile = get_profile("H6199")
    entity._async_supersede_preview.reset_mock()
    with pytest.raises(ServiceValidationError) as exc:
        await async_read_installation_controls(entity, call)
    assert exc.value.translation_domain == DOMAIN
    assert exc.value.translation_key == "unsupported_model"
    assert exc.value.translation_placeholders == {"service": "read_installation_controls", "model": "H6099"}
    with pytest.raises(ServiceValidationError):
        await async_set_installation_direction(entity, call)
    entity._async_supersede_preview.assert_not_awaited()


async def test_h8604_installation_direction_does_not_require_camera_health(hass, mock_coordinator) -> None:
    coordinator = mock_coordinator
    coordinator.model = "H8604"
    coordinator.profile = device_profile("H8604", 2, 1)
    coordinator._control_arbiter = BLEControlArbiter()
    coordinator.installation_direction = 3
    coordinator._domain_revisions[ReadDomain.INSTALLATION_DIRECTION] = 0
    entity = SimpleNamespace(coordinator=coordinator, _async_supersede_preview=AsyncMock())

    async def refresh(request=DEFAULT_REFRESH_REQUEST):
        assert request == RefreshRequest(
            refresh_all=True,
            required_domains=frozenset({ReadDomain.INSTALLATION_DIRECTION}),
        )
        coordinator.installation_direction = 4
        coordinator._domain_revisions[ReadDomain.INSTALLATION_DIRECTION] += 1
        return True

    coordinator.refresh_state.side_effect = refresh
    call = ServiceCall(hass, DOMAIN, "set_installation_direction", {"value": 4})

    assert await async_read_installation_controls(entity, call) == {
        "installation_direction": 4,
        "camera_health": "unknown",
    }
    await async_set_installation_direction(entity, call)

    coordinator.async_write_effect_sequence.assert_awaited_once_with((frame("333004"),), intent=ControlIntent.USER)


@pytest.mark.parametrize("replies", [("aa3004", "aa3201"), ("aa3004",), ("aa3202",), ()])
async def test_concrete_controls_optional_refresh_and_independent_freshness(hass, monkeypatch, virtual_clock, replies):
    c = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H6099", configuration_url="test")
    client = SimpleNamespace(is_connected=True, write_gatt_char=AsyncMock(), disconnect=AsyncMock())
    c._client = client
    monkeypatch.setattr(c, "_ensure_connected", AsyncMock(return_value=client))
    refresh = c.refresh_state

    async def immediate_refresh(request=DEFAULT_REFRESH_REQUEST):
        return await refresh(replace(request, timeout=0.1))

    monkeypatch.setattr(c, "refresh_state", immediate_refresh)
    for prefix in ("aa3002", "aa3201"):
        c._notify_callback(None, bytearray(frame(prefix)))

    async def respond(_uuid, packet, **kwargs):
        for prefix in ("aa0101", "aa042a", "aa0515011194", *replies):
            c._notify_callback(None, bytearray(frame(prefix)))
        if packet[:2] == b"\xaa\xa5":
            count = min(4, 15 - (packet[2] - 1) * 4)
            c._notify_callback(None, bytearray(frame(packet[:3].hex() + "64010203" * count)))

    client.write_gatt_char.side_effect = respond
    assert await c.refresh_state(
        RefreshRequest(refresh_all=True, required_domains=c.profile.setup_required_read_domains)
    )
    packets = [call.args[1] for call in client.write_gatt_char.await_args_list]
    assert frame("aa30") in packets and frame("aa32") in packets
    assert await async_refresh_installation_controls(c) == {
        "installation_direction": 4 if "aa3004" in replies else None,
        "camera_health": "healthy" if "aa3201" in replies else "incompatible" if "aa3202" in replies else "unknown",
    }
    client.disconnect.assert_not_awaited()
    for prefix in ("aa30ff", "aa32ff"):
        c._notify_callback(None, bytearray(frame(prefix)))
    assert c.installation_direction is None and c.camera_health == "unknown"
    revisions = dict(c._field_revisions)
    c._notify_callback(None, bytearray(frame("333004")))
    assert c._field_revisions == revisions
    c._clear_client_state(client)
    assert c.installation_direction is None and c.camera_health == "unknown"


@pytest.mark.parametrize("reply", [True, False])
async def test_concrete_direction_write_requires_fresh_readback(hass, monkeypatch, virtual_clock, reply):
    c = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H6099", configuration_url="test")
    c.installation_direction = 4
    client = SimpleNamespace(is_connected=True, write_gatt_char=AsyncMock(), disconnect=AsyncMock())
    c._client = client
    monkeypatch.setattr(c, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(c, "_renew_foreground_lease", lambda: None)
    refresh = c.refresh_state

    async def immediate_refresh(request=DEFAULT_REFRESH_REQUEST):
        return await refresh(replace(request, timeout=0.01))

    monkeypatch.setattr(c, "refresh_state", immediate_refresh)

    async def respond(_uuid, packet, **kwargs):
        if packet[0] == 0x33:
            assert c.installation_direction == 4 and not c._field_revisions
        elif reply and packet == frame("aa30"):
            c._notify_callback(None, bytearray(frame("aa3004")))

    client.write_gatt_char.side_effect = respond
    entity = SimpleNamespace(coordinator=c, _async_supersede_preview=AsyncMock())
    call = ServiceCall(hass, DOMAIN, "set_installation_direction", {"value": 4})
    if reply:
        await async_set_installation_direction(entity, call)
    else:
        with pytest.raises(HomeAssistantError) as exc:
            await async_set_installation_direction(entity, call)
        assert exc.value.translation_domain == DOMAIN
        assert exc.value.translation_key == "device_command_failed"
    assert [call.args[1] for call in client.write_gatt_char.await_args_list if call.args[1][0] == 0x33] == [
        frame("333004")
    ]
    assert c.control_write_attempts == 1 and not c.is_on and c.video_mode == "off"


async def test_queued_read_does_not_claim_external_replies(hass, monkeypatch, virtual_clock):
    c = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H6099", configuration_url="test")
    client = SimpleNamespace(is_connected=True, write_gatt_char=AsyncMock(), disconnect=AsyncMock())
    c._client = client
    monkeypatch.setattr(c, "_ensure_connected", AsyncMock(return_value=client))
    refresh = c.refresh_state

    async def immediate_refresh(request=DEFAULT_REFRESH_REQUEST):
        return await refresh(replace(request, timeout=0.01))

    monkeypatch.setattr(c, "refresh_state", immediate_refresh)
    async with c._control_arbiter.hold(ControlIntent.USER):
        read = asyncio.create_task(async_refresh_installation_controls(c))
        await asyncio.sleep(0)
        assert not read.done() and c._control_arbiter._waiters
        client.write_gatt_char.assert_not_awaited()
        for prefix in ("aa3004", "aa3201"):
            c._notify_callback(None, bytearray(frame(prefix)))
        assert c.installation_direction == 4 and c.camera_health == "healthy"
    assert await read == {"installation_direction": None, "camera_health": "unknown"}
    packets = [call.args[1] for call in client.write_gatt_char.await_args_list]
    assert frame("aa30") in packets and frame("aa32") in packets
