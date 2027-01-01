"""Paired and split bar power through Home Assistant."""

from dataclasses import replace

import pytest
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from tests.conftest import call, setup_loaded
from tests.fake_lamp import ADDRESS, Domain, Speaks, advertisement, frame, lamp_for
from tests.identified import resolve_for

_ADDR = ADDRESS.replace(":", "").lower()


def _flow_bars(firmware: str) -> Speaks:
    lamp = lamp_for("H6053")
    model = resolve_for(MODELS["H6053"], firmware=firmware, hardware=lamp.hardware.decode(), protocol="2/1")
    return replace(lamp, model=model, firmware=firmware.encode(), section_count=model.segments)


BAR_LAMP = pytest.mark.parametrize(
    "lamp",
    ["H6046", _flow_bars("1.00.11"), _flow_bars("1.00.12")],
    ids=["H6046", "H6053-paired", "H6053-split"],
    indirect=True,
)


@pytest.mark.parametrize("lamp", ["H6046", _flow_bars("1.00.12")], indirect=True)
async def test_white_bar_rejects_the_whole_level_selection_but_not_master_dimming(hass, setup_entry, lamp) -> None:
    lamp.power = True
    lamp.bar_kelvin[0] = 4000
    await setup_loaded(setup_entry, lamp.speaks.model.product)
    main = er.async_get(hass).async_get_entity_id("light", DOMAIN, _ADDR)
    assert main
    other = lamp.speaks.model.segments
    lamp.written.clear()
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, main, "set_segment_brightness", domain=DOMAIN, segments=[other, 1], brightness=30)
    assert error.value.translation_key == "white_bar_brightness"
    assert not lamp.written
    await call(hass, main, "set_segment_brightness", domain=DOMAIN, segments=[other], brightness=30)
    assert lamp.segments[other - 1][0] == 30
    await call(hass, main, brightness=128)
    assert lamp.brightness == 50
    left = er.async_get(hass).async_get_entity_id("light", DOMAIN, f"{_ADDR}_left_bar")
    assert left
    await call(hass, left, rgb_color=(255, 0, 0), brightness=102)
    assert lamp.segments[0][1] == (255, 0, 0)
    assert [level for level, _ in lamp.segments] == [40] * (other // 2) + [100] * (other // 2 - 1) + [30]
    assert lamp.brightness == 50
    lamp.written.clear()
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, left, color_temp_kelvin=4000, brightness=102)
    assert error.value.translation_key == "white_bar_brightness"
    assert not lamp.written
    white = await call(hass, left, color_temp_kelvin=4000, brightness=255)
    assert (white.state, white.attributes["brightness"]) == (STATE_ON, 255)
    assert lamp.segments[0][0] == 40  # full brightness is what a white bar shows, not something it is sent
    with pytest.raises(ServiceValidationError):
        await call(hass, left, brightness_step_pct=-10)
    assert hass.states.get(left).state == STATE_ON


@pytest.mark.parametrize("lamp", ["H6046"], indirect=True)
async def test_a_white_picked_as_a_colour_takes_no_level_on_a_bar(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, lamp.speaks.model.product)
    left = er.async_get(hass).async_get_entity_id("light", DOMAIN, f"{_ADDR}_left_bar")
    assert left
    lamp.written.clear()
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, left, rgb_color=(255, 213, 161), brightness=102)
    assert error.value.translation_key == "white_bar_brightness"
    assert not lamp.written


@pytest.mark.parametrize("lamp", [_flow_bars("1.00.11")], indirect=True)
async def test_bars_without_their_own_brightness_refuse_it(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, lamp.speaks.model.product)
    left = er.async_get(hass).async_get_entity_id("light", DOMAIN, f"{_ADDR}_left_bar")
    assert left
    lamp.written.clear()
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, left, brightness=102)
    assert error.value.translation_key == "part_has_no_brightness"
    assert not lamp.written


def _ceiling(protocol: str) -> Speaks:
    lamp = lamp_for("H60A6")
    model = resolve_for(
        MODELS["H60A6"], firmware=lamp.firmware.decode(), hardware=lamp.hardware.decode(), protocol=protocol
    )
    return replace(lamp, model=model, advertised=advertisement(protocol), section_count=model.segments)


@pytest.mark.parametrize("lamp", [_ceiling("1/2"), _ceiling("1/3")], ids=["1/2", "1/3"], indirect=True)
async def test_each_ceiling_light_dims_only_its_own_sections(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, lamp.speaks.model.product)
    registry = er.async_get(hass)
    panel, ring = (registry.async_get_entity_id("light", DOMAIN, f"{_ADDR}_{part}") for part in ("panel", "ring"))
    assert panel and ring
    await call(hass, ring, brightness=102)
    assert [level for level, _ in lamp.segments] == [40] * 12 + [100]
    await call(hass, panel, brightness=51)
    assert [level for level, _ in lamp.segments] == [40] * 12 + [20]
    assert lamp.brightness == 100


CEILING_PARTS = (("panel", "ring", 0), ("ring", "panel", 1))


@pytest.mark.parametrize(
    "lamp",
    [_ceiling(protocol) for protocol in ("1/1", "1/2", "1/3", "1/4")],
    ids=["1/1", "1/2", "1/3", "1/4"],
    indirect=True,
)
@pytest.mark.parametrize(("woken", "dark", "number"), CEILING_PARTS)
async def test_waking_one_ceiling_light_leaves_the_other_off(hass, setup_entry, lamp, woken, dark, number) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, lamp.speaks.model.product)
    registry = er.async_get(hass)
    main, light, other = (
        registry.async_get_entity_id("light", DOMAIN, unique)
        for unique in (_ADDR, f"{_ADDR}_{woken}", f"{_ADDR}_{dark}")
    )
    assert main and light and other
    await call(hass, main, "turn_off")
    lamp.written.clear()

    assert (await call(hass, light)).state == STATE_ON
    assert hass.states.get(main).state == STATE_ON
    assert hass.states.get(other).state == STATE_OFF
    assert [packet[:4] for packet in lamp.written if packet[0] == 0x33] == [bytes([0x33, 0x30, number, 1])]

    assert (await call(hass, light, "turn_off")).state == STATE_OFF
    assert hass.states.get(main).state == STATE_OFF


@pytest.mark.parametrize(
    ("lamp", "woken", "dark", "sent"),
    [
        ("H1771", "source_0", "source_1", "33360001"),
        ("H6046", "left_bar", "right_bar", "333301"),
        ("H6053", "right_bar", "left_bar", "333310"),
    ],
    indirect=["lamp"],
)
async def test_waking_one_part_sends_its_switch_alone(hass, setup_entry, lamp, woken, dark, sent) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, lamp.speaks.model.product)
    registry = er.async_get(hass)
    main, light, other = (
        registry.async_get_entity_id("light", DOMAIN, unique)
        for unique in (_ADDR, f"{_ADDR}_{woken}", f"{_ADDR}_{dark}")
    )
    assert main and light and other
    await call(hass, main, "turn_off")
    lamp.written.clear()

    assert (await call(hass, light)).state == STATE_ON
    assert hass.states.get(main).state == STATE_ON
    assert hass.states.get(other).state == STATE_OFF
    (command,) = [packet.hex() for packet in lamp.written if packet[0] == 0x33]
    assert command.startswith(sent)


@pytest.mark.parametrize(
    ("lamp", "mode", "field", "value"),
    [
        (_ceiling("1/2"), "rgb", "rgb_color", (255, 185, 105)),
        (_ceiling("1/3"), "color_temp", "color_temp_kelvin", 3000),
    ],
    ids=["1/2", "1/3"],
    indirect=["lamp"],
)
async def test_ceiling_lights_show_the_white_of_the_whole_lamp(hass, setup_entry, lamp, mode, field, value) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, lamp.speaks.model.product)
    registry = er.async_get(hass)
    main, *parts = (
        registry.async_get_entity_id("light", DOMAIN, unique) for unique in (_ADDR, f"{_ADDR}_panel", f"{_ADDR}_ring")
    )
    assert main and all(parts)
    for part in parts:
        await call(hass, part)
    await call(hass, main, color_temp_kelvin=3000)
    assert hass.states.get(main).attributes["color_temp_kelvin"] == 3000
    for part in parts:
        shown = hass.states.get(part).attributes
        assert (shown["color_mode"], shown[field]) == (mode, value)


@pytest.mark.parametrize("lamp", [_ceiling("1/1")], indirect=True)
async def test_a_ceiling_lamp_without_sections_only_switches_its_lights(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, lamp.speaks.model.product)
    for part in ("panel", "ring"):
        entity = er.async_get(hass).async_get_entity_id("light", DOMAIN, f"{_ADDR}_{part}")
        assert entity
        assert hass.states.get(entity).attributes["supported_color_modes"] == ["onoff"]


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
    assert [packet[:3] for packet in lamp.written if packet[0] == 0x33] == [b"\x33\x33\x11"]


@BAR_LAMP
async def test_unknown_bar_bits_read_as_both_bars_off(hass, setup_entry, lamp) -> None:
    product = lamp.speaks.model.product
    lamp.power = True
    await setup_loaded(setup_entry, product)
    right = er.async_get(hass).async_get_entity_id("light", DOMAIN, f"{_ADDR}_right_bar")
    assert right and hass.states.get(right).state == STATE_ON
    lamp.part_mask_override = 0x91
    lamp.written.clear()

    await call(hass, right, "turn_off")
    assert frame(QUERY_PREFIX, Domain.parts) in lamp.written
    assert [packet[:3] for packet in lamp.written if packet[0] != QUERY_PREFIX] == [b"\x33\x33\x00"]
    assert hass.states.get(right).state == STATE_OFF
