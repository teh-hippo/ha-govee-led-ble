"""A thin Home Assistant smoke check for every shipped model."""

import asyncio
from dataclasses import replace

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import mock_restore_cache_with_extra_data

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.capabilities import Capability
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.models.vocab import WhiteBalanceScale
from custom_components.ha_govee_led_ble.runtime.intents import Brightness, Colour
from tests.conftest import call
from tests.fake_lamp import ADDRESS, Domain, Speaks, frame, lamp_for
from tests.models import supports_static_restore

UNLISTED_MODE = b"\x7b\x01"


@pytest.mark.parametrize(
    "lamp",
    sorted(MODELS)
    + [
        pytest.param(
            Speaks(
                MODELS[sku].resolve(protocol="10/2", advertised=True, firmware="3.00.03", hardware="3.01.10"),
                f"GBK_{sku}_EEFF",
                b"3.00.03",
                b"3.01.10",
                "segments",
                1,
                advertised={0x8801: b"\xec\x00\x0a\x02"},
                whole_colour=True,
            ),
            id=f"{sku}-10-2",
        )
        for sku in ("H613B", "H613C", "H613D", "H613E")
    ],
    indirect=["lamp"],
)
async def test_every_model_sets_up_controls_and_unloads(hass, setup_entry, lamp) -> None:
    model = lamp.speaks.model
    if model.video and model.video.white_balance is WhiteBalanceScale.DIRECT_POSITION:
        lamp.white_balance_position = bytes([37])  # simulated observed state, not a model default
    entry = await setup_entry(model.sku)
    assert entry.state is ConfigEntryState.LOADED, entry.reason
    entity = f"light.govee_{model.sku.lower()}"
    resolved = entry.runtime_data.resolved

    state = await call(hass, entity)
    assert state.state == STATE_ON and not state.attributes.get("assumed_state")
    if supports_static_restore(resolved):
        assert state.attributes["segment_state_source"] == "observed"
    if Capability.RGB in resolved.capabilities:
        assert not (await call(hass, entity, rgb_color=[255, 0, 0])).attributes.get("assumed_state")
    if Capability.COLOUR_TEMP in resolved.capabilities:
        kelvin = resolved.commands.kelvin.display_bounds[0]
        assert not (await call(hass, entity, color_temp_kelvin=kelvin)).attributes.get("assumed_state")
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        resolved = entry.runtime_data.resolved
        state = hass.states.get(entity)
        assert state is not None and not state.attributes.get("assumed_state")
        if supports_static_restore(resolved):
            assert state.attributes["segment_state_source"] == "observed"
            assert state.attributes["color_temp_kelvin"] == kelvin
    if entries := [e.display_label for e in entry.runtime_data.effect_entries() if e.source != "saved"]:
        state = await call(hass, entity, effect=entries[0])
        assert not state.attributes.get("assumed_state") and state.attributes.get("effect") == entries[0]
        if supports_static_restore(resolved):
            state = await call(hass, entity, effect="off")
            assert not state.attributes.get("assumed_state") and state.attributes.get("effect") == "off"
    assert (await call(hass, entity, "turn_off")).state == STATE_OFF
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    "lamp", [sku for sku in sorted(MODELS) if Read.COLOUR_MODE in lamp_for(sku).model.reads], indirect=True
)
async def test_an_unlisted_mode_leaves_only_the_mode_unknown(hass, setup_entry, lamp, quick_reads) -> None:
    sku = lamp.speaks.model.sku
    lamp.power, lamp.mode = True, UNLISTED_MODE
    lamp.white_balance_position = bytes([37])
    entry = await setup_entry(sku)
    assert entry.state is ConfigEntryState.LOADED, entry.reason
    entity, resolved = f"light.govee_{sku.lower()}", entry.runtime_data.resolved

    state = hass.states.get(entity)
    assert state is not None and state.state == STATE_ON
    assert state.attributes["color_mode"] in (ColorMode.UNKNOWN, ColorMode.BRIGHTNESS, ColorMode.ONOFF)
    assert state.attributes.get("effect") is None and state.attributes.get("segment_colors") is None
    await _reconnect(hass, entry)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"unexpected_messages_{entry.entry_id}")
    assert issue is not None and issue.translation_placeholders is not None
    assert issue.translation_placeholders["messages"] == "mode 0x7b"
    assert {found.message for found in entry.runtime_data.device.unexpected.seen} == {"mode 0x7b"}

    if Capability.RGB in resolved.capabilities:
        state = await call(hass, entity, rgb_color=[255, 0, 0])
        assert state.attributes["color_mode"] == ColorMode.RGB


@pytest.mark.parametrize(
    ("lamp", "sections"),
    [
        (replace(lamp_for("H60A1"), advertised={0x8803: bytes.fromhex("ec000202")}), 14),
        (replace(lamp_for("H60A6"), advertised={0x8803: bytes.fromhex("ec000104")}), 13),
    ],
    indirect=["lamp"],
)
async def test_registered_ceiling_controller_needs_no_fallback(hass, setup_entry, lamp, sections) -> None:
    entry = await setup_entry(lamp.speaks.model.sku)
    assert entry.runtime_data.resolved.segments == sections
    assert not entry.runtime_data.unlisted_protocol_id
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"unlisted_protocol_id_{entry.entry_id}") is None


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
@pytest.mark.parametrize("already_on", [True, False])
async def test_brightness_retries_only_uncertain_power(hass, setup_entry, lamp, already_on) -> None:
    lamp.power = already_on
    await setup_entry("H617A")
    lamp.ignore_writes = True
    first = await call(hass, "light.govee_h617a", brightness=102)
    assert first.attributes["assumed_state"]

    lamp.ignore_writes = False
    mark = len(lamp.written)
    final = await call(hass, "light.govee_h617a", brightness=153)
    expected = [] if already_on else [frame(0x33, 1, b"\x01")]
    assert [data for data in lamp.written[mark:] if data[0] == 0x33] == [*expected, frame(0x33, 4, b"\x3c")]
    assert final.state == STATE_ON and final.attributes["brightness"] == 153
    assert not final.attributes.get("assumed_state")


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
@pytest.mark.parametrize("ignored", [True, False])
async def test_queued_brightness_needs_its_own_reply(hass, setup_entry, lamp, ignored, monkeypatch) -> None:
    lamp.power, lamp.brightness = True, 80
    device = (await setup_entry("H617A")).runtime_data.device
    lamp.ignore_writes = ignored
    entity = "light.govee_h617a"
    mark = len(lamp.written)
    device.commands.power_changed_outside()
    queued = asyncio.Event()

    request = device.state.request

    def record(values, **kwargs):
        queued.set()
        return request(values, **kwargs)

    monkeypatch.setattr(device.state, "request", record)
    async with lamp.pause_poll(device):
        edits = []
        for level in (102, 153):
            data = {"entity_id": entity, "brightness": level}
            queued.clear()
            edits.append(asyncio.create_task(hass.services.async_call("light", "turn_on", data, blocking=True)))
            await asyncio.wait_for(queued.wait(), 1)
            assert device.state.value("brightness") == round(level * 100 / 255)
        lamp.clients[-1].notify(frame(0xEE, 0x20, 60))
        item = device.state.field("brightness")
        assert item.observed == 60 and not item.confirmed
        lamp.clients[-1].notify(frame(0xEE, 0x20, 80))
        device.state.settle()
        assert item.observed == 80 and device.state.value("brightness") == 60

    await asyncio.gather(*edits)
    await hass.async_block_till_done()
    assert [data for data in lamp.written[mark:] if data[0] == 0x33] == [frame(0x33, 4, 60)]
    state = hass.states.get(entity)
    assert state.attributes["brightness"] == 153
    assert bool(state.attributes.get("assumed_state")) is ignored
    assert not item.pending
    if ignored:
        lamp.clients[-1].notify(frame(0xEE, 0x20, 60))
        await hass.async_block_till_done()
        assert not hass.states.get(entity).attributes.get("assumed_state")


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
@pytest.mark.parametrize("report_last", [True, False])
async def test_brightness_reports_follow_wire_order(hass, setup_entry, lamp, monkeypatch, report_last) -> None:
    lamp.power, lamp.brightness = True, 80
    coordinator = (await setup_entry("H617A")).runtime_data
    lamp.ignore_writes = True
    handle = lamp.handle
    lamp.written.clear()

    def report(client, packet):
        if packet[:2] != b"\xaa\x04":
            handle(client, packet)
            return
        lamp.written.append(packet)
        client.notify(frame(0xAA, 4, 80))
        if lamp.written.count(packet) == (2 if report_last else 1):
            client.notify(frame(0xEE, 0x20, 60))

    monkeypatch.setattr(lamp, "handle", report)
    assert not await coordinator.submit(Brightness(60))
    assert lamp.written == [frame(0x33, 4, 60), frame(0xAA, 4), frame(0xAA, 4)]
    assert coordinator.device.state.field("brightness").confirmed is report_last
    await hass.async_block_till_done()
    state = hass.states.get("light.govee_h617a")
    assert state.attributes["brightness"] == 153
    assert bool(state.attributes.get("assumed_state")) is not report_last


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
@pytest.mark.parametrize("report_last", [True, False])
async def test_colour_ack_and_segment_page_follow_wire_order(hass, setup_entry, lamp, monkeypatch, report_last) -> None:
    lamp.power = True
    coordinator = (await setup_entry("H617A")).runtime_data
    device = coordinator.device
    device.commands.power_changed_outside()
    page = lamp.query_reply(Domain.segments, 1)
    handle = lamp.handle

    def report(client, packet):
        handle(client, packet)
        if report_last and packet[:2] == b"\x33\x05":
            client.notify(page)

    monkeypatch.setattr(lamp, "handle", report)
    async with lamp.pause_poll(device):
        edit = asyncio.create_task(coordinator.submit(Colour((255, 0, 0))))
        await asyncio.sleep(0)
        lamp.clients[-1].notify(page)
        assert device.state.field(("colour", 1)).observed == (255, 255, 255)
    assert await edit
    await hass.async_block_till_done()
    assert device.state.value(("colour", 1)) == ((255, 255, 255) if report_last else (255, 0, 0))
    assert hass.states.get("light.govee_h617a").attributes.get("rgb_color") == (None if report_last else (255, 0, 0))


async def _reconnect(hass, entry) -> None:
    await entry.runtime_data.device.link.release()
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


@pytest.mark.parametrize("lamp", ["H617A", "H6099", "H6117"], indirect=True)
async def test_an_unlisted_mode_replaces_a_confirmed_effect(hass, setup_entry, lamp, quick_reads) -> None:
    sku = lamp.speaks.model.sku
    lamp.power, lamp.white_balance_position = True, bytes([37])
    entry = await setup_entry(sku)
    entity = f"light.govee_{sku.lower()}"
    scene = next(e.display_label for e in entry.runtime_data.effect_entries() if e.source == "scene")
    state = await call(hass, entity, effect=scene)
    assert state.attributes["effect"] == scene and not state.attributes.get("assumed_state")

    lamp.mode = UNLISTED_MODE
    await _reconnect(hass, entry)

    state = hass.states.get(entity)
    assert state.attributes.get("effect") is None and state.attributes["color_mode"] == ColorMode.UNKNOWN
    assert state.attributes.get("segment_colors") is None


@pytest.mark.parametrize("lamp", ["H617A", "H6099", "H6117"], indirect=True)
async def test_an_unlisted_mode_never_confirms_an_effect(hass, setup_entry, lamp, quick_reads, monkeypatch) -> None:
    sku = lamp.speaks.model.sku
    lamp.power, lamp.white_balance_position = True, bytes([37])
    entry = await setup_entry(sku)
    entity, answer = f"light.govee_{sku.lower()}", lamp.query_reply
    monkeypatch.setattr(
        lamp,
        "query_reply",
        lambda domain, group: (
            frame(0xAA, 0x05, UNLISTED_MODE) if domain == Domain.colour_mode else answer(domain, group)
        ),
    )
    scene = next(e.display_label for e in entry.runtime_data.effect_entries() if e.source == "scene")

    state = await call(hass, entity, effect=scene)

    assert state.attributes["assumed_state"]
    assert "color_mode" in state.attributes["unconfirmed_state_fields"]

    await _reconnect(hass, entry)

    state = hass.states.get(entity)
    assert state.attributes.get("effect") is None and not state.attributes.get("assumed_state")


@pytest.mark.parametrize("lamp", ["H6042"], indirect=True)
async def test_logo_reads_and_writes_independently(hass, setup_entry, lamp) -> None:
    lamp.logo = bytes([1, 45, 70, 80, 90])
    entry = await setup_entry("H6042")
    entity = "light.govee_h6042"
    sensor = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{ADDRESS.replace(':', '').lower()}_logo")
    assert sensor is not None
    assert frame(0xAA, 0xA6) in lamp.written
    initial = hass.states.get(sensor)
    assert initial.state == "custom"
    assert initial.attributes["brightness_pct"] == 45
    assert tuple(initial.attributes["rgb_color"]) == (70, 80, 90)

    await call(hass, entity, "set_logo", domain=DOMAIN)
    assert frame(0x33, 0xA6, 0) in lamp.written
    assert hass.states.get(sensor).state == "auto"
    assert "rgb_color" not in hass.states.get(sensor).attributes

    await call(hass, entity, "set_logo", domain=DOMAIN, color=[11, 22, 33], brightness=1)
    assert frame(0x33, 0xA6, 1, 1, 11, 22, 33) in lamp.written
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    custom = hass.states.get(sensor)
    assert custom.state == "custom"
    assert tuple(custom.attributes["rgb_color"]) == (11, 22, 33)
    assert custom.attributes["brightness_pct"] == 1
    assert not lamp.power


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_translated_kelvin_survives_a_restart(hass, setup_entry, lamp) -> None:
    entry = await setup_entry("H6072")
    entity = "light.govee_h6072"
    attrs = hass.states.get(entity).attributes
    assert (attrs["min_color_temp_kelvin"], attrs["max_color_temp_kelvin"]) == (2200, 6500)
    for requested, command, shown in ((2200, 2000, 2200), (6500, 9000, 6500), (4350, 5500, 4400)):
        state = await call(hass, entity, color_temp_kelvin=requested)
        assert lamp.kelvin == command
        assert state.attributes["color_temp_kelvin"] == shown

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(entity).attributes["color_temp_kelvin"] == 4400


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_uniform_segment_kelvin_survives_a_restart(hass, setup_entry, lamp) -> None:
    entry = await setup_entry("H6072")
    entity = "light.govee_h6072"
    await call(hass, entity, color_temp_kelvin=4400)
    state = await call(
        hass, entity, "set_segment_color_temp", domain=DOMAIN, segments=list(range(1, 9)), color_temp_kelvin=4350
    )
    assert lamp.kelvin == 5500
    assert state.attributes["color_temp_kelvin"] == 4400
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    attrs = hass.states.get(entity).attributes
    assert (attrs["color_mode"], attrs["color_temp_kelvin"]) == (ColorMode.COLOR_TEMP, 4400)


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_restore_legacy_command_kelvin(hass, setup_entry, lamp) -> None:
    entity = "light.govee_h6072"
    lamp.power = True
    lamp.segments = [(100, (255, 238, 222))] * 8
    attributes = {"color_mode": "color_temp", "color_temp_kelvin": 5500}
    mock_restore_cache_with_extra_data(hass, [(State(entity, STATE_ON, attributes), attributes)])
    await setup_entry("H6072")
    assert hass.states.get(entity).attributes["color_temp_kelvin"] == 4400
