"""How Effect Off plays a look: every message goes, answers are not waited for one by one, and the lamp's own reports
decide what it left."""

import asyncio
from contextlib import suppress
from dataclasses import replace
from unittest.mock import patch

import pytest

from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.exchange import RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.conftest import call
from tests.frames import frame
from tests.identified import resolve_for

COMMAND, UPLOAD, QUERY = 0x33, 0xA3, 0xAA
BRIGHTNESS = bytes((COMMAND, 4))
SHOW_UPLOAD = bytes((COMMAND, 5, 0x15, 0))
SECTION_PAGE = bytes((QUERY, 0xA5))
QUICK = 1.0  # well under the wait for one answer
COLOUR_OPCODE, LATE, SHORT_WAIT = 5, 0.2, 0.5
AFTER_THE_WAIT = 0.7  # after one wait for an answer has run out, before a second has


async def _device(setup_entry, lamp):
    device = (await setup_entry(lamp.speaks.model.sku)).runtime_data.device
    await device.refresh()
    return device


def _look(device) -> list[bytes]:
    snapshot = device.static_snapshot()
    assert snapshot is not None
    return intents.frames(device.identity.current, intents.PutBack(snapshot))


def _written(lamp, mark: int) -> list[bytes]:
    return [packet for packet in lamp.written[mark:] if packet[0] in (COMMAND, UPLOAD)]


async def _off(device, lamp) -> list[bytes]:
    snapshot = device.static_snapshot()
    assert snapshot is not None
    mark = len(lamp.written)
    assert await device.submit(intents.PutBack(snapshot))
    return _written(lamp, mark)


@pytest.mark.parametrize("lamp", ["H607C", "H6053", "H6046", "H612A"], indirect=True)
async def test_a_second_off_sends_what_the_first_sent(hass, lamp, setup_entry) -> None:
    device = await _device(setup_entry, lamp)
    first = await _off(device, lamp)
    assert first == _look(device)
    assert await _off(device, lamp) == first


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_a_refused_message_stops_nothing_and_fails_the_action_after_the_pages_are_read(
    hass, lamp, setup_entry
) -> None:
    device = await _device(setup_entry, lamp)
    look = _look(device)
    lamp.declines = lambda data: "refused" if data == look[3] else None
    mark = len(lamp.written)
    with pytest.raises(RejectedError):
        await device.submit(intents.PutBack(device.static_snapshot()))
    assert _written(lamp, mark) == look
    after = lamp.written[mark:]
    assert any(packet[:2] == SECTION_PAGE for packet in after[after.index(look[-1]) :])
    lamp.declines = None
    assert await _off(device, lamp) == look


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_an_unanswered_message_is_not_waited_for_and_fails_nothing(hass, lamp, setup_entry) -> None:
    device = await _device(setup_entry, lamp)
    look = _look(device)
    lamp.declines = lambda data: "unanswered" if data == look[3] else None
    clock = asyncio.get_running_loop()
    mark, started = len(lamp.written), clock.time()
    await device.submit(intents.PutBack(device.static_snapshot()))
    assert _written(lamp, mark) == look
    assert clock.time() - started < QUICK


@pytest.mark.parametrize("answer", ["refused", "unanswered"])
@pytest.mark.parametrize("lamp", ["H612A"], indirect=True)
async def test_the_messages_after_an_upload_go_whatever_its_answer(hass, lamp, setup_entry, answer) -> None:
    device = await _device(setup_entry, lamp)
    look = _look(device)
    assert [packet[:4] for packet in look[-2:]] == [SHOW_UPLOAD] * 2
    lamp.uploads = answer
    mark = len(lamp.written)
    if answer == "refused":
        with pytest.raises(RejectedError):
            await device.submit(intents.PutBack(device.static_snapshot()))
    else:
        await device.submit(intents.PutBack(device.static_snapshot()))
    assert _written(lamp, mark) == look
    assert device.link.connected


@pytest.fixture
def short_answer_wait(lamp):
    model = lamp.speaks.model.product
    pacing = replace(model.pacing, reply=SHORT_WAIT)
    with patch.dict(MODELS, {model.sku: replace(model, connection=replace(model.connection, pacing=pacing))}):
        yield


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_the_next_command_does_not_take_a_late_answer_as_its_own(
    hass, lamp, short_answer_wait, setup_entry
) -> None:
    device = await _device(setup_entry, lamp)
    lamp.ack_delay[COLOUR_OPCODE] = LATE
    await device.submit(intents.PutBack(device.static_snapshot()))
    lamp.ack_delay.clear()
    lamp.declines = lambda _data: "unanswered"
    result = None
    with suppress(UnansweredError):
        result = await device.submit(intents.Colour((0, 0, 255)))
    assert not result


@pytest.mark.parametrize("lamp", ["H6006"], indirect=True)
async def test_an_answer_not_come_by_the_end_of_the_look_stays_owed(hass, lamp, short_answer_wait, setup_entry) -> None:
    device = await _device(setup_entry, lamp)
    assert _look(device)[-1][:2] == bytes((COMMAND, COLOUR_OPCODE))
    lamp.ack_delay[COLOUR_OPCODE] = AFTER_THE_WAIT
    assert not await device.submit(intents.PutBack(device.static_snapshot()))
    lamp.ack_delay.clear()
    lamp.declines = lambda _data: "unanswered"
    result = None
    with suppress(UnansweredError):
        result = await device.submit(intents.Colour((0, 0, 255)))
    assert not result


@pytest.mark.parametrize("lamp", ["H6006"], indirect=True)
async def test_an_answer_owed_from_before_the_look_is_not_counted_as_its_own(
    hass, lamp, short_answer_wait, setup_entry
) -> None:
    device = await _device(setup_entry, lamp)
    snapshot = device.static_snapshot()
    lamp.ack_delay[COLOUR_OPCODE] = AFTER_THE_WAIT
    with suppress(UnansweredError):
        await device.submit(intents.Colour((0, 0, 255)))
    lamp.ack_delay.clear()
    assert await device.submit(intents.PutBack(snapshot))


@pytest.mark.parametrize("lamp", ["H617A", "H6093"], indirect=True)
async def test_off_brings_back_the_brightness_from_before_the_effect(hass, lamp, setup_entry) -> None:
    await setup_entry(lamp.speaks.model.sku)
    [light] = [state.entity_id for state in hass.states.async_all("light") if state.attributes.get("effect_list")]
    effect = hass.states.get(light).attributes["effect_list"][1]
    if lamp.speaks.model.appearance:  # its stored look is steady once it plays
        await call(hass, light, effect=effect)
        await call(hass, light, effect="off")
    await call(hass, light, brightness_pct=80)
    before = lamp.brightness
    assert (await call(hass, light, effect=effect)).attributes["effect"] == effect
    await call(hass, light, brightness_pct=30)
    assert lamp.brightness != before
    mark = len(lamp.written)
    await call(hass, light, effect="off")
    assert lamp.brightness == before
    assert len([packet for packet in _written(lamp, mark) if packet[:2] == BRIGHTNESS]) == 1

    await call(hass, light, effect=effect)
    mark = len(lamp.written)
    await call(hass, light, effect="off", brightness_pct=50)
    asked = [packet for packet in _written(lamp, mark) if packet[:2] == BRIGHTNESS]
    assert asked == [frame(COMMAND, 4, lamp.speaks.model.commands.brightness(50))]


def test_a_reported_brightness_goes_back_as_the_lamp_counts_it() -> None:
    model = resolve_for(MODELS["H6125"], "10/1", firmware="1.06.00", hardware="1.00.03")
    assert (model.commands.brightness(1), model.commands.brightness(100)) == (6, 254)
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)
    state.observe({"mode": ("static", 0)} | {("colour", n): (255, 0, 0) for n in range(1, model.segments + 1)})
    reported = decode(model, frame(QUERY, 4, 7))
    assert isinstance(reported, Reply)
    state.observe(reported.fields)
    baseline = state.baseline
    assert baseline is not None and baseline[BRIGHTNESS_NUMBER] == 7
    assert intents.frames(model, intents.PutBack(intents.Snapshot(baseline)))[0] == frame(COMMAND, 4, 7)
