"""A synthetic segmented lamp driven through Home Assistant services: frames out, replies in, entity state."""

import logging
from collections.abc import Iterator
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

import pytest
from bleak.exc import BleakError
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.components.light import ColorMode
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ASSUMED_STATE, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import Event, State, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util.dt import utcnow
from pytest_homeassistant.common import async_fire_time_changed, mock_restore_cache_with_extra_data
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.ha_govee_led_ble.const import CONF_CONNECTION_MODE, CONNECTION_MODE_HOLD, DOMAIN
from custom_components.ha_govee_led_ble.models.capabilities import Capability
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Lights,
    Operations,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX, REPORT_PREFIX
from tests.conftest import call, setup_loaded
from tests.fake_lamp import ADDRESS, Domain, frame, lamp_for
from tests.lamps.editors import STUDIO as MODEL

LAMP_SKU = MODEL.sku
ENTITY = f"light.govee_{MODEL.sku.lower()}"
BRIGHTNESS_REPORT = 0x20  # lamp_reports.ksy


@pytest.fixture(autouse=True)
def studio_product(monkeypatch) -> None:
    monkeypatch.setitem(MODELS, MODEL.sku, MODEL)


def writes(lamp, since: int) -> list[str]:
    """Command and upload frames sent since `since`, without queries."""
    return [data.hex()[:10] for data in lamp.written[since:] if data[0] != QUERY_PREFIX]


async def test_setup_reads_the_lamp(hass, setup_entry, lamp) -> None:
    lamp.power, lamp.brightness = True, 40
    await setup_entry(MODEL.sku)

    state = hass.states.get(ENTITY)
    assert state.state == STATE_ON
    assert state.attributes["brightness"] == round(40 * 255 / 100)
    assert state.attributes["color_mode"] == ColorMode.RGB
    assert state.attributes["rgb_color"] == (255, 255, 255)
    assert state.attributes["segment_state_source"] == "observed"
    assert not state.attributes.get(ATTR_ASSUMED_STATE)
    assert state.attributes["effect"] == "off"


async def test_power_brightness_rgb_and_kelvin(hass, setup_entry, lamp) -> None:
    await setup_entry(MODEL.sku)

    mark = len(lamp.written)
    state = await call(hass, ENTITY, brightness=128)
    assert writes(lamp, mark) == ["3301010000", "3304320000"]  # 128/255 -> 50 %
    assert (state.state, state.attributes["brightness"], lamp.brightness) == (STATE_ON, 128, 50)

    mark = len(lamp.written)
    state = await call(hass, ENTITY, rgb_color=(255, 0, 0))
    assert writes(lamp, mark) == ["33051501ff"]
    assert state.attributes["rgb_color"] == (255, 0, 0)
    assert {rgb for _level, rgb in lamp.segments} == {(255, 0, 0)}

    mark = len(lamp.written)
    state = await call(hass, ENTITY, color_temp_kelvin=3000)
    assert writes(lamp, mark) == ["33051501ff"]
    assert lamp.written[mark][7:9] == (3000).to_bytes(2)
    assert (state.attributes["color_mode"], state.attributes["color_temp_kelvin"]) == (ColorMode.COLOR_TEMP, 3000)
    assert {rgb for _level, rgb in lamp.segments} == {lamp.speaks.model.commands.kelvin(3000)[1]}
    assert not state.attributes.get(ATTR_ASSUMED_STATE)

    await hass.services.async_call("light", "turn_off", {"entity_id": ENTITY}, blocking=True)
    assert hass.states.get(ENTITY).state == STATE_OFF
    assert lamp.written[-2].hex()[:6] == "330100"


async def test_scene_and_music_then_back_to_static(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_entry(MODEL.sku)

    mark = len(lamp.written)
    state = await call(hass, ENTITY, effect="Forest")
    sent = writes(lamp, mark)
    assert sent[0].startswith("a300") and sent[-1] == "3305047308"  # layered body upload, then its selector
    assert (state.attributes["effect"], state.attributes["color_mode"]) == ("Forest", ColorMode.BRIGHTNESS)
    assert state.attributes["rgb_color"] is None and state.attributes["segment_colors"] is None

    mark = len(lamp.written)
    state = await call(hass, ENTITY, effect="Music: Energetic")  # an accepted alias
    assert writes(lamp, mark) == ["3301010000", "3305130563"]
    assert state.attributes["effect"] == "Energetic [Reactive]"  # a scene has the same name

    mark = len(lamp.written)
    state = await call(hass, ENTITY, effect="off")
    assert writes(lamp, mark) == ["33051501ff", "3305150264"]  # the retained white palette, then its levels
    assert (state.attributes["effect"], state.attributes["rgb_color"]) == ("off", (255, 255, 255))

    await call(hass, ENTITY, effect="Forest")
    mark = len(lamp.written)
    state = await call(hass, ENTITY, effect="off", rgb_color=(255, 0, 0))
    assert writes(lamp, mark) == ["33051501ff"]  # the colour alone leaves the effect
    assert (state.attributes["effect"], state.attributes["rgb_color"]) == ("off", (255, 0, 0))


async def test_effect_off_refuses_static_snapshot_across_model_change(hass, setup_entry, lamp) -> None:
    def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
        for feature in MODEL.describe(unit, spec, via, read):
            if isinstance(feature, Lights) and unit.firmware.at_least("9.00.00"):
                yield spec.layout(lights=30)
            else:
                yield feature

    with patch.dict(MODELS, {MODEL.sku: replace(MODEL, describe=describe)}):
        lamp.power = True
        await setup_entry(MODEL.sku)
        assert (await call(hass, ENTITY, effect="Forest")).attributes["effect"] == "Forest"

        lamp.versions[Domain.firmware] = b"9.00.00"
        lamp.segments = [(60, (12, 34, 56))] * len(lamp.segments)
        lamp.clients[-1].lost(lamp.clients[-1])
        mark = len(lamp.written)
        with pytest.raises(ServiceValidationError) as error:
            await call(hass, ENTITY, effect="off", brightness=128)
        assert error.value.translation_key == "invalid_control_request"
        assert not writes(lamp, mark)

        await hass.async_block_till_done()
        mark = len(lamp.written)
        state = await call(hass, ENTITY, effect="off")
        assert writes(lamp, mark) == ["330515010c", "330515023c"]
        assert state.attributes["effect"] == "off"
        assert set(lamp.segments) == {(60, (12, 34, 56))}


async def test_requested_state_is_assumed_until_its_evidence_arrives(hass, setup_entry, lamp) -> None:
    await setup_entry(MODEL.sku)
    lamp.delay[Domain.brightness] = 0.2  # the brightness reply that confirms the write comes late
    seen: list[State] = []

    @callback
    def record(event: Event) -> None:
        seen.append(event.data["new_state"])

    unsubscribe = async_track_state_change_event(hass, ENTITY, record)
    await call(hass, ENTITY, brightness=255)
    unsubscribe()

    pending = next(state for state in seen if "brightness_pct" in state.attributes.get("unconfirmed_state_fields", ()))
    assert pending.attributes["brightness"] == 255  # optimistic
    assert pending.attributes[ATTR_ASSUMED_STATE] is True
    final = hass.states.get(ENTITY)
    assert final.attributes["brightness"] == 255
    assert not final.attributes.get(ATTR_ASSUMED_STATE)
    assert "unconfirmed_state_fields" not in final.attributes


async def test_unconfirmed_write_stays_assumed(hass, setup_entry, lamp) -> None:
    await setup_entry(MODEL.sku)
    lamp.ignore_writes = True

    state = await call(hass, ENTITY, brightness=26)

    assert state.attributes["brightness"] == 26  # optimistic
    assert state.attributes[ATTR_ASSUMED_STATE] is True
    assert "brightness_pct" in state.attributes["unconfirmed_state_fields"]


async def test_acknowledged_colour_the_lamp_ignored_is_corrected_by_the_next_full_read(hass, setup_entry, lamp) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    lamp.ignore_writes = True

    state = await call(hass, ENTITY, rgb_color=(0, 0, 255))
    assert state.attributes["rgb_color"] == (0, 0, 255)  # the ACK confirms it

    lamp.clients[-1].lost(lamp.clients[-1])  # the lamp ends the link; the next poll reconnects and reads everything
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).attributes["rgb_color"] == (255, 255, 255)


async def test_a_brightness_the_lamp_reports_unasked_is_shown(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_entry(MODEL.sku)

    lamp.clients[-1].notify(frame(REPORT_PREFIX, BRIGHTNESS_REPORT, 40))  # the lamp's own button
    await hass.async_block_till_done()

    assert hass.states.get(ENTITY).attributes["brightness"] == round(40 * 255 / 100)


async def test_kelvin_survives_a_restart(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    await call(hass, ENTITY, color_temp_kelvin=4000)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY)
    assert (state.attributes["color_mode"], state.attributes["color_temp_kelvin"]) == (ColorMode.COLOR_TEMP, 4000)


async def test_restore_from_a_stored_row(hass, setup_entry, lamp) -> None:
    """A stored restore-cache row keeps Kelvin when the readback shows its rendering."""
    lamp.power = True
    model = lamp.speaks.model
    lamp.segments = [(100, model.commands.kelvin(2700)[1])] * model.segments
    attributes = {"color_mode": "color_temp", "color_temp_kelvin": 2700, "effect": "off", "brightness": 255}
    extra = {"color_mode": "color_temp", "rgb_color": None, "color_temp_kelvin": 2700}
    mock_restore_cache_with_extra_data(hass, [(State(ENTITY, STATE_ON, attributes), extra)])

    await setup_entry(MODEL.sku)

    state = hass.states.get(ENTITY)
    assert (state.attributes["color_mode"], state.attributes["color_temp_kelvin"]) == (ColorMode.COLOR_TEMP, 2700)


async def test_entity_id_change_happens_in_place(hass, setup_entry, lamp) -> None:
    await setup_entry(MODEL.sku)
    await call(hass, ENTITY, rgb_color=(0, 0, 255))
    component = hass.data["entity_components"]["light"]
    light = component.get_entity(ENTITY)

    er.async_get(hass).async_update_entity(ENTITY, new_entity_id="light.desk")
    await hass.async_block_till_done()

    assert hass.states.get(ENTITY) is None
    assert hass.states.get("light.desk").attributes["rgb_color"] == (0, 0, 255)
    assert light.entity_id == "light.desk"
    assert component.get_entity("light.desk") is light


async def test_an_advertisement_reaches_identity(hass, hass_client, setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku)

    async def advertise(company: int) -> object:
        data = {company: bytes.fromhex("ec000a01")}
        inject_bluetooth_service_info(
            hass, BluetoothServiceInfo(f"ihoment_{MODEL.sku}_EEFF", ADDRESS, -60, data, {}, [], "local")
        )
        await hass.async_block_till_done()
        return (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]["protocol_ids"]

    assert await advertise(0x8800) == []  # broadcast version 0 carries no protocol ID
    assert await advertise(0x8803) == [[10, 1]]  # as Cupboard Skirt sends it: version 3, type 10 (u2be), code 1
    inject_bluetooth_service_info(
        hass, BluetoothServiceInfo("GV6195ABCDEF00", ADDRESS, -60, {0x8803: bytes.fromhex("ec000201")}, {}, [], "local")
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.device.identity.protocol_ids == {(10, 1)}


async def _advertise(hass, data: dict[int, bytes]) -> None:
    inject_bluetooth_service_info(
        hass, BluetoothServiceInfo(f"ihoment_{MODEL.sku}_EEFF", ADDRESS, -60, data, {}, [], "local")
    )
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("sku", "data"),
    [
        ("H605C", {0x8803: bytes.fromhex("ec000102")}),
        ("H6144", {}),
        ("H7046", {0x8803: bytes.fromhex("ec000901")}),
        ("H6022", {0x8803: bytes.fromhex("ec000a01"), 0x8802: bytes.fromhex("ec000b01")}),
    ],
)
async def test_discovery_rejects_protocol_conflicts_before_connecting(hass, enable_bluetooth, sku, data) -> None:
    info = BluetoothServiceInfo(f"GBK_{sku}_EEFF", ADDRESS, -60, data, {}, [], "local")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "unsupported_protocol_id")


@pytest.mark.parametrize("sku", ["H6138", "H6139", "H6159", "H6181", "H6182"])
async def test_discovery_waits_for_a_complete_named_controller(hass, enable_bluetooth, sku) -> None:
    info = BluetoothServiceInfo(f"GBK_{sku}_EEFF", ADDRESS, -60, {}, {}, [], "local")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "bluetooth"}, data=info)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "not_supported")


async def test_two_protocol_ids_at_once_keep_setup_waiting(hass, setup_entry, lamp) -> None:
    await _advertise(hass, {0x8803: bytes.fromhex("ec000a01"), 0x8802: bytes.fromhex("ec000b01")})
    entry = await setup_entry(MODEL.sku)

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert "10/1 and 11/1 at once" in str(entry.reason)


@pytest.mark.parametrize("lamp", [replace(lamp_for("H6022"), advertised={})], indirect=True)
@pytest.mark.parametrize("command", [True, False])
async def test_first_unlisted_advertisement_after_setup_creates_repair(hass, setup_entry, lamp, command) -> None:
    entry = await setup_entry("H6022")
    issue_id = f"unlisted_protocol_id_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    data = {0x8803: bytes.fromhex("ec000b01")}
    inject_bluetooth_service_info(hass, BluetoothServiceInfo(lamp.speaks.name, ADDRESS, -60, data, {}, [], "local"))
    await hass.async_block_till_done()
    if command:
        await call(hass, "light.govee_h6022", brightness=128)
    else:
        await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None and issue.translation_placeholders["protocol_id"] == "11/1"


async def test_an_unlisted_protocol_id_works_and_is_reported(hass, hass_client, setup_entry, lamp) -> None:
    await _advertise(hass, {0x8803: bytes.fromhex("ec000b01")})
    entry = await setup_entry(MODEL.sku)

    assert entry.state is ConfigEntryState.LOADED
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, ADDRESS), entry.entry_id)
    assert device is not None and device.model == MODEL.sku
    coordinator = (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]
    assert (coordinator["unlisted_protocol_id"], coordinator["missing"]) == (True, [])
    assert coordinator["protocol_ids"] == [[11, 1]]
    assert coordinator["selected_protocol_id"] == [11, 1]
    assert coordinator["effective_protocol_id"] == [10, 1]
    assert Capability.SCENE in coordinator["features"]["capabilities"]
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"unlisted_protocol_id_{entry.entry_id}")
    assert issue is not None and issue.translation_placeholders is not None
    assert issue.translation_placeholders["protocol_id"] == "11/1"
    assert issue.is_persistent
    assert issue.translation_placeholders["using_protocol_id"] == "10/1"
    assert issue.learn_more_url is not None and "unlisted+protocol+ID+11%2F1" in issue.learn_more_url

    await _advertise(hass, {0x8803: bytes.fromhex("ec000c01")})  # another unlisted ID: the same capabilities
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"unlisted_protocol_id_{entry.entry_id}")
    assert issue is not None and issue.translation_placeholders is not None
    assert issue.translation_placeholders["protocol_id"] == "12/1"

    await _advertise(hass, {0x8803: bytes.fromhex("ec000a01")})
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert not entry.runtime_data.unlisted_protocol_id
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"unlisted_protocol_id_{entry.entry_id}") is None

    await _advertise(hass, {0x8803: bytes.fromhex("ec000b01")})
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"unlisted_protocol_id_{entry.entry_id}") is not None
    await hass.config_entries.async_remove(entry.entry_id)
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"unlisted_protocol_id_{entry.entry_id}") is None


async def test_an_unknown_mode_is_reported_once_it_repeats(hass, hass_client, setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    coordinator, issue_id = entry.runtime_data, f"unexpected_messages_{entry.entry_id}"

    def issue() -> ir.IssueEntry | None:
        return ir.async_get(hass).async_get_issue(DOMAIN, issue_id)

    async def reconnect() -> None:
        await coordinator.device.link.release()
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    lamp.mode = b"\x7b\x01"
    await reconnect()
    assert issue() is None  # one connection could be one bad moment
    await reconnect()
    found = issue()
    assert found is not None and found.translation_placeholders is not None and found.learn_more_url is not None
    assert found.translation_placeholders["messages"] == "mode 0x7b"
    assert "mode+0x7b" in found.learn_more_url
    assert all(state.state != STATE_UNAVAILABLE for state in hass.states.async_all("light"))
    diagnostics = (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]["unexpected"]
    assert [(item["message"], item["reason"]) for item in diagnostics] == [("mode 0x7b", "not described")]

    coordinator.device.unexpected.clear({"mode 0x7b"})
    coordinator.device.on_unexpected()
    assert issue() is None  # a later version reads it
    await reconnect()
    await reconnect()
    assert issue() is not None

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert issue() is None  # a fresh start counts again
    coordinator = entry.runtime_data
    await reconnect()
    await reconnect()
    assert issue() is not None

    ir.async_ignore_issue(hass, DOMAIN, issue_id, True)
    coordinator.device.unexpected.clear({"mode 0x7b"})
    coordinator.device.on_unexpected()
    assert issue() is not None  # ignoring it is remembered
    lamp.mode = b"\x7c"
    await reconnect()
    await reconnect()
    found = issue()
    assert found is not None and found.translation_placeholders is not None and found.dismissed_version is not None
    assert found.translation_placeholders["messages"] == "mode 0x7c"
    await hass.config_entries.async_remove(entry.entry_id)
    assert issue() is None


async def test_a_conflict_after_setup_leaves_the_loaded_light_working(hass, setup_entry, hass_ws_client, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    await _advertise(hass, {0x8803: bytes.fromhex("ec000a01"), 0x8802: bytes.fromhex("ec000b01")})
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": f"{DOMAIN}/editor/scene/catalogue/list", "config_entry_id": entry.entry_id})

    assert (await client.receive_json())["success"]  # the identity fixed at setup holds until the entry reloads
    assert hass.states.get(ENTITY) is not None


async def test_diagnostics_report_a_conflict_instead_of_failing(hass, setup_entry, hass_client, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    await _advertise(hass, {0x8803: bytes.fromhex("ec000a01"), 0x8802: bytes.fromhex("ec000b01")})

    coordinator = (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]

    assert "at once" in coordinator["features"]["unresolved"][0]
    assert coordinator["baseline_known"] is None  # unknown while the lamp's identity is in conflict


@pytest.mark.parametrize(
    ("dim", "rgb", "sections", "mode"),
    [
        pytest.param(True, False, False, ColorMode.BRIGHTNESS, id="dims-without-colour"),
        pytest.param(True, True, False, ColorMode.RGB, id="colour-without-kelvin"),
        pytest.param(False, False, False, ColorMode.ONOFF, id="on-off-only"),
        pytest.param(False, False, True, ColorMode.ONOFF, id="segment-dimming-only"),
    ],
)
async def test_the_light_offers_each_colour_mode_the_lamp_takes(
    hass, setup_entry, lamp, dim, rgb, sections, mode
) -> None:
    def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
        yield spec.light(power=via.power, brightness=via.percent if dim else None, rgb=via.rgb if rgb else None)
        if sections:
            yield spec.layout(lights=15)
            yield spec.sections(15, brightness=via.relative_level)
            yield spec.reports(read.sections(3))
        elif rgb:
            yield spec.reports(read.mode)

    model = replace(MODEL, describe=describe)
    with patch.dict(MODELS, {MODEL.sku: model}):
        await setup_entry(MODEL.sku)

    state = hass.states.get(ENTITY)
    assert state.attributes["supported_color_modes"] == [mode]
    assert state.attributes["color_mode"] in (mode, None)


@pytest.mark.parametrize("hold", [True, False], ids=["hold", "release"])
async def test_a_failed_check_after_setup_leaves_the_light_usable(hass, setup_entry, lamp, hold: bool) -> None:
    await setup_loaded(setup_entry, MODEL, **({CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD} if hold else {}))
    coordinator = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    await call(hass, ENTITY)
    lamp.fail["notify"] = BleakError("no route")
    await coordinator.device.link.release()

    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).state == STATE_ON

    with pytest.raises(HomeAssistantError) as raised:
        await call(hass, ENTITY, "turn_off")
    assert not isinstance(raised.value, ServiceValidationError)

    lamp.fail.clear()
    if hold:  # the routine poll keeps trying
        before = len(lamp.clients)
        async_fire_time_changed(hass, utcnow() + timedelta(seconds=MODEL.pacing.hold_poll + 1))
        await hass.async_block_till_done()
        assert len(lamp.clients) > before and lamp.clients[-1].connected
    mark = len(lamp.written)
    assert (await call(hass, ENTITY, "turn_off")).state == STATE_OFF
    assert "3301000000" in writes(lamp, mark)


async def test_a_light_out_of_range_returns_with_its_next_advertisement(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    coordinator = entry.runtime_data
    await coordinator.device.link.release()
    with patch("custom_components.ha_govee_led_ble.coordinator.bluetooth.async_address_present", return_value=False):
        await coordinator.async_refresh()
    assert hass.states.get(ENTITY).state == STATE_UNAVAILABLE

    speaks = lamp.speaks
    uuids = ["0000180f-0000-1000-8000-00805f9b34fb"]  # HA passes on only a changed advertisement
    info = BluetoothServiceInfo(speaks.name, ADDRESS, -55, speaks.advertised, {}, uuids, "local")
    inject_bluetooth_service_info(hass, info)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).state != STATE_UNAVAILABLE


async def test_a_held_light_no_longer_advertising_leaves_when_its_link_drops(hass, setup_entry, lamp, caplog) -> None:
    with patch.object(bluetooth, "async_track_unavailable") as track:
        await setup_loaded(setup_entry, MODEL, **{CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})
    coordinator = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    caplog.set_level(logging.INFO, logger="custom_components.ha_govee_led_ble.coordinator")

    with patch.object(bluetooth, "async_address_present", return_value=False):
        track.call_args.args[1](None)  # HA's Bluetooth no longer hears the light
        await coordinator.async_refresh()
        assert hass.states.get(ENTITY).state != STATE_UNAVAILABLE  # the held link still reaches it
        assert not any("seen again" in message for message in caplog.messages)

        lamp.clients[-1].lost(lamp.clients[-1])
        assert hass.states.get(ENTITY).state == STATE_UNAVAILABLE
        await hass.async_block_till_done()
