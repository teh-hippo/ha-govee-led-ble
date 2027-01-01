"""A floor lamp pairs its own handheld remote and says whether one is paired."""

import asyncio
from dataclasses import replace
from unittest.mock import patch

import pytest
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN, address_id
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.remote import Remote
from custom_components.ha_govee_led_ble.runtime.intents import RemotePairing
from tests.conftest import call
from tests.fake_lamp import ADDRESS, Domain
from tests.frames import frame

ENTITIES = (("button", "pair_remote"), ("button", "unpair_remote"), ("sensor", "remote_pairing"))
ASK = frame(0xAA, 0xA4)
PAIR = frame(0x33, 0xA4, 0x01)
UNPAIR = frame(0x33, 0xA4, 0x00)
LEAVE = frame(0x33, 0xA6)
NOT_PAIRED, PAIRED, FAILED = (frame(0xEE, 0xA4, value) for value in (0, 1, 2))
POWER_QUERY, TURN_OFF = frame(0xAA, 0x01), frame(0x33, 0x01, 0x00)


def entity_id(hass, domain: str, name: str) -> str:
    found = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{address_id(ADDRESS)}_{name}")
    assert found is not None
    return found


def shown(hass) -> tuple[str, str, str]:
    pair, unpair, status = (hass.states.get(entity_id(hass, *entity)).state for entity in ENTITIES)
    return pair, unpair, status


def usable(hass) -> tuple[bool, bool, str]:
    pair, unpair, status = shown(hass)
    return pair != "unavailable", unpair != "unavailable", status


async def press(hass, name: str) -> None:
    await call(hass, entity_id(hass, "button", name), "press", domain="button")


async def enabled_entry(hass, setup_entry, sku: str):
    """An entry whose user has enabled the three entities."""
    for domain, name in ENTITIES:
        er.async_get(hass).async_get_or_create(domain, DOMAIN, f"{address_id(ADDRESS)}_{name}")
    return await setup_entry(sku)


def answers(lamp, notice: bytes) -> None:
    """The lamp reports `notice` once it has taken the request to pair."""

    def press_a_button(written: bytes) -> None:
        if written == PAIR:
            asyncio.get_running_loop().call_soon(lamp.clients[-1].notify, notice)

    lamp.on_write = press_a_button


async def until_status(hass, value: str) -> None:
    entity, seen = entity_id(hass, "sensor", "remote_pairing"), asyncio.Event()

    @callback
    def check(*_) -> None:
        if hass.states.get(entity).state == value:
            seen.set()

    stop = hass.bus.async_listen(EVENT_STATE_CHANGED, check)
    check()
    await seen.wait()
    stop()


async def start_pairing(hass) -> asyncio.Task[None]:
    """A press that is still waiting for the remote."""
    pairing = asyncio.create_task(press(hass, "pair_remote"))
    await until_status(hass, "waiting")
    return pairing


async def not_paired(pairing: asyncio.Task[None]) -> None:
    with pytest.raises(HomeAssistantError) as error:
        await pairing
    assert error.value.translation_key == "remote_not_paired"


def limit(sku: str, seconds: float):
    """The lamp with another time limit for its remote."""
    product = MODELS[sku]

    def describe(unit, spec, via, read):
        for declaration in product.describe(unit, spec, via, read):
            yield replace(declaration, wait=seconds) if isinstance(declaration, Remote) else declaration

    return patch.dict(MODELS, {sku: replace(product, describe=describe)})


@pytest.mark.parametrize("lamp", ["H6072", "H607C"], indirect=True)
async def test_the_remote_entities_are_disabled_until_a_user_enables_them(hass, lamp, setup_entry) -> None:
    await setup_entry(lamp.speaks.model.sku)
    registry = er.async_get(hass)
    for domain, name in ENTITIES:
        entry = registry.async_get(entity_id(hass, domain, name))
        assert entry is not None
        assert (entry.disabled_by, entry.hidden_by) == (er.RegistryEntryDisabler.INTEGRATION, None), name


@pytest.mark.parametrize("lamp", ["H6072", "H607C"], indirect=True)
async def test_a_remote_is_paired_and_forgotten(hass, lamp, setup_entry) -> None:
    lamp.power = True
    await enabled_entry(hass, setup_entry, lamp.speaks.model.sku)
    assert ASK in lamp.written and usable(hass) == (True, False, "not_paired")

    answers(lamp, PAIRED)
    await press(hass, "pair_remote")
    assert PAIR in lamp.written and LEAVE not in lamp.written
    assert usable(hass) == (False, True, "paired")

    lamp.written.clear()
    lamp.remote_paired = 1
    await press(hass, "unpair_remote")
    assert lamp.written[:2] == [UNPAIR, ASK]
    assert usable(hass) == (True, False, "not_paired")


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_any_answer_but_zero_is_a_paired_remote(hass, lamp, setup_entry) -> None:
    lamp.remote_paired = 2
    await enabled_entry(hass, setup_entry, "H6072")
    assert usable(hass) == (False, True, "paired")


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
@pytest.mark.parametrize("notice", [FAILED, NOT_PAIRED])
async def test_a_failed_attempt_is_told_and_the_lamp_stays_unpaired(hass, lamp, setup_entry, notice) -> None:
    lamp.power = True
    await enabled_entry(hass, setup_entry, "H607C")
    answers(lamp, notice)
    with pytest.raises(HomeAssistantError) as error:
        await press(hass, "pair_remote")
    assert error.value.translation_key == "remote_not_paired"
    assert LEAVE not in lamp.written  # the lamp ended the wait itself
    assert usable(hass) == (True, False, "not_paired")


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_nothing_is_sent_to_a_lamp_that_is_off(hass, lamp, setup_entry) -> None:
    await enabled_entry(hass, setup_entry, "H6072")
    lamp.written.clear()
    with pytest.raises(HomeAssistantError) as error:
        await press(hass, "pair_remote")
    assert error.value.translation_key == "remote_needs_lamp_on"
    assert PAIR not in lamp.written


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_the_time_limit_ends_the_wait_and_a_retry_starts_at_once(hass, lamp, setup_entry) -> None:
    lamp.power = True
    with limit("H6072", 0):
        entry = await enabled_entry(hass, setup_entry, "H6072")
        await not_paired(asyncio.create_task(press(hass, "pair_remote")))
        assert lamp.written[lamp.written.index(PAIR) + 1] == LEAVE
        assert usable(hass) == (True, False, "not_paired")

        lamp.written.clear()
        await not_paired(asyncio.create_task(press(hass, "pair_remote")))
    assert lamp.written == [PAIR, LEAVE]
    events = entry.runtime_data.device.link.trace.snapshot()["events"]
    assert not [event for event in events if event["event"] == "owed_answer_lost"]

    lamp.clients[-1].notify(PAIRED)  # the lamp's word still counts
    await until_status(hass, "paired")


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_another_command_leaves_the_wait_first_and_goes_out(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H6072")
    registry = er.async_get(hass)
    light = next(
        item.entity_id
        for item in er.async_entries_for_config_entry(registry, entry.entry_id)
        if item.unique_id == address_id(ADDRESS)
    )
    pairing = await start_pairing(hass)
    lamp.written.clear()
    await call(hass, light, "turn_off")
    assert lamp.written[:2] == [LEAVE, TURN_OFF]
    await not_paired(pairing)
    assert usable(hass) == (True, False, "not_paired")


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_a_poll_goes_out_and_leaves_the_wait_running(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H607C")
    pairing = await start_pairing(hass)
    lamp.written.clear()
    await entry.runtime_data.async_refresh()
    assert POWER_QUERY in lamp.written and LEAVE not in lamp.written
    assert usable(hass) == (False, False, "waiting")
    lamp.clients[-1].notify(PAIRED)
    await pairing
    assert usable(hass) == (False, True, "paired")


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_a_second_press_neither_waits_again_nor_pairs_a_paired_remote(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H6072")
    first, second = (asyncio.create_task(entry.runtime_data.submit(RemotePairing(True))) for _ in range(2))
    await second
    assert lamp.written.count(PAIR) == 1 and not first.done()
    lamp.clients[-1].notify(PAIRED)
    await first
    await entry.runtime_data.submit(RemotePairing(True))
    assert lamp.written.count(PAIR) == 1 and LEAVE not in lamp.written


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_closing_the_connection_leaves_the_wait_first(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H607C")
    pairing = await start_pairing(hass)
    await entry.runtime_data.device.shutdown()
    await not_paired(pairing)
    assert lamp.written[-1] == LEAVE


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_a_cancelled_press_leaves_the_wait(hass, lamp, setup_entry) -> None:
    lamp.power = True
    await enabled_entry(hass, setup_entry, "H6072")
    pairing = await start_pairing(hass)
    pairing.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pairing
    assert lamp.written[-1] == LEAVE
    await until_status(hass, "not_paired")


@pytest.mark.parametrize("lamp", ["H6072"], indirect=True)
async def test_an_unexpected_error_while_leaving_still_ends_the_wait(hass, lamp, setup_entry) -> None:
    lamp.power = True
    entry = await enabled_entry(hass, setup_entry, "H6072")
    pairing = await start_pairing(hass)

    def break_on_leave(written: bytes) -> None:
        if written == LEAVE:
            raise RuntimeError("unexpected")

    lamp.on_write = break_on_leave
    await entry.runtime_data.submit(RemotePairing(False))
    await not_paired(pairing)
    assert usable(hass) == (True, False, "not_paired")


@pytest.mark.parametrize(
    ("lamp", "shows"), [("H6072", (True, False, "not_paired")), ("H607C", (False, False, "unknown"))], indirect=["lamp"]
)
async def test_no_answer_means_what_the_lamp_says_it_means(hass, lamp, quick_reads, setup_entry, shows) -> None:
    lamp.drop[Domain.remote_pairing] = 2  # the connect read and its one retry
    await enabled_entry(hass, setup_entry, lamp.speaks.model.sku)
    assert usable(hass) == shows
    assert lamp.drop[Domain.remote_pairing] == 0
