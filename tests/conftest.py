from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import CONFIG_ENTRY_VERSION, DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests.fake_lamp import ADDRESS, DEFAULT_SKU, FakeClient, Lamp, default_lamp
from tests.pytest_lock import acquire_checkout_lock

_CHECKOUT_LOCK_KEY = "govee_checkout_lock"
QUICK_READ = 0.01  # seconds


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


@pytest.fixture
def lamp(hass, enable_bluetooth, request):
    """A fake lamp in range of HA's Bluetooth, an H617A unless parametrised with what it `Speaks`; every BLE
    connection reaches it."""
    speaks = getattr(request, "param", None) or default_lamp()
    info = BluetoothServiceInfo(speaks.name, ADDRESS, -60, speaks.advertised, {}, [], "local")
    inject_bluetooth_service_info(hass, info)
    lamp = Lamp(speaks)
    FakeClient.lamp = lamp
    with patch("custom_components.ha_govee_led_ble.runtime.ble_connection.BleakClientWithServiceCache", FakeClient):
        yield lamp


@pytest.fixture
def quick_reads():
    """An unanswered query is asked many times before the link ends; a short read wait keeps such tests quick."""
    model = MODELS[DEFAULT_SKU]
    with patch.dict(MODELS, {model.sku: replace(model, pacing=replace(model.pacing, read=QUICK_READ))}):
        yield


def govee_entry(**kwargs) -> MockConfigEntry:
    """An entry for the default lamp as the config flow writes it, with any field overridden."""
    fields = {
        "domain": DOMAIN,
        "version": CONFIG_ENTRY_VERSION,
        "unique_id": ADDRESS,
        "title": f"Govee {DEFAULT_SKU}",
    }
    return MockConfigEntry(
        **fields | {"data": {"model": DEFAULT_SKU}, "options": {"register_effect_studio": True}} | kwargs
    )


@pytest.fixture
async def setup_entry(hass, lamp):
    """Add and set up config entries exactly as given; every loaded entry is unloaded afterwards."""
    entries: list[MockConfigEntry] = []

    async def setup(entry: MockConfigEntry | None = None, **kwargs) -> MockConfigEntry:
        if entry is None:
            entry = govee_entry(**kwargs)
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
