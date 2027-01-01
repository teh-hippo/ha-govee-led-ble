"""A floor lamp pairs its own handheld remote from its Configure window and says whether one is paired."""

import asyncio
from dataclasses import replace
from unittest.mock import patch

import pytest
from bleak.exc import BleakError
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import callback
from homeassistant.data_entry_flow import EVENT_DATA_ENTRY_FLOW_PROGRESSED, FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN, address_id
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.remote import Remote
from tests.conftest import QUICK_READ, call
from tests.fake_lamp import ADDRESS, Domain
from tests.frames import frame

ASK = frame(0xAA, 0xA4)
PAIR = frame(0x33, 0xA4, 0x01)
UNPAIR = frame(0x33, 0xA4, 0x00)
LEAVE = frame(0x33, 0xA6)
REFUSAL = frame(0x33, 0xA4, 0x01)  # the reply with a failed status
NOT_PAIRED, PAIRED, FAILED = (frame(0xEE, 0xA4, value) for value in (0, 1, 2))
POWER_QUERY, TURN_OFF = frame(0xAA, 0x01), frame(0x33, 0x01, 0x00)


def entity_id(hass, domain: str, unique: str) -> str:
    found = er.async_get(hass).async_get_entity_id(domain, DOMAIN, unique)
    assert found is not None
    return found


def status(hass) -> str:
    return hass.states.get(entity_id(hass, "sensor", f"{address_id(ADDRESS)}_remote_pairing")).state


async def until_status(hass, value: str) -> None:
    seen = asyncio.Event()

    @callback
    def check(*_) -> None:
        if status(hass) == value:
            seen.set()

    stop = hass.bus.async_listen(EVENT_STATE_CHANGED, check)
    check()
    await seen.wait()
    stop()


async def enabled_entry(hass, setup_entry, sku: str):
    """An entry whose user has enabled the Remote status."""
    er.async_get(hass).async_get_or_create("sensor", DOMAIN, f"{address_id(ADDRESS)}_remote_pairing")
    return await setup_entry(sku)


async def open_window(hass, entry):
    return await hass.config_entries.options.async_init(entry.entry_id)


async def choose(hass, result, step: str):
    return await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": step})


async def submit(hass, result):
    return await hass.config_entries.options.async_configure(result["flow_id"], {})


def window_moves_on(hass) -> asyncio.Event:
    """Set once a waiting window has its answer."""
    moved = asyncio.Event()
    hass.bus.async_listen_once(EVENT_DATA_ENTRY_FLOW_PROGRESSED, callback(lambda _: moved.set()))
    return moved


async def start_pairing(hass, entry):
    """A window that is waiting for the remote."""
    result = await choose(hass, await open_window(hass, entry), "pair_remote")
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "pair_remote")
    moved = window_moves_on(hass)
    result = await submit(hass, result)
    assert (result["type"], result["progress_action"]) == (FlowResultType.SHOW_PROGRESS, "pairing")
    await until_status(hass, "waiting")
    return result, moved


async def answer(hass, result, moved: asyncio.Event):
    await moved.wait()
    return await hass.config_entries.options.async_configure(result["flow_id"])


def answers(lamp, notice: bytes, to: bytes = PAIR) -> None:
    """The lamp sends `notice` once it has taken the request to pair."""

    def press_a_button(written: bytes) -> None:
        if written == to:
            asyncio.get_running_loop().call_soon(lamp.clients[-1].notify, notice)

    lamp.on_write = press_a_button


def limit(sku: str, seconds: float):
    """The lamp with another time limit for its remote."""
    product = MODELS[sku]

    def describe(unit, spec, via, read):
        for declaration in product.describe(unit, spec, via, read):
            yield replace(declaration, wait=seconds) if isinstance(declaration, Remote) else declaration

    return patch.dict(MODELS, {sku: replace(product, describe=describe)})


def quick_replies(sku: str):
    """The lamp with a short wait for an acknowledgement."""
    product = MODELS[sku]
    pacing = replace(product.connection.pacing, reply=QUICK_READ)
    return patch.dict(MODELS, {sku: replace(product, connection=replace(product.connection, pacing=pacing))})


def waits_that_ended(trace) -> list[object]:
    """Waits for a reply that the lamp never sent."""
    return [event for event in trace.snapshot()["events"] if event["event"] == "wait_ended"]


@pytest.mark.parametrize("lamp", ["H6072", "H607C"], indirect=True)
async def test_the_lamp_has_a_disabled_status_and_no_buttons(hass, lamp, setup_entry) -> None:
    await setup_entry(lamp.speaks.model.sku)
    registry = er.async_get(hass)
    entry = registry.async_get(entity_id(hass, "sensor", f"{address_id(ADDRESS)}_remote_pairing"))
    assert entry is not None
    assert (entry.disabled_by, entry.hidden_by) == (er.RegistryEntryDisabler.INTEGRATION, None)
    for name in ("pair_remote", "unpair_remote"):
        assert registry.async_get_entity_id("button", DOMAIN, f"{address_id(ADDRESS)}_{name}") is None


@pytest.mark.parametrize("lamp", ["H6072", "H607C"], indirect=True)
async def test_a_remote_is_paired_and_unpaired_without_changing_the_entry(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, lamp.speaks.model.sku)
    options, coordinator = dict(entry.options), entry.runtime_data
    assert ASK in lamp.written and status(hass) == "not_paired"

    menu = await open_window(hass, entry)
    assert (menu["type"], menu["menu_options"]) == (FlowResultType.MENU, ["device_options", "pair_remote"])
    answers(lamp, PAIRED)
    moved = window_moves_on(hass)
    result = await submit(hass, await choose(hass, menu, "pair_remote"))
    result = await answer(hass, result, moved)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "remote_paired")
    assert PAIR in lamp.written and LEAVE not in lamp.written
    assert status(hass) == "paired"

    lamp.on_write, lamp.remote_paired = None, 1
    menu = await open_window(hass, entry)
    assert menu["menu_options"] == ["device_options", "unpair_remote"]
    confirm = await choose(hass, menu, "unpair_remote")
    assert confirm["type"] is FlowResultType.FORM
    lamp.written.clear()
    moved = window_moves_on(hass)
    result = await submit(hass, confirm)
    assert (result["type"], result["progress_action"]) == (FlowResultType.SHOW_PROGRESS, "unpairing")
    # The lamp may still answer that it is paired: only its later word ends the wait.
    await entry.runtime_data.async_refresh()
    assert status(hass) == "paired" and ASK not in lamp.written
    assert hass.config_entries.options.async_get(result["flow_id"])["step_id"] == "unpairing"
    lamp.clients[-1].notify(NOT_PAIRED)
    result = await answer(hass, result, moved)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "remote_unpaired")
    assert UNPAIR in lamp.written and LEAVE not in lamp.written
    assert status(hass) == "not_paired"

    await hass.async_block_till_done()
    assert (dict(entry.options), entry.runtime_data) == (options, coordinator)


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_the_device_options_are_behind_the_menu(hass, lamp, setup_entry) -> None:
    entry = await setup_entry("H6072")
    form = await choose(hass, await open_window(hass, entry), "device_options")
    assert (form["type"], form["step_id"]) == (FlowResultType.FORM, "init")
    result = await submit(hass, form)
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize("lamp", ["H6076"], indirect=True)
async def test_a_lamp_without_a_remote_has_no_menu(hass, lamp, setup_entry) -> None:
    result = await open_window(hass, await setup_entry("H6076"))
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "init")


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
@pytest.mark.parametrize("notice", [FAILED, NOT_PAIRED])
async def test_a_failed_attempt_offers_another(hass, lamp, setup_entry, notice) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H607C")
    result, moved = await start_pairing(hass, entry)
    lamp.clients[-1].notify(notice)
    result = await answer(hass, result, moved)
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, "pair_not_found")
    assert result["menu_options"] == ["try_again"]
    assert LEAVE not in lamp.written  # the lamp ended the wait itself
    assert status(hass) == "not_paired"

    answers(lamp, PAIRED)
    moved = window_moves_on(hass)
    result = await answer(hass, await choose(hass, result, "try_again"), moved)
    assert result["reason"] == "remote_paired"
    assert lamp.written.count(PAIR) == 2


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_a_lamp_that_is_off_is_told_and_sent_nothing(hass, lamp, setup_entry) -> None:
    entry = await enabled_entry(hass, setup_entry, "H6072")
    form = await choose(hass, await open_window(hass, entry), "pair_remote")
    lamp.written.clear()
    result = await submit(hass, form)
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, "pair_lamp_off")
    assert PAIR not in lamp.written


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
@pytest.mark.parametrize("step", ["pair_unreachable", "pair_refused"])
async def test_each_failure_has_its_own_message(hass, lamp, setup_entry, step) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H6072")
    form = await choose(hass, await open_window(hass, entry), "pair_remote")
    if step == "pair_unreachable":
        lamp.fail["write"] = BleakError("gone")
    else:
        lamp.ack_delay[0xA4] = None
        answers(lamp, REFUSAL)
    moved = window_moves_on(hass)
    result = await submit(hass, form)
    if result["type"] is FlowResultType.SHOW_PROGRESS:
        result = await answer(hass, result, moved)
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, step)


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_a_second_window_is_told_the_lamp_is_busy(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H6072")
    first, moved = await start_pairing(hass, entry)
    result = await submit(hass, await choose(hass, await open_window(hass, entry), "pair_remote"))
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, "pair_busy")
    assert lamp.written.count(PAIR) == 1 and status(hass) == "waiting"
    lamp.clients[-1].notify(PAIRED)
    assert (await answer(hass, first, moved))["reason"] == "remote_paired"


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_closing_the_window_ends_the_lamp_s_wait(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H6072")
    result, _moved = await start_pairing(hass, entry)
    hass.config_entries.options.async_abort(result["flow_id"])  # what closing the window calls
    await until_status(hass, "not_paired")
    await hass.async_block_till_done()
    assert lamp.written[-1] == LEAVE


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_the_time_limit_ends_the_wait(hass, lamp, setup_entry) -> None:
    lamp.power = True
    with limit("H6072", 0):
        entry = await enabled_entry(hass, setup_entry, "H6072")
        form = await choose(hass, await open_window(hass, entry), "pair_remote")
        moved = window_moves_on(hass)
        result = await answer(hass, await submit(hass, form), moved)
    assert result["step_id"] == "pair_not_found"
    assert lamp.written[lamp.written.index(PAIR) + 1] == LEAVE
    assert status(hass) == "not_paired"


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_another_command_goes_out_at_once_when_the_lamp_ignores_leaving(hass, lamp, setup_entry) -> None:
    lamp.power = True
    lamp.ack_delay[0xA6] = None
    entry = await enabled_entry(hass, setup_entry, "H6072")
    result, moved = await start_pairing(hass, entry)
    lamp.written.clear()
    await call(hass, entity_id(hass, "light", address_id(ADDRESS)), "turn_off")
    assert lamp.written[:2] == [LEAVE, TURN_OFF]
    assert not waits_that_ended(entry.runtime_data.device.link.trace)
    assert (await answer(hass, result, moved))["step_id"] == "pair_not_found"
    assert status(hass) == "not_paired"


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_unloading_ends_the_wait_without_waiting_for_the_lamp(hass, lamp, setup_entry) -> None:
    lamp.power = True
    lamp.ack_delay[0xA6] = None
    entry = await enabled_entry(hass, setup_entry, "H607C")
    result, moved = await start_pairing(hass, entry)
    trace = entry.runtime_data.device.link.trace
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert lamp.written[-1] == LEAVE
    assert not waits_that_ended(trace)
    assert (await answer(hass, result, moved))["step_id"] == "pair_unreachable"


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_an_unexpected_error_while_leaving_still_ends_the_wait(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H6072")
    result, moved = await start_pairing(hass, entry)

    def break_on_leave(written: bytes) -> None:
        if written == LEAVE:
            raise RuntimeError("unexpected")

    lamp.on_write = break_on_leave
    await call(hass, entity_id(hass, "light", address_id(ADDRESS)), "turn_off")
    assert TURN_OFF in lamp.written
    assert (await answer(hass, result, moved))["step_id"] == "pair_not_found"
    assert status(hass) == "not_paired"


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_a_light_turned_off_elsewhere_keeps_waiting(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H607C")
    result, moved = await start_pairing(hass, entry)
    lamp.written.clear()
    lamp.power = False
    await entry.runtime_data.async_refresh()
    assert POWER_QUERY in lamp.written and LEAVE not in lamp.written
    assert status(hass) == "waiting"
    lamp.clients[-1].notify(PAIRED)
    assert (await answer(hass, result, moved))["reason"] == "remote_paired"


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_a_new_connection_ends_the_wait(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H6072")
    result, moved = await start_pairing(hass, entry)
    lamp.written.clear()
    await entry.runtime_data.device.link.release()  # closing it ourselves is not reported as a loss
    assert status(hass) == "waiting"
    await entry.runtime_data.async_refresh()
    assert (await answer(hass, result, moved))["step_id"] == "pair_not_found"
    assert LEAVE not in lamp.written
    assert status(hass) == "not_paired"


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_any_answer_but_zero_is_a_paired_remote(hass, lamp, setup_entry) -> None:
    lamp.remote_paired = 2
    entry = await enabled_entry(hass, setup_entry, "H6072")
    assert status(hass) == "paired"
    assert (await open_window(hass, entry))["menu_options"] == ["device_options", "unpair_remote"]


@pytest.mark.parametrize(
    ("lamp", "shows", "choice"),
    [("H6072", "not_paired", "pair_remote"), ("H607C", "unknown", "read_remote")],
    indirect=["lamp"],
)
async def test_no_answer_means_what_the_lamp_says(hass, lamp, quick_reads, setup_entry, shows, choice) -> None:
    lamp.drop[Domain.remote_pairing] = 3  # the connect read, its one retry and the read on opening
    entry = await enabled_entry(hass, setup_entry, lamp.speaks.model.sku)
    assert status(hass) == shows
    menu = await open_window(hass, entry)
    assert lamp.drop[Domain.remote_pairing] == 0
    assert menu["menu_options"] == ["device_options", choice]
    assert status(hass) == shows

    menu = await open_window(hass, entry)  # the lamp answers this time
    assert menu["menu_options"] == ["device_options", "pair_remote"]


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_a_pairing_that_could_not_be_read_can_be_read_again(hass, lamp, quick_reads, setup_entry) -> None:
    lamp.drop[Domain.remote_pairing] = 3
    entry = await enabled_entry(hass, setup_entry, "H607C")
    menu = await open_window(hass, entry)
    lamp.remote_paired = 1
    menu = await choose(hass, menu, "read_remote")
    assert (menu["step_id"], menu["menu_options"]) == ("menu", ["device_options", "unpair_remote"])


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_opening_asks_a_lamp_that_is_off_once(hass, lamp, setup_entry) -> None:
    lamp.remote_paired = 1
    entry = await enabled_entry(hass, setup_entry, "H6072")
    assert not lamp.power
    lamp.remote_paired = 0  # a change the lamp's notice of never arrived
    lamp.written.clear()
    assert (await open_window(hass, entry))["menu_options"] == ["device_options", "pair_remote"]
    assert lamp.written.count(ASK) == 1
    assert status(hass) == "not_paired"


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_opening_without_a_link_shows_what_was_last_known(hass, lamp, setup_entry) -> None:
    lamp.remote_paired = 1
    entry = await enabled_entry(hass, setup_entry, "H6072")
    await entry.runtime_data.device.link.release()
    lamp.remote_paired, links = 0, len(lamp.clients)
    lamp.written.clear()
    assert (await open_window(hass, entry))["menu_options"] == ["device_options", "unpair_remote"]
    assert lamp.written == [] and len(lamp.clients) == links


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_a_window_outliving_its_entry_can_still_be_read_again(hass, lamp, setup_entry) -> None:
    entry = await enabled_entry(hass, setup_entry, "H6072")
    menu = await open_window(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    menu = await hass.config_entries.options.async_configure(menu["flow_id"])
    assert menu["menu_options"] == ["device_options", "read_remote"]
    assert (await choose(hass, menu, "read_remote"))["menu_options"] == ["device_options", "read_remote"]


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_an_old_form_does_not_pair_a_paired_lamp_again(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H6072")
    form = await choose(hass, await open_window(hass, entry), "pair_remote")
    lamp.clients[-1].notify(PAIRED)
    menu = await submit(hass, form)
    assert (menu["type"], menu["menu_options"]) == (FlowResultType.MENU, ["device_options", "unpair_remote"])
    assert PAIR not in lamp.written


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_a_missed_answer_keeps_a_paired_remote(hass, lamp, quick_reads, setup_entry) -> None:
    lamp.remote_paired = 1
    entry = await enabled_entry(hass, setup_entry, "H6072")
    lamp.drop[Domain.remote_pairing] = 2  # the connect read and its one retry
    await entry.runtime_data.device.link.release()
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert lamp.drop[Domain.remote_pairing] == 0
    assert status(hass) == "paired"


async def start_unpairing(hass, entry):
    """A window that is waiting for the lamp to say it unpaired its remote."""
    confirm = await choose(hass, await open_window(hass, entry), "unpair_remote")
    moved = window_moves_on(hass)
    result = await submit(hass, confirm)
    assert (result["type"], result["step_id"]) == (FlowResultType.SHOW_PROGRESS, "unpairing")
    return result, moved


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_an_unpair_the_lamp_never_reports_waits_until_the_window_closes(hass, lamp, setup_entry) -> None:
    lamp.power, lamp.remote_paired = True, 1
    entry = await enabled_entry(hass, setup_entry, "H607C")
    result, moved = await start_unpairing(hass, entry)
    assert not moved.is_set() and status(hass) == "paired"
    hass.config_entries.options.async_abort(result["flow_id"])
    await hass.async_block_till_done(wait_background_tasks=True)
    assert lamp.written[-1] == LEAVE
    assert status(hass) == "paired"


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_a_failed_unpair_is_not_reported_as_unpaired(hass, lamp, setup_entry) -> None:
    lamp.power, lamp.remote_paired = True, 1
    entry = await enabled_entry(hass, setup_entry, "H6072")
    result, moved = await start_unpairing(hass, entry)
    lamp.clients[-1].notify(FAILED)
    assert (await answer(hass, result, moved))["reason"] == "remote_still_paired"
    assert status(hass) == "paired"
    lamp.remote_paired = 1  # what failed left the lamp as it was
    assert (await open_window(hass, entry))["menu_options"] == ["device_options", "unpair_remote"]


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_a_request_the_lamp_does_not_acknowledge_leaves_the_wait(hass, lamp, setup_entry) -> None:
    lamp.power = True
    lamp.ack_delay[0xA4] = None
    with quick_replies("H6072"):
        entry = await enabled_entry(hass, setup_entry, "H6072")
        form = await choose(hass, await open_window(hass, entry), "pair_remote")
        moved = window_moves_on(hass)
        result = await answer(hass, await submit(hass, form), moved)
    assert result["step_id"] == "pair_unreachable"
    assert lamp.written[lamp.written.index(PAIR) + 1] == LEAVE
    assert status(hass) == "not_paired"


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
@pytest.mark.parametrize("reason", ["remote_lamp_off", "remote_unreachable"])
async def test_an_unpair_that_cannot_be_sent_says_why(hass, lamp, setup_entry, reason) -> None:
    lamp.power, lamp.remote_paired = reason != "remote_lamp_off", 1
    entry = await enabled_entry(hass, setup_entry, "H6072")
    confirm = await choose(hass, await open_window(hass, entry), "unpair_remote")
    if reason == "remote_unreachable":
        lamp.fail["write"] = BleakError("gone")
    lamp.written.clear()
    moved = window_moves_on(hass)
    result = await submit(hass, confirm)
    if result["type"] is FlowResultType.SHOW_PROGRESS:
        result = await answer(hass, result, moved)
    assert result["reason"] == reason
    assert UNPAIR not in lamp.written


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_a_window_left_open_past_the_entry_says_the_light_is_unreachable(hass, lamp, setup_entry) -> None:
    lamp.power, lamp.remote_paired = True, 1
    entry = await enabled_entry(hass, setup_entry, "H6072")
    unpairing = await choose(hass, await open_window(hass, entry), "unpair_remote")
    lamp.remote_paired = 0
    with limit("H6072", 0):
        assert await hass.config_entries.async_reload(entry.entry_id)
        failed, moved = await choose(hass, await open_window(hass, entry), "pair_remote"), window_moves_on(hass)
        failed = await answer(hass, await submit(hass, failed), moved)
    assert await hass.config_entries.async_unload(entry.entry_id)
    unreachable = await choose(hass, failed, "try_again")
    assert unreachable["step_id"] == "pair_unreachable"
    again = await hass.config_entries.options.async_configure(unreachable["flow_id"])
    assert (again["type"], again["step_id"]) == (FlowResultType.MENU, "pair_unreachable")
    assert (await submit(hass, unpairing))["reason"] == "remote_unreachable"
