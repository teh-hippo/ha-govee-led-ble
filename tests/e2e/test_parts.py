"""A lamp built from parts, through HA: one device, the main light and a light per part, each part switched and painted
on its own."""

import asyncio
from dataclasses import replace
from functools import partial
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.product import Operations, Product
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from tests.conftest import call, setup_loaded
from tests.fake_lamp import ADDRESS, WHITE, Domain, Speaks, frame, lamp_for
from tests.lamps import HRGBIC, INDEXED_PARTS, PARTS
from tests.lamps.parts import describe


def _with_operation(product: Product, operation, *, action: bool = False) -> Product:
    def extended(unit, spec, via, read):
        yield from product.describe(unit, spec, via, read)
        yield spec.actions(operation) if action else spec.settings(operation)

    return replace(product, describe=extended)


LOW_BLUE = _with_operation(HRGBIC, Operations.set_low_blue_light, action=True)

NAME = "ihoment_HPART_EEFF"
_ADDR = ADDRESS.replace(":", "").lower()
RED = (255, 0, 0)
SEGMENT_COLOUR = bytes([0x33, 0x05])  # a command, then the multi opcode that carries colour
MAIN, PANEL, RING = "light.govee_hpart", "light.govee_hpart_panel", "light.govee_hpart_ring"
LAMP = pytest.mark.parametrize(
    "lamp", [Speaks(PARTS.resolve(), NAME, b"1.00.00", b"1.00.00", "segments", 3)], indirect=True
)
INDEXED = INDEXED_PARTS
INDEXED_LAMP = pytest.mark.parametrize(
    "lamp", [Speaks(INDEXED.resolve(), "synthetic", b"1.00.00", b"1.00.00", "segments", 3)], indirect=True
)


def _flow_bars(firmware: str) -> Speaks:
    lamp = lamp_for("H6053")
    model = MODELS["H6053"].resolve(
        firmware=firmware, hardware=lamp.hardware.decode(), protocol="2/1", advertised=bool(lamp.advertised)
    )
    return replace(lamp, model=model, firmware=firmware.encode(), section_count=model.segments)


BAR_LAMP = pytest.mark.parametrize(
    "lamp",
    ["H6046", _flow_bars("1.00.11"), _flow_bars("1.00.12")],
    ids=["H6046", "H6053-paired", "H6053-split"],
    indirect=True,
)


@pytest.fixture(autouse=True)
def _registered():
    with patch.dict(MODELS, {PARTS.sku: PARTS, INDEXED.sku: INDEXED}):
        yield


@LAMP
async def test_each_part_is_a_light_of_the_one_device(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, PARTS)

    registry = er.async_get(hass)
    addr = ADDRESS.replace(":", "").lower()
    lights = {
        e.entity_id: (e.unique_id, e.translation_key, e.device_id)
        for e in registry.entities.values()
        if e.domain == "light"
    }
    device = lights[MAIN][2]
    assert lights == {
        MAIN: (addr, None, device),
        PANEL: (f"{addr}_panel", "panel", device),
        RING: (f"{addr}_ring", "ring", device),
    }


@pytest.mark.parametrize(
    "lamp",
    [
        Speaks(
            LOW_BLUE.resolve(),
            "synthetic",
            b"2.04.07",
            b"1.00.01",
            "segments",
            3,
        )
    ],
    indirect=True,
)
async def test_low_blue_controls_preserve_reported_zero_and_slider_enables(hass, setup_entry, lamp) -> None:
    model = LOW_BLUE
    lamp.low_blue_light = (False, 0)
    with patch.dict(MODELS, {model.sku: model}):
        await setup_loaded(setup_entry, model)
        registry = er.async_get(hass)
        switch = registry.async_get_entity_id("switch", DOMAIN, f"{_ADDR}_low_blue_light")
        number = registry.async_get_entity_id("number", DOMAIN, f"{_ADDR}_low_blue_light")
        assert switch is not None and number is not None
        assert hass.states.get(switch).state == STATE_OFF
        assert float(hass.states.get(number).state) == 0

        await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
        assert lamp.low_blue_light == (True, 0)
        await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
        await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 20}, blocking=True)
        assert lamp.low_blue_light == (True, 20)
        assert hass.states.get(switch).state == STATE_ON
        assert float(hass.states.get(number).state) == 20


@LAMP
async def test_part_control_alone_does_not_grant_whole_device_effects(hass, setup_entry, lamp, hass_admin_user) -> None:
    await setup_loaded(setup_entry, PARTS)
    hass_admin_user.groups = []
    before = len(lamp.written)
    with (
        patch.object(hass_admin_user.permissions, "check_entity", side_effect=lambda entity, _: entity == PANEL),
        pytest.raises(Unauthorized) as denied,
    ):
        await hass.services.async_call(
            DOMAIN,
            "apply_custom_effect",
            {"entity_id": PANEL, "effect": "Desk"},
            context=Context(user_id=hass_admin_user.id),
            blocking=True,
        )
    assert denied.value.entity_id == MAIN
    assert not lamp.written[before:]


@BAR_LAMP
async def test_waking_one_bar_preserves_the_other_bars_fresh_state(hass, setup_entry, lamp) -> None:
    product = lamp.speaks.model.product
    lamp.power = False
    lamp.parts = [False, False]
    await setup_loaded(setup_entry, product)
    registry = er.async_get(hass)
    main = registry.async_get_entity_id("light", DOMAIN, _ADDR)
    left = registry.async_get_entity_id("light", DOMAIN, f"{_ADDR}_left_bar")
    right = registry.async_get_entity_id("light", DOMAIN, f"{_ADDR}_right_bar")
    assert main and left and right
    lamp.parts[1] = True
    lamp.written.clear()

    assert (await call(hass, left)).state == STATE_ON
    assert hass.states.get(main).state == STATE_ON
    assert hass.states.get(right).state == STATE_ON
    assert [packet[:3] for packet in lamp.written if packet[0] == 0x33] == [b"\x33\x01\x01", b"\x33\x33\x11"]


@BAR_LAMP
async def test_unknown_bar_bits_refuse_a_change_despite_a_cached_mask(hass, setup_entry, lamp) -> None:
    product = lamp.speaks.model.product
    lamp.power = True
    await setup_loaded(setup_entry, product)
    right = er.async_get(hass).async_get_entity_id("light", DOMAIN, f"{_ADDR}_right_bar")
    assert right and hass.states.get(right).state == STATE_ON
    lamp.part_mask_override = 0x91
    lamp.written.clear()

    with pytest.raises(HomeAssistantError):
        await call(hass, right, "turn_off")
    assert frame(QUERY_PREFIX, Domain.parts) in lamp.written
    assert not [packet for packet in lamp.written if packet[0] != QUERY_PREFIX]


@INDEXED_LAMP
async def test_indexed_head_wakes_only_itself_and_last_off_switches_master(hass, setup_entry, lamp) -> None:
    lamp.mode = bytes.fromhex("14 01 0c 80")
    lamp.power = False
    lamp.parts = [False] * 3
    await setup_loaded(setup_entry, INDEXED)
    lamp.written.clear()
    main = "light.govee_hindexed"
    assert (await call(hass, f"{main}_middle")).state == STATE_ON
    assert hass.states.get(main).state == STATE_ON
    assert hass.states.get(f"{main}_bottom").state == STATE_OFF
    assert (await call(hass, f"{main}_middle", "turn_off")).state == STATE_OFF
    assert hass.states.get(main).state == STATE_OFF
    assert [packet[:4] for packet in lamp.written if packet[0] == 0x33] == [b"\x33\x36\x01\x01", b"\x33\x36\x01\x00"]


@LAMP
async def test_a_part_switches_and_paints_only_itself(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, PARTS)

    await call(hass, PANEL, "turn_off")
    assert lamp.parts == [False, True]
    assert hass.states.get(PANEL).state == STATE_OFF
    assert hass.states.get(RING).state == STATE_ON
    assert hass.states.get(MAIN).state == STATE_ON  # the lamp itself stays on

    await call(hass, RING, rgb_color=list(RED), brightness=128)
    ring = PARTS.resolve().parts[1].segments
    assert [rgb for _level, rgb in lamp.segments] == [RED] * len(ring) + [WHITE]
    assert {level for level, _rgb in lamp.segments[: len(ring)]} == {50}
    assert lamp.brightness == 100  # the ring dims its own segments, not the lamp
    state = hass.states.get(RING)
    assert (state.attributes["rgb_color"], state.attributes["brightness"]) == (RED, 128)

    await call(hass, PANEL, color_temp_kelvin=3000, brightness=64)
    assert lamp.parts == [True, True]
    assert lamp.brightness == 25  # the panel dims with the lamp
    state = hass.states.get(PANEL)
    assert (state.state, state.attributes["color_temp_kelvin"]) == (STATE_ON, 3000)


@pytest.mark.parametrize(
    ("entity", "domain", "service", "data"),
    [
        (RING, "light", "turn_on", {"rgb_color": list(RED)}),
        (MAIN, DOMAIN, "set_segment_color", {"segments": [1], "color": list(RED)}),
        (MAIN, DOMAIN, "set_segment_color_temp", {"segments": [1], "color_temp_kelvin": 3000}),
        (MAIN, DOMAIN, "set_segment_brightness", {"segments": [1], "brightness": 30}),
    ],
)
@LAMP
async def test_refuses_segments_remapped_on_reconnect(hass, setup_entry, lamp, entity, domain, service, data) -> None:
    layout = replace(PARTS, describe=partial(describe, remap=True))
    with patch.dict(MODELS, {PARTS.sku: layout}):
        lamp.power = True
        await setup_loaded(setup_entry, PARTS)
        lamp.versions[Domain.firmware] = b"1.01.00"
        lamp.clients[-1].lost(lamp.clients[-1])
        before = len(lamp.written)
        with pytest.raises(ServiceValidationError) as error:
            await call(hass, entity, service, domain=domain, **data)
        assert error.value.translation_key == "invalid_segments"
        assert not [data for data in lamp.written[before:] if data[0] != QUERY_PREFIX]


@LAMP
async def test_device_services_on_a_part_act_on_the_whole_device(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, PARTS)

    await hass.services.async_call(
        DOMAIN, "set_segment_color", {"entity_id": PANEL, "segments": [1], "color": list(RED)}, blocking=True
    )
    assert lamp.segments[0][1] == RED  # segment numbers are the lamp's, not the part's


@LAMP
async def test_a_device_service_on_several_of_its_lights_runs_once(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, PARTS)
    before = len(lamp.written)

    await hass.services.async_call(
        DOMAIN, "set_segment_color", {"entity_id": [MAIN, RING], "segments": [1], "color": list(RED)}, blocking=True
    )

    assert len([data for data in lamp.written[before:] if data[:2] == SEGMENT_COLOUR]) == 1


@LAMP
async def test_relative_swap_service_is_one_shot_and_reports_an_uncertain_result(hass, setup_entry, lamp) -> None:
    model = _with_operation(PARTS, Operations.swap_bars, action=True)
    with patch.dict(MODELS, {PARTS.sku: model}):
        lamp.power = True
        await setup_loaded(setup_entry, model)
        lamp.swap_ack = False
        lamp.written.clear()
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(DOMAIN, "swap_light_bars", {"entity_id": [MAIN, RING]}, blocking=True)
        assert sum(data[:2] == b"\x33\x34" for data in lamp.written) == 1
        assert any(data[:2] == b"\xaa\xa5" for data in lamp.written)


@LAMP
async def test_relative_swap_service_refuses_lamps_without_the_action(hass, setup_entry, lamp) -> None:
    await setup_loaded(setup_entry, PARTS)
    lamp.written.clear()
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "swap_light_bars", {"entity_id": MAIN}, blocking=True)
    assert not lamp.written


@LAMP
async def test_queued_writes_to_different_parts_each_land(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, PARTS)

    await asyncio.gather(
        call(hass, MAIN, brightness=128),  # holds the device while both parts queue behind it
        call(hass, PANEL, "turn_off"),
        call(hass, RING, "turn_off"),
    )

    assert lamp.parts == [False, False]


@LAMP
async def test_a_part_only_some_identities_have_is_a_light_that_is_unavailable_on_others(
    hass, setup_entry, lamp
) -> None:
    later = replace(PARTS, describe=partial(describe, later=True))
    with patch.dict(MODELS, {PARTS.sku: later}):
        lamp.power = True
        await setup_loaded(setup_entry, PARTS)  # the lamp reports firmware 1.00.00

        assert hass.states.get(MAIN).state == STATE_ON
        assert hass.states.get(PANEL).state == STATE_UNAVAILABLE
        assert hass.states.get(RING).state == STATE_UNAVAILABLE


@LAMP
async def test_each_part_keeps_its_hidden_enable_switch(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, PARTS)
    registry = er.async_get(hass)
    addr = ADDRESS.replace(":", "").lower()
    switch = registry.async_get_entity_id("switch", DOMAIN, f"{addr}_panel_enabled")
    assert switch is not None
    entry = registry.async_get(switch)
    assert entry is not None and entry.hidden_by is er.RegistryEntryHider.INTEGRATION

    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)

    assert lamp.parts == [False, True]
    assert hass.states.get(switch).state == STATE_OFF
    assert hass.states.get(PANEL).state == STATE_OFF


@LAMP
async def test_a_request_a_part_cannot_take_is_refused_before_anything_is_sent(hass, setup_entry, lamp) -> None:
    undimmed = replace(PARTS, describe=partial(describe, dim_ring=False))
    with patch.dict(MODELS, {PARTS.sku: undimmed}):
        await setup_loaded(setup_entry, PARTS)  # the lamp is off
        before = len(lamp.written)

        with pytest.raises(ServiceValidationError):
            await call(hass, RING, rgb_color=list(RED), brightness=128)

        assert not [data for data in lamp.written[before:] if data[0] != QUERY_PREFIX]
        assert not lamp.power


EARLY_GRADUAL = replace(PARTS, describe=partial(describe, early=True))


@pytest.mark.parametrize(
    "operation",
    [Operations.power_return, Operations.power_return_state],
    ids=["selector-0", "selector-2"],
)
@LAMP
async def test_standalone_power_on_behaviour_reads_writes_and_handles_unknown_byte(
    hass, setup_entry, lamp, operation
) -> None:
    standalone = _with_operation(PARTS, operation)
    lamp.bulk_settings[0x41] = bytes([2, 0xFF])  # uninitialised byte becomes HA unknown
    with patch.dict(MODELS, {PARTS.sku: standalone}):
        await setup_loaded(setup_entry, PARTS)
        entity_id = er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{_ADDR}_power_on_behaviour")
        assert entity_id is not None
        assert hass.states.get(entity_id).state == "unknown"

        await hass.services.async_call(
            "select", "select_option", {"entity_id": entity_id, "option": "off"}, blocking=True
        )

        assert lamp.bulk_settings[0x41] == bytes([2, 2])
        assert hass.states.get(entity_id).state == "off"


@pytest.mark.parametrize(
    ("lamp", "register"),
    [
        (Speaks(PARTS.resolve(), NAME, b"1.00.00", b"1.00.00", "segments", 3), Domain.gradual),
        (Speaks(EARLY_GRADUAL.resolve(), NAME, b"1.00.00", b"1.00.00", "segments", 3), Domain.gradual_early),
    ],
    indirect=["lamp"],
)
async def test_the_gradual_register_is_a_switch_without_a_camera(hass, setup_entry, lamp, register) -> None:
    lamp.power = True
    lamp.camera[register] = 0
    with patch.dict(MODELS, {PARTS.sku: lamp.speaks.model.product}):
        await setup_loaded(setup_entry, PARTS)
        switch = "switch.govee_hpart_gradual"
        assert hass.states.get(switch).state == STATE_OFF
        assert not hass.states.async_entity_ids("select")  # the gradual register brings no camera controls

        await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)

        assert lamp.camera[register] == 1
        assert hass.states.get(switch).state == STATE_ON


@pytest.mark.parametrize("enabled", [False, True], ids=["not-declared", "declared"])
@LAMP
async def test_current_limit_is_an_opt_in_read_back_switch(hass, setup_entry, lamp, enabled) -> None:
    model = _with_operation(PARTS, Operations.current_limit) if enabled else PARTS
    lamp.current_limit = 2  # only a reply byte of 1 enables the limit
    with patch.dict(MODELS, {PARTS.sku: model}):
        await setup_loaded(setup_entry, model)
        switch = "switch.govee_hpart_current_limit"
        query = frame(0xAA, 0x0E)
        if not enabled:
            assert hass.states.get(switch) is None
            assert query not in lamp.written
            return
        assert query in lamp.written
        assert hass.states.get(switch).state == STATE_OFF
        for service, value, state in (("turn_on", 1, STATE_ON), ("turn_off", 0, STATE_OFF)):
            before = len(lamp.written)
            await hass.services.async_call("switch", service, {"entity_id": switch}, blocking=True)

            writes = lamp.written[before:]
            command = frame(0x33, 0x0E, value)
            assert command in writes
            assert query in writes[writes.index(command) + 1 :]
            assert lamp.current_limit == value
            assert hass.states.get(switch).state == state


@LAMP
async def test_a_part_switch_shows_the_part_this_lamp_numbers_so(hass, setup_entry, lamp) -> None:
    """Another identity numbers the parts the other way round; the switch follows this lamp's numbering."""
    numbered = replace(PARTS, describe=partial(describe, renumber=True))
    with patch.dict(MODELS, {PARTS.sku: numbered}):
        lamp.power = True
        await setup_loaded(setup_entry, PARTS)
        switch = er.async_get(hass).async_get_entity_id("switch", DOMAIN, f"{_ADDR}_ring_enabled")

        await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)

        assert lamp.parts == [True, False]
        assert hass.states.get(switch).state == STATE_OFF


@LAMP
async def test_a_part_switch_survives_setting_up_again(hass, setup_entry, lamp) -> None:
    middle = replace(PARTS, describe=partial(describe, panel_name="middle"))
    with patch.dict(MODELS, {PARTS.sku: middle}):
        entry = await setup_entry(PARTS.sku, title="Govee HPART")
        registry = er.async_get(hass)
        switch = registry.async_get_entity_id("switch", DOMAIN, f"{_ADDR}_middle_enabled")
        assert switch is not None
        registry.async_update_entity(switch, name="Shelf")  # the user's own name
        removed: list[str] = []
        hass.bus.async_listen(
            er.EVENT_ENTITY_REGISTRY_UPDATED,
            lambda event: removed.append(event.data["entity_id"]) if event.data["action"] == "remove" else None,
        )

        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

        row = registry.async_get(switch)
        assert row is not None and row.name == "Shelf"
        assert switch not in removed  # never removed and created again
