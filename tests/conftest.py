from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import State
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import CONFIG_ENTRY_VERSION, DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests import ADDRESS
from tests.pytest_lock import acquire_checkout_lock
lazy from tests.fake_lamp import FakeClient, Lamp, Speaks, lamp_for
lazy from tests.models.simulated import SIMULATED

_CHECKOUT_LOCK_KEY = "govee_checkout_lock"
QUICK_READ = 0.01  # seconds
QUICK_SCAN = 0.01  # seconds


def pytest_sessionstart(session: pytest.Session) -> None:
    if hasattr(session.config, "workerinput"):
        return
    lock_path = Path(__file__).parents[1] / ".pytest-lock"
    try:
        lock = acquire_checkout_lock(lock_path)
    except RuntimeError as error:
        pytest.exit(str(error), returncode=pytest.ExitCode.USAGE_ERROR)
    setattr(session.config, _CHECKOUT_LOCK_KEY, lock)


def pytest_unconfigure(config: pytest.Config) -> None:
    lock = getattr(config, _CHECKOUT_LOCK_KEY, None)
    if lock is not None:
        lock.close()


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    (Path(hass_tmp_config_dir) / ".storage").mkdir()
    return hass_tmp_config_dir


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    return


@pytest.fixture(autouse=True)
def quick_protocol_id_scan():
    """A lamp without a protocol ID waits out the whole scan; a short one keeps such tests quick."""
    with patch("custom_components.ha_govee_led_ble.runtime.ble_connection.PROTOCOL_ID_WAIT", QUICK_SCAN):
        yield


@pytest.fixture
def lamp(hass, enable_bluetooth, request):
    """A fake lamp in range of HA's Bluetooth; every BLE connection reaches it."""
    selected = getattr(request, "param", None)
    sku = selected or getattr(request.module, "LAMP_SKU", None)
    assert sku is not None, "set LAMP_SKU or parametrize the lamp fixture"
    speaks = selected if isinstance(selected, Speaks) else lamp_for(sku)
    info = BluetoothServiceInfo(speaks.name, ADDRESS, -60, speaks.advertised, {}, [], "local")
    inject_bluetooth_service_info(hass, info)
    lamp = SIMULATED.get(speaks.model.sku, Lamp)(speaks)
    with (
        patch.object(FakeClient, "lamp", lamp, create=True),
        patch.dict(MODELS, {speaks.model.sku: speaks.model.product}),
        patch("custom_components.ha_govee_led_ble.runtime.ble_connection.BleakClientWithServiceCache", FakeClient),
    ):
        yield lamp


@pytest.fixture
def quick_reads(lamp):
    """An unanswered query is asked many times before the link ends; a short read wait keeps such tests quick."""
    model = lamp.speaks.model.product
    pacing = replace(model.pacing, read=QUICK_READ, handshake=QUICK_READ)
    with patch.dict(MODELS, {model.sku: replace(model, connection=replace(model.connection, pacing=pacing))}):
        yield


def govee_entry(sku: str, **kwargs) -> MockConfigEntry:
    """An entry as the config flow writes it, with any field overridden."""
    fields = {
        "domain": DOMAIN,
        "version": CONFIG_ENTRY_VERSION,
        "unique_id": ADDRESS,
        "title": f"Govee {sku}",
    }
    return MockConfigEntry(**fields | {"data": {"model": sku}, "options": {"register_effect_studio": True}} | kwargs)


@pytest.fixture
async def setup_entry(hass):
    """Add and set up config entries exactly as given; every loaded entry is unloaded afterwards."""
    entries: list[MockConfigEntry] = []

    async def setup(sku: str | MockConfigEntry | None = None, **kwargs) -> MockConfigEntry:
        if isinstance(sku, MockConfigEntry):
            entry = sku
        else:
            assert sku is not None, "pass a synthetic SKU"
            entry = govee_entry(sku, **kwargs)
        if entry.entry_id not in (configured.entry_id for configured in hass.config_entries.async_entries(DOMAIN)):
            entry.add_to_hass(hass)
        entries.append(entry)
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        return entry

    yield setup
    for entry in entries:
        if entry.state is ConfigEntryState.LOADED:
            await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def setup_loaded(setup_entry, model, **options) -> None:
    """Set up an entry for `model`, with any options, and assert it loaded."""
    entry = await setup_entry(
        model.sku, title=f"Govee {model.sku}", data={"model": model.sku}, **({"options": options} if options else {})
    )
    assert entry.state is ConfigEntryState.LOADED, entry.reason


async def call(hass, entity: str, service: str = "turn_on", /, *, domain: str = "light", **data) -> State:
    """A service call on one entity, settled; the entity's state after."""
    await hass.services.async_call(domain, service, {"entity_id": entity, **data}, blocking=True)
    await hass.async_block_till_done()
    state = hass.states.get(entity)
    assert state is not None
    return state
