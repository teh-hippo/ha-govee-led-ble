import json
import logging
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from bleak import BleakError
from homeassistant import config_entries
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import (
    BLE_DISCOVERABLE_MODELS,
    CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
    CONF_CONNECTION_MODE,
    CONF_EFFECT_CATEGORIES,
    CONF_H6102_APP_FIRMWARE,
    CONF_H6102_APP_HARDWARE,
    CONF_MODEL,
    CONF_PREFIX_EFFECT_NAMES,
    CONF_REGISTER_EFFECT_STUDIO,
    CONF_SHOW_EXPERIMENTAL_FEEDBACK,
    CONNECTION_MODE_HOLD,
    CONNECTION_MODE_RELEASE,
    DOMAIN,
    MODEL_PROFILES,
    SupportQuality,
    model_from_ble_name,
)

M = "custom_components.ha_govee_led_ble.config_flow"
SVC = BluetoothServiceInfo("ihoment_H617A_ABCD", "AA:BB:CC:DD:EE:FF", -60, {}, {}, [], "local")
SVC_LOWER = BluetoothServiceInfo("ihoment_H617A_ABCD", "aa:bb:cc:dd:ee:ff", -60, {}, {}, [], "local")
SVC_H617E = BluetoothServiceInfo("Govee_H617E_ABCD", "22:33:44:55:66:77", -60, {}, {}, [], "local")
SVC_H6076 = BluetoothServiceInfo("Govee_H6076_ABCD", "33:44:55:66:77:88", -60, {}, {}, [], "local")
SVC_H6102 = BluetoothServiceInfo("Govee_H6102_ABCD", "44:55:66:77:88:99", -60, {}, {}, [], "local")
SVC_H6179 = BluetoothServiceInfo("Govee_H6179_ABCD", "55:66:77:88:99:AA", -60, {}, {}, [], "local")
SVC_UNSUPPORTED = BluetoothServiceInfo("SomeOtherDevice", "11:22:33:44:55:66", -60, {}, {}, [], "local")


@pytest.fixture(autouse=True)
def bluetooth_components(hass, mock_bluetooth, request):
    if "enable_bluetooth" not in request.fixturenames:
        hass.config.components |= {"bluetooth", "bluetooth_adapters"}


@pytest.fixture(autouse=True)
def mock_manual_validation():
    with patch(f"{M}.async_validate_ble_connection", new_callable=AsyncMock) as validation:
        yield validation


@pytest.fixture(autouse=True)
def mock_bluetooth_lookup(request):
    if "enable_bluetooth" in request.fixturenames:
        yield
        return
    with patch(f"{M}.bluetooth.async_last_service_info", return_value=None):
        yield


async def _init(hass, source, data=None):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": source}, data=data)
    return await _finish_studio_setup(hass, result)


async def _confirm(hass, result):
    confirmed = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    return await _finish_studio_setup(hass, confirmed)


async def _finish_studio_setup(hass, result):
    if result.get("step_id") == "effect_studio":
        return await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_REGISTER_EFFECT_STUDIO: True})
    return result


@pytest.mark.parametrize(
    ("source", "data"),
    [
        (config_entries.SOURCE_BLUETOOTH, SVC),
        (config_entries.SOURCE_USER, {CONF_ADDRESS: SVC.address, CONF_MODEL: "H7025"}),
        (config_entries.SOURCE_USER, {CONF_ADDRESS: SVC_H6102.address, CONF_MODEL: "H6102"}),
    ],
)
async def test_new_devices_can_opt_out_of_studio_registration(hass: HomeAssistant, source, data):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": source}, data=data)
    while result.get("step_id") in {"bluetooth_confirm", "experimental", "configured_identity"}:
        assert not result.get("errors")
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["step_id"] == "effect_studio"
    schema = result["data_schema"]
    assert schema is not None
    assert schema({}) == {CONF_REGISTER_EFFECT_STUDIO: True}
    assert not hass.config_entries.async_entries(DOMAIN)
    created = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_REGISTER_EFFECT_STUDIO: False})
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert created["result"].options == {CONF_REGISTER_EFFECT_STUDIO: False}
    assert CONF_REGISTER_EFFECT_STUDIO not in created["data"]


async def test_studio_registration_step_rechecks_duplicate_entry(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_ADDRESS: SVC.address, CONF_MODEL: "H617A"},
    )
    assert result["step_id"] == "effect_studio"
    MockConfigEntry(domain=DOMAIN, unique_id=SVC.address).add_to_hass(hass)
    duplicate = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_REGISTER_EFFECT_STUDIO: False})
    assert duplicate["type"] is FlowResultType.ABORT
    assert duplicate["reason"] == "already_configured"


async def test_bluetooth_discovery(hass: HomeAssistant, mock_manual_validation):
    r = await _init(hass, config_entries.SOURCE_BLUETOOTH, SVC)
    assert r["type"] == FlowResultType.FORM and r["step_id"] == "bluetooth_confirm"
    assert r["description_placeholders"] == {"model": "H617A"}
    r2 = await _confirm(hass, r)
    assert r2["type"] == FlowResultType.CREATE_ENTRY and r2["title"] == "Govee H617A"
    assert r2["data"][CONF_MODEL] == "H617A"
    mock_manual_validation.assert_not_awaited()


async def test_bluetooth_discovery_h6076(hass: HomeAssistant, mock_manual_validation):
    result = await _init(hass, config_entries.SOURCE_BLUETOOTH, SVC_H6076)
    assert result["type"] is FlowResultType.FORM
    created = await _confirm(hass, result)
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert created["data"] == {CONF_MODEL: "H6076"}
    mock_manual_validation.assert_not_awaited()


async def test_bluetooth_discovery_h6179(hass: HomeAssistant, mock_manual_validation):
    result = await _init(hass, config_entries.SOURCE_BLUETOOTH, SVC_H6179)
    assert result["type"] is FlowResultType.FORM
    notice = await _confirm(hass, result)
    assert notice["type"] is FlowResultType.FORM and notice["step_id"] == "experimental"
    assert notice["description_placeholders"] == {
        "feedback_url": "https://github.com/teh-hippo/ha-govee-led-ble/issues/448",
    }
    assert not hass.config_entries.async_entries(DOMAIN)
    created = await _confirm(hass, notice)
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert created["data"] == {CONF_MODEL: "H6179"}
    mock_manual_validation.assert_not_awaited()


async def test_bluetooth_discovery_unsupported_aborts(hass: HomeAssistant):
    r = await _init(hass, config_entries.SOURCE_BLUETOOTH, SVC_UNSUPPORTED)
    assert r["type"] == FlowResultType.ABORT and r["reason"] == "not_supported"
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    ("name", "expected_model"),
    [
        ("Govee_H1A43_ABCD", "H1A43"),
        ("Govee_H6099_ABCD", "H6099"),
        ("Govee_H6097_ABCD", "H6097"),
        ("GVH6097_ABCD", "H6097"),
        ("Govee_H60A1_ABCD", "H60A1"),
        ("GVH60A6_ABCD", "H60A6"),
        ("Govee_H6102_ABCD", "H6102"),
        ("ihoment_H6117_ABCD", "H6117"),
        ("Govee_H7025_ABCD", "H7025"),
        ("Govee_H8604_ABCD", "H8604"),
    ],
)
async def test_bluetooth_discovery_newly_discoverable_models(
    hass: HomeAssistant,
    mock_manual_validation,
    name: str,
    expected_model: str,
):
    service_info = BluetoothServiceInfo(name, "44:55:66:77:88:99", -60, {}, {}, [], "local")
    result = await _init(hass, config_entries.SOURCE_BLUETOOTH, service_info)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "bluetooth_confirm"
    assert result["description_placeholders"] == {"model": expected_model}
    created = await _confirm(hass, result)
    if identity_policy := MODEL_PROFILES[expected_model].configured_identity:
        assert created["type"] is FlowResultType.FORM and created["step_id"] == identity_policy.step_id
        created = await _confirm(hass, created)
    if MODEL_PROFILES[expected_model].support_quality is SupportQuality.EXPERIMENTAL:
        assert created["type"] is FlowResultType.FORM and created["step_id"] == "experimental"
        created = await _confirm(hass, created)
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert created["title"] == f"Govee {expected_model}"
    assert created["data"] == {CONF_MODEL: expected_model}
    mock_manual_validation.assert_not_awaited()


def test_bluetooth_manifest_covers_discoverable_models() -> None:
    manifest_path = Path(__file__).parents[1] / "custom_components/ha_govee_led_ble/manifest.json"
    patterns = {entry["local_name"] for entry in json.loads(manifest_path.read_text())["bluetooth"]}

    assert BLE_DISCOVERABLE_MODELS == frozenset(MODEL_PROFILES)
    expected = {
        *(
            f"{prefix}_{model}*"
            for prefix in ("ihoment", "Govee", "Minger", "GBK", "GVH")
            for model in BLE_DISCOVERABLE_MODELS
        ),
        *(f"GV{model}*" for model in BLE_DISCOVERABLE_MODELS),
        *(f"GV{model[1:]}*" for model in BLE_DISCOVERABLE_MODELS),
        *(f"{model}_*" for model in BLE_DISCOVERABLE_MODELS),
    }
    assert patterns == expected


async def test_bluetooth_discovery_normalizes_unique_id(hass: HomeAssistant):
    r = await _init(hass, config_entries.SOURCE_BLUETOOTH, SVC_LOWER)
    await _confirm(hass, r)
    assert hass.config_entries.async_entries(DOMAIN)[0].unique_id == "AA:BB:CC:DD:EE:FF"


async def test_bluetooth_discovery_abort_duplicate(hass: HomeAssistant):
    r = await _init(hass, config_entries.SOURCE_BLUETOOTH, SVC)
    await _confirm(hass, r)
    r2 = await _init(hass, config_entries.SOURCE_BLUETOOTH, SVC)
    assert r2["type"] == FlowResultType.ABORT and r2["reason"] == "already_configured"


async def test_bluetooth_discovery_abort_duplicate_with_user_entry(hass: HomeAssistant):
    await _init(hass, config_entries.SOURCE_USER, {CONF_ADDRESS: "AA:BB:CC:DD:EE:FF", CONF_MODEL: "H617A"})
    r = await _init(hass, config_entries.SOURCE_BLUETOOTH, SVC_LOWER)
    assert r["type"] == FlowResultType.ABORT and r["reason"] == "already_configured"


async def test_user_step_outranks_matching_discovery_in_progress(hass: HomeAssistant):
    discovery = await _init(hass, config_entries.SOURCE_BLUETOOTH, SVC)
    assert discovery["type"] == FlowResultType.FORM

    with patch(f"{M}.bluetooth.async_last_service_info", return_value=SVC):
        manual = await _init(
            hass,
            config_entries.SOURCE_USER,
            {CONF_ADDRESS: SVC.address, CONF_MODEL: "H617A"},
        )

    assert manual["type"] == FlowResultType.CREATE_ENTRY
    assert manual["data"] == {CONF_MODEL: "H617A"}
    assert not hass.config_entries.flow.async_progress()
    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    assert entries[0].unique_id == SVC.address


async def test_user_step_aborts_when_address_is_already_configured(hass: HomeAssistant, mock_manual_validation):
    MockConfigEntry(domain=DOMAIN, unique_id=SVC.address).add_to_hass(hass)

    result = await _init(
        hass,
        config_entries.SOURCE_USER,
        {CONF_ADDRESS: SVC.address, CONF_MODEL: "H617A"},
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    mock_manual_validation.assert_not_awaited()


async def test_user_step_rechecks_duplicate_after_connection_validation(hass: HomeAssistant, mock_manual_validation):
    async def add_entry_during_validation(_hass: HomeAssistant, _address: str) -> None:
        MockConfigEntry(domain=DOMAIN, unique_id=SVC.address).add_to_hass(hass)

    mock_manual_validation.side_effect = add_entry_during_validation
    result = await _init(
        hass,
        config_entries.SOURCE_USER,
        {CONF_ADDRESS: SVC.address, CONF_MODEL: "H617A"},
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_bluetooth_discovery_exposes_no_pii(hass: HomeAssistant):
    r = await _init(hass, config_entries.SOURCE_BLUETOOTH, SVC)
    context = hass.config_entries.flow.async_progress()[0]["context"]
    assert r["description_placeholders"] == {"model": "H617A"}
    assert context["title_placeholders"] == {"name": "H617A"}
    r2 = await _confirm(hass, r)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert r2["title"] == entry.title == "Govee H617A" and entry.data == {CONF_MODEL: "H617A"}
    for surface in (r["description_placeholders"], context["title_placeholders"], entry.title, entry.data):
        blob = str(surface)
        assert SVC.address not in blob and "ABCD" not in blob


async def test_user_step_shows_form(hass: HomeAssistant):
    r = await _init(hass, config_entries.SOURCE_USER)
    assert r["type"] == FlowResultType.FORM and r["step_id"] == "user"


@pytest.mark.parametrize("model", ["H617A", "H7025"])
async def test_user_step_creates_entry(hass: HomeAssistant, mock_manual_validation, model):
    r = await _init(hass, config_entries.SOURCE_USER, {CONF_ADDRESS: "AA:BB:CC:DD:EE:FF", CONF_MODEL: model})
    if MODEL_PROFILES[model].support_quality is SupportQuality.EXPERIMENTAL:
        assert r["type"] is FlowResultType.FORM and r["step_id"] == "experimental"
        assert not hass.config_entries.async_entries(DOMAIN)
        r = await _confirm(hass, r)
    assert r["type"] == FlowResultType.CREATE_ENTRY and r["data"][CONF_MODEL] == model
    mock_manual_validation.assert_awaited_once_with(hass, "AA:BB:CC:DD:EE:FF")


async def test_experimental_confirmation_rechecks_duplicate_entry(hass: HomeAssistant):
    notice = await _init(hass, config_entries.SOURCE_USER, {CONF_ADDRESS: "AA:BB:CC:DD:EE:FF", CONF_MODEL: "H705A"})
    assert notice["step_id"] == "experimental"
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_MODEL: "H705A"}, unique_id="AA:BB:CC:DD:EE:FF")
    entry.add_to_hass(hass)
    result = await _confirm(hass, notice)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"


async def test_user_step_creates_manual_h6102_entry_without_promoting_discovery(
    hass: HomeAssistant,
    mock_manual_validation,
):
    with patch(f"{M}.bluetooth.async_last_service_info", return_value=SVC_H6102):
        firmware = await _init(
            hass,
            config_entries.SOURCE_USER,
            {CONF_ADDRESS: SVC_H6102.address, CONF_MODEL: "H6102"},
        )

    assert firmware["type"] is FlowResultType.FORM
    assert firmware["step_id"] == "configured_identity"
    result = await hass.config_entries.flow.async_configure(firmware["flow_id"], {})
    result = await _finish_studio_setup(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_MODEL: "H6102"}
    mock_manual_validation.assert_awaited_once_with(hass, SVC_H6102.address)


async def test_user_step_stores_valid_h6102_firmware(hass: HomeAssistant):
    firmware = await _init(
        hass,
        config_entries.SOURCE_USER,
        {CONF_ADDRESS: SVC_H6102.address, CONF_MODEL: "H6102"},
    )

    result = await hass.config_entries.flow.async_configure(
        firmware["flow_id"],
        {CONF_H6102_APP_FIRMWARE: "1.03.01", CONF_H6102_APP_HARDWARE: "1.00.03"},
    )
    result = await _finish_studio_setup(hass, result)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_MODEL: "H6102",
        CONF_H6102_APP_FIRMWARE: "1.03.01",
        CONF_H6102_APP_HARDWARE: "1.00.03",
    }


async def test_h6102_firmware_step_rechecks_duplicate(hass: HomeAssistant):
    firmware = await _init(
        hass,
        config_entries.SOURCE_USER,
        {CONF_ADDRESS: SVC_H6102.address, CONF_MODEL: "H6102"},
    )
    MockConfigEntry(domain=DOMAIN, unique_id=SVC_H6102.address).add_to_hass(hass)

    result = await hass.config_entries.flow.async_configure(firmware["flow_id"], {})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("field", "error"),
    [(CONF_H6102_APP_FIRMWARE, "invalid_firmware"), (CONF_H6102_APP_HARDWARE, "invalid_hardware")],
)
@pytest.mark.parametrize("firmware", ["1..3", "1. 3", "+1.03.01", "version 1.03.01", "3.2.2", "1.3"])
async def test_user_step_rejects_invalid_h6102_firmware(hass: HomeAssistant, firmware: str, field: str, error: str):
    result = await _init(
        hass,
        config_entries.SOURCE_USER,
        {CONF_ADDRESS: SVC_H6102.address, CONF_MODEL: "H6102"},
    )

    invalid = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {field: firmware},
    )

    assert invalid["type"] is FlowResultType.FORM
    assert invalid["step_id"] == "configured_identity"
    assert invalid["errors"] == {field: error}
    assert not hass.config_entries.async_entries(DOMAIN)

    cleared = await hass.config_entries.flow.async_configure(invalid["flow_id"], {})
    cleared = await _finish_studio_setup(hass, cleared)

    assert cleared["type"] is FlowResultType.CREATE_ENTRY
    assert cleared["data"] == {CONF_MODEL: "H6102"}


async def test_user_step_rejects_positive_model_mismatch(hass: HomeAssistant, mock_manual_validation, enable_bluetooth):
    inject_bluetooth_service_info(hass, SVC)
    r = await _init(
        hass,
        config_entries.SOURCE_USER,
        {CONF_ADDRESS: SVC.address, CONF_MODEL: "H6199"},
    )
    assert r["type"] == FlowResultType.FORM
    assert r["errors"] == {"base": "model_mismatch"}
    assert not hass.config_entries.async_entries(DOMAIN)
    mock_manual_validation.assert_not_awaited()


async def test_user_step_validates_when_advertised_name_is_unknown(hass: HomeAssistant, mock_manual_validation):
    service_info = BluetoothServiceInfo("Unknown_Device", "AA:BB:CC:DD:EE:FF", -60, {}, {}, [], "local")
    with patch(f"{M}.bluetooth.async_last_service_info", return_value=service_info):
        r = await _init(
            hass,
            config_entries.SOURCE_USER,
            {CONF_ADDRESS: service_info.address, CONF_MODEL: "H617A"},
        )
    assert r["type"] == FlowResultType.CREATE_ENTRY
    mock_manual_validation.assert_awaited_once_with(hass, service_info.address)


async def test_user_step_surfaces_connection_failure(hass: HomeAssistant, mock_manual_validation):
    mock_manual_validation.side_effect = BleakError("unreachable")
    r = await _init(
        hass,
        config_entries.SOURCE_USER,
        {CONF_ADDRESS: "AA:BB:CC:DD:EE:FF", CONF_MODEL: "H617A"},
    )
    assert r["type"] == FlowResultType.FORM
    assert r["errors"] == {"base": "cannot_connect"}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_user_step_logs_and_surfaces_unexpected_validation_failure(
    hass: HomeAssistant, mock_manual_validation, caplog
):
    mock_manual_validation.side_effect = RuntimeError("unexpected")
    with caplog.at_level(logging.ERROR):
        r = await _init(
            hass,
            config_entries.SOURCE_USER,
            {CONF_ADDRESS: "AA:BB:CC:DD:EE:FF", CONF_MODEL: "H617A"},
        )
    assert r["type"] == FlowResultType.FORM
    assert r["errors"] == {"base": "unknown"}
    assert not hass.config_entries.async_entries(DOMAIN)
    assert "Unexpected error validating a Govee BLE device" in caplog.text


@pytest.mark.parametrize("address", ["aa-bb-cc-dd-ee-ff", "aabbccddeeff"])
async def test_user_step_normalizes_common_manual_address_formats(hass: HomeAssistant, address):
    r = await _init(hass, config_entries.SOURCE_USER, {CONF_ADDRESS: address, CONF_MODEL: "H617A"})
    assert r["type"] == FlowResultType.CREATE_ENTRY
    assert hass.config_entries.async_entries(DOMAIN)[0].unique_id == "AA:BB:CC:DD:EE:FF"


@pytest.mark.parametrize("address", ["", "AA:BB:CC", "GG:BB:CC:DD:EE:FF", "not-an-address"])
async def test_user_step_rejects_invalid_manual_address(hass: HomeAssistant, address):
    r = await _init(hass, config_entries.SOURCE_USER, {CONF_ADDRESS: address, CONF_MODEL: "H617A"})
    assert r["type"] == FlowResultType.FORM
    assert r["step_id"] == "user"
    assert r["errors"] == {CONF_ADDRESS: "invalid_address"}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_user_step_requires_explicit_model(hass: HomeAssistant):
    r = await _init(hass, config_entries.SOURCE_USER)
    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_ADDRESS: "11:22:33:44:55:66"})
    assert not hass.config_entries.async_entries(DOMAIN)


_EM = [("SomeOtherDevice", None), ("Govee_H9999_ABCD", None), ("", None), ("ihoment_H617A_ABCD", "H617A")]
_EM += [("Govee_H617A_ABCD", "H617A"), ("GBK_H617A_ABCD", "H617A"), ("GVH_H617A_ABCD", "H617A")]
_EM += [
    ("ihoment_H619A_ABCD", "H619A"),
    ("Govee_H619A_ABCD", "H619A"),
    ("Minger_H619A_ABCD", "H619A"),
    ("GBK_H619A_ABCD", "H619A"),
    ("GVH_H619A_ABCD", "H619A"),
    ("GVH619A_ABCD", "H619A"),
    ("GVH619AABCD", "H619A"),
    ("GV619A_ABCD", "H619A"),
    ("GV619AABCD", "H619A"),
    ("H619A_ABCD", "H619A"),
    ("H619A", None),
    ("ihoment_H617C_ABCD", "H617C"),
    ("Govee_H617C_ABCD", "H617C"),
    ("Govee_H6022_ABCD", "H6022"),
    ("GBK_H617C_ABCD", "H617C"),
    ("GVH_H617C_ABCD", "H617C"),
    ("ihoment_H617E_ABCD", "H617E"),
    ("Govee_H617E_ABCD", "H617E"),
    ("GBK_H617E_ABCD", "H617E"),
    ("GVH_H617E_ABCD", "H617E"),
    ("ihoment_H601C_ABCD", "H601C"),
    ("Govee_H601C_ABCD", "H601C"),
    ("GVH_H601C_ABCD", "H601C"),
    ("ihoment_H6125_ABCD", "H6125"),
    ("Govee_H6125_ABCD", "H6125"),
    ("Minger_H6125_311D", "H6125"),
    ("GBK_H6125_ABCD", "H6125"),
    ("GVH_H6125_ABCD", "H6125"),
    ("GVH6125_311D", "H6125"),
    ("GVH6125311D", "H6125"),
    ("GV6125_311D", "H6125"),
    ("GV6125311D", "H6125"),
    ("H6125_311D", "H6125"),
    ("H6125", None),
    ("ihoment_H6127_ABCD", "H6127"),
    ("Govee_H6127_ABCD", "H6127"),
    ("Minger_H6127_ABCD", "H6127"),
    ("GBK_H6127_ABCD", "H6127"),
    ("GVH_H6127_ABCD", "H6127"),
    ("GVH6127_ABCD", "H6127"),
    ("GVH6127ABCD", "H6127"),
    ("GV6127_ABCD", "H6127"),
    ("GV6127ABCD", "H6127"),
    ("H6127_ABCD", "H6127"),
    ("H6127", None),
    ("ihoment_H6159_ABCD", "H6159"),
    ("ihoment_H6182_ABCD", "H6182"),
    ("Govee_H6182_ABCD", "H6182"),
    ("Minger_H6182_ABCD", "H6182"),
    ("GBK_H6182_ABCD", "H6182"),
    ("GVH_H6182_ABCD", "H6182"),
    ("GVH6182_ABCD", "H6182"),
    ("GVH6182ABCD", "H6182"),
    ("GV6182_ABCD", "H6182"),
    ("GV6182ABCD", "H6182"),
    ("H6182_ABCD", "H6182"),
    ("Govee_H6159_ABCD", "H6159"),
    ("Minger_H6159_ABCD", "H6159"),
    ("GBK_H6159_ABCD", "H6159"),
    ("GVH_H6159_ABCD", "H6159"),
    ("GVH6159_ABCD", "H6159"),
    ("GVH6159ABCD", "H6159"),
    ("GV6159_ABCD", "H6159"),
    ("GV6159ABCD", "H6159"),
    ("H6159_ABCD", "H6159"),
    ("H6159", None),
    ("GVH617A0_ABCD", None),
    ("GV617A0_ABCD", None),
    ("H617A0_ABCD", None),
    ("ihoment_H617F_ABCD", "H617F"),
    ("Govee_H617F_ABCD", "H617F"),
    ("GBK_H617F_ABCD", "H617F"),
    ("GVH_H617F_ABCD", "H617F"),
    ("Govee_H617A0_ABCD", None),
    ("Govee_H617AX_ABCD", None),
    ("ihoment_H6076_ABCD", "H6076"),
    ("Govee_H6076_ABCD", "H6076"),
    ("GBK_H6076_ABCD", "H6076"),
    ("GVH_H6076_ABCD", "H6076"),
    ("Govee_H60760_ABCD", None),
    ("Govee_H6076X_ABCD", None),
    ("ihoment_H7020_ABCD", "H7020"),
    ("Govee_H7020_ABCD", "H7020"),
    ("GBK_H7020_ABCD", "H7020"),
    ("GVH_H7020_ABCD", "H7020"),
    ("Govee_H70200_ABCD", None),
    ("ihoment_H7029_ABCD", "H7029"),
    ("Govee_H7029_ABCD", "H7029"),
    ("Minger_H7029_ABCD", "H7029"),
    ("GBK_H7029_ABCD", "H7029"),
    ("GVH_H7029_ABCD", "H7029"),
    ("GVH7029_ABCD", "H7029"),
    ("GV7029_ABCD", "H7029"),
    ("H7029_ABCD", "H7029"),
    ("Govee_H70290_ABCD", None),
    ("ihoment_H1771_ABCD", "H1771"),
    ("ihoment_H60B0_ABCD", "H60B0"),
    ("Govee_H60B0_ABCD", "H60B0"),
    ("Minger_H60B0_ABCD", "H60B0"),
    ("GBK_H60B0_ABCD", "H60B0"),
    ("GVH_H60B0_ABCD", "H60B0"),
    ("GVH60B0_ABCD", "H60B0"),
    ("GV60B0_ABCD", "H60B0"),
    ("H60B0_ABCD", "H60B0"),
    ("Govee_H1771_ABCD", "H1771"),
    ("Minger_H1771_ABCD", "H1771"),
    ("GBK_H1771_ABCD", "H1771"),
    ("GVH_H1771_ABCD", "H1771"),
    ("GVH1771_ABCD", "H1771"),
    ("GV1771_ABCD", "H1771"),
    ("H1771_ABCD", "H1771"),
    ("ihoment_H6179_ABCD", "H6179"),
    ("ihoment_H6181_ABCD", "H6181"),
    ("Govee_H6181_ABCD", "H6181"),
    ("Minger_H6181_ABCD", "H6181"),
    ("GBK_H6181_ABCD", "H6181"),
    ("GVH_H6181_ABCD", "H6181"),
    ("GVH6181_ABCD", "H6181"),
    ("GV6181_ABCD", "H6181"),
    ("H6181_ABCD", "H6181"),
    ("Govee_H6179_ABCD", "H6179"),
    ("GBK_H6179_ABCD", "H6179"),
    ("GVH_H6179_ABCD", "H6179"),
    ("ihoment_H6199_ABCD", "H6199"),
    ("ihoment_H605C_ABCD", "H605C"),
    ("Govee_H605C_ABCD", "H605C"),
    ("Minger_H605C_ABCD", "H605C"),
    ("GBK_H605C_ABCD", "H605C"),
    ("GVH_H605C_ABCD", "H605C"),
    ("GVH605C_ABCD", "H605C"),
    ("GV605C_ABCD", "H605C"),
    ("H605C_ABCD", "H605C"),
    ("Govee_H605CX_ABCD", None),
    ("Govee_H6199_ABCD", "H6199"),
    ("GBK_H6199_ABCD", "H6199"),
    ("GVH_H6199_ABCD", "H6199"),
    ("Govee_H6099_ABCD", "H6099"),
    ("GVH6099_ABCD", "H6099"),
    ("Govee_H6097_ABCD", "H6097"),
    ("GVH6097_ABCD", "H6097"),
    ("Govee_H60970_ABCD", None),
    ("Govee_H6097X_ABCD", None),
    ("Govee_H60A1_ABCD", "H60A1"),
    ("GVH60A1_ABCD", "H60A1"),
    ("Govee_H60A6_ABCD", "H60A6"),
    ("GVH60A6_ABCD", "H60A6"),
    ("GVH60A6ABCD", "H60A6"),
    ("ihoment_H6102_ABCD", "H6102"),
    ("Govee_H6102_ABCD", "H6102"),
    ("Minger_H6102_ABCD", "H6102"),
    ("GBK_H6102_ABCD", "H6102"),
    ("GVH_H6102_ABCD", "H6102"),
    ("GVH6102_ABCD", "H6102"),
    ("H6102_ABCD", "H6102"),
    ("Govee_H7025_ABCD", "H7025"),
    ("GVH7025_ABCD", "H7025"),
]


def test_extract_model() -> None:
    failures = []
    for name, expected in _EM:
        actual = model_from_ble_name(name)
        if actual != expected:
            failures.append(f"{name!r}: expected {expected!r}, got {actual!r}")
    assert not failures, "\n".join(failures)


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("H617A", ["scenes", "effects", "multi_layered", "reactive", "advanced"]),
        ("H6199", ["video", "scenes", "effects", "reactive", "advanced"]),
    ],
)
async def test_options_flow_shows_supported_category_checkboxes(hass: HomeAssistant, model: str, expected: list[str]):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_MODEL: model}, unique_id="AA:BB:CC:DD:EE:FF")
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    schema = result["data_schema"]
    assert schema is not None
    assert [marker.schema for marker in schema.schema] == [
        CONF_CONNECTION_MODE,
        CONF_REGISTER_EFFECT_STUDIO,
        *expected,
        CONF_PREFIX_EFFECT_NAMES,
        CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
        *([CONF_SHOW_EXPERIMENTAL_FEEDBACK] if MODEL_PROFILES[model].confirmation_issue is not None else []),
    ]
    assert schema({}) == {
        CONF_CONNECTION_MODE: CONNECTION_MODE_RELEASE,
        CONF_REGISTER_EFFECT_STUDIO: True,
        **dict.fromkeys(expected, True),
        CONF_PREFIX_EFFECT_NAMES: False,
        CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: False,
        **({CONF_SHOW_EXPERIMENTAL_FEEDBACK: True} if MODEL_PROFILES[model].confirmation_issue is not None else {}),
    }


@pytest.mark.parametrize("option", [CONF_REGISTER_EFFECT_STUDIO, CONF_SHOW_EXPERIMENTAL_FEEDBACK])
async def test_options_flow_persists_panel_and_feedback_opt_out(hass: HomeAssistant, option):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_MODEL: "H6125"}, unique_id="AA:BB:CC:DD:EE:FF")
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    schema = result["data_schema"]
    assert schema is not None
    values = schema({})
    assert values[option] is True
    values[option] = False
    with patch.object(hass.config_entries, "async_reload", new_callable=AsyncMock):
        saved = await hass.config_entries.options.async_configure(result["flow_id"], values)
    assert saved["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[option] is False
    reopened = await hass.config_entries.options.async_init(entry.entry_id)
    reopened_schema = reopened["data_schema"]
    assert reopened_schema is not None
    assert reopened_schema({})[option] is False


async def test_options_flow_uses_stored_category_list_for_checkbox_defaults(hass: HomeAssistant):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODEL: "H6199"},
        options={CONF_EFFECT_CATEGORIES: ["scenes", "reactive"]},
        unique_id="AA:BB:CC:DD:EE:FF",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    schema = result["data_schema"]
    assert schema is not None
    assert schema({}) == {
        CONF_CONNECTION_MODE: CONNECTION_MODE_RELEASE,
        CONF_REGISTER_EFFECT_STUDIO: True,
        "scenes": True,
        "video": False,
        "effects": False,
        "reactive": True,
        "advanced": False,
        CONF_PREFIX_EFFECT_NAMES: False,
        CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: False,
    }


async def test_options_flow_aborts_for_unsupported_model(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_MODEL: "H9999"}, unique_id="AA:BB:CC:DD:EE:FF")
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_supported"


@pytest.mark.parametrize(
    ("data", "address"),
    [
        ({CONF_MODEL: "H60A1"}, "66:77:88:99:AA:01"),
        ({CONF_MODEL: "H60A6"}, "66:77:88:99:AA:06"),
        ({CONF_MODEL: "H6076"}, SVC_H6076.address),
        ({CONF_MODEL: "H6102"}, SVC_H6102.address),
        ({CONF_MODEL: "H6102", CONF_H6102_APP_FIRMWARE: "1.03.00"}, SVC_H6102.address),
        ({CONF_MODEL: "H6102", CONF_H6102_APP_FIRMWARE: "1.03.01"}, SVC_H6102.address),
    ],
)
async def test_options_flow_exposes_connection_mode_for_readable_models(
    hass: HomeAssistant,
    data: dict[str, str],
    address: str,
):
    entry = MockConfigEntry(domain=DOMAIN, data=data, unique_id=address)
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    schema = result["data_schema"]
    assert schema is not None
    fields = [marker.schema for marker in schema.schema]
    assert fields[0] == CONF_CONNECTION_MODE
    assert schema({})[CONF_CONNECTION_MODE] == CONNECTION_MODE_RELEASE
    if data[CONF_MODEL] in {"H60A1", "H60A6"}:
        assert {"scenes", "effects", "multi_layered"} <= set(fields)


async def test_options_flow_offers_hold_for_readable_h601c(hass: HomeAssistant, monkeypatch):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_MODEL: "H601C"}, unique_id=SVC_H6076.address)
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    schema = result["data_schema"]
    assert schema is not None
    fields = [marker.schema for marker in schema.schema]
    assert fields[0] == CONF_CONNECTION_MODE
    assert schema({})[CONF_CONNECTION_MODE] == CONNECTION_MODE_RELEASE
    with patch.object(hass.config_entries, "async_schedule_reload"):
        saved = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                CONF_REGISTER_EFFECT_STUDIO: True,
                "scenes": True,
                "effects": False,
                "multi_layered": True,
                CONF_PREFIX_EFFECT_NAMES: False,
                CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: False,
            },
        )
    assert saved["type"] is FlowResultType.CREATE_ENTRY
    assert saved["data"][CONF_CONNECTION_MODE] == CONNECTION_MODE_RELEASE

    monkeypatch.setitem(
        MODEL_PROFILES,
        "H601C",
        replace(
            MODEL_PROFILES["H601C"],
            supports_scenes=False,
            supports_custom_effects=False,
            supports_multi_layered_effects=False,
        ),
    )
    connection_only = await hass.config_entries.options.async_init(entry.entry_id)
    assert connection_only["type"] is FlowResultType.FORM
    connection_schema = connection_only["data_schema"]
    assert connection_schema is not None
    assert [marker.schema for marker in connection_schema.schema] == [CONF_CONNECTION_MODE]


async def test_reconfigure_h6076_preserves_entry_identity(hass: HomeAssistant):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Govee H617A",
        data={CONF_MODEL: "H617A"},
        options={CONF_EFFECT_CATEGORIES: ["scenes", "effects"]},
        unique_id=SVC_H6076.address,
    )
    entry.add_to_hass(hass)
    original_entry_id = entry.entry_id

    with (
        patch(f"{M}.bluetooth.async_last_service_info", return_value=SVC_H6076),
        patch.object(hass.config_entries, "async_schedule_reload") as reload_entry,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        updated = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MODEL: "H6076"})

    assert updated["type"] is FlowResultType.ABORT
    assert entry.entry_id == original_entry_id
    assert entry.unique_id == SVC_H6076.address
    assert entry.title == "Govee H6076"
    assert entry.data == {CONF_MODEL: "H6076"}
    assert entry.options == {}
    reload_entry.assert_called_once_with(entry.entry_id)


async def test_reconfigure_preserves_entry_identity_and_clears_effect_options(hass: HomeAssistant):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Govee H617A",
        data={CONF_MODEL: "H617A"},
        options={
            CONF_EFFECT_CATEGORIES: ["scenes", "effects"],
            CONF_PREFIX_EFFECT_NAMES: True,
            CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: True,
            CONF_REGISTER_EFFECT_STUDIO: False,
        },
        unique_id=SVC_H617E.address,
    )
    entry.add_to_hass(hass)
    original_entry_id = entry.entry_id

    with (
        patch(f"{M}.bluetooth.async_last_service_info", return_value=SVC_H617E),
        patch.object(hass.config_entries, "async_schedule_reload") as reload_entry,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        assert result["type"] is FlowResultType.FORM
        updated = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MODEL: "H617E"})

    assert updated["type"] is FlowResultType.ABORT
    assert updated["reason"] == "reconfigure_successful"
    assert entry.entry_id == original_entry_id
    assert entry.unique_id == SVC_H617E.address
    assert entry.title == "Govee H617E"
    assert entry.data == {CONF_MODEL: "H617E"}
    assert entry.options == {CONF_REGISTER_EFFECT_STUDIO: False}
    reload_entry.assert_called_once_with(entry.entry_id)


@pytest.mark.parametrize(
    ("initial_model", "initial", "submitted"),
    [
        pytest.param("H617A", {}, {CONF_H6102_APP_FIRMWARE: "1.03.01"}, id="set"),
        pytest.param(
            "H6102",
            {CONF_H6102_APP_FIRMWARE: "1.03.01"},
            {CONF_H6102_APP_FIRMWARE: "1.10.00", CONF_H6102_APP_HARDWARE: "1.00.03"},
            id="change",
        ),
        pytest.param(
            "H6102",
            {CONF_H6102_APP_FIRMWARE: "1.03.01", CONF_H6102_APP_HARDWARE: "1.00.03"},
            {CONF_H6102_APP_FIRMWARE: "", CONF_H6102_APP_HARDWARE: ""},
            id="clear",
        ),
    ],
)
async def test_reconfigure_h6102_firmware_preserves_identity(
    hass: HomeAssistant,
    initial_model: str,
    initial: dict[str, str],
    submitted: dict[str, str],
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=f"Govee {initial_model}",
        data={CONF_MODEL: initial_model, **initial},
        options={
            CONF_EFFECT_CATEGORIES: ["scenes", "effects"],
            CONF_PREFIX_EFFECT_NAMES: True,
            CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: True,
        },
        unique_id=SVC_H6102.address,
    )
    entry.add_to_hass(hass)
    entity = er.async_get(hass).async_get_or_create(
        "light",
        DOMAIN,
        f"{SVC_H6102.address.lower()}_light",
        config_entry=entry,
    )
    original_entry_id = entry.entry_id
    original_entity_id = entity.entity_id
    original_entity_unique_id = entity.unique_id

    with patch.object(hass.config_entries, "async_schedule_reload") as reload_entry:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        firmware = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MODEL: "H6102"})
        updated = await hass.config_entries.flow.async_configure(firmware["flow_id"], submitted)

    assert firmware["type"] is FlowResultType.FORM
    assert firmware["step_id"] == "configured_identity"
    assert updated["type"] is FlowResultType.ABORT
    assert updated["reason"] == "reconfigure_successful"
    assert entry.entry_id == original_entry_id
    assert entry.unique_id == SVC_H6102.address
    assert entry.title == "Govee H6102"
    assert entry.data == {CONF_MODEL: "H6102", **{key: value for key, value in submitted.items() if value}}
    assert entry.options == {}
    current_entity = er.async_get(hass).async_get(original_entity_id)
    assert current_entity is not None
    assert current_entity.unique_id == original_entity_unique_id
    reload_entry.assert_called_once_with(entry.entry_id)


async def test_reconfigure_non_h6102_removes_stale_firmware_context(hass: HomeAssistant):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Govee H6102",
        data={
            CONF_MODEL: "H6102",
            CONF_H6102_APP_FIRMWARE: "1.03.01",
        },
        unique_id=SVC_H6102.address,
    )
    entry.add_to_hass(hass)

    with patch.object(hass.config_entries, "async_schedule_reload") as reload_entry:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        updated = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MODEL: "H617A"})

    assert updated["type"] is FlowResultType.ABORT
    assert entry.data == {CONF_MODEL: "H617A"}
    reload_entry.assert_called_once_with(entry.entry_id)


async def test_options_flow_saves_ordered_studio_categories(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_MODEL: "H6199"}, unique_id="AA:BB:CC:DD:EE:FF")
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch.object(hass.config_entries, "async_reload", new_callable=AsyncMock):
        saved = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                CONF_CONNECTION_MODE: CONNECTION_MODE_RELEASE,
                CONF_REGISTER_EFFECT_STUDIO: True,
                "scenes": True,
                "video": False,
                "effects": False,
                "reactive": True,
                "advanced": False,
                CONF_PREFIX_EFFECT_NAMES: False,
                CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: True,
            },
        )
    assert saved["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_CONNECTION_MODE: CONNECTION_MODE_RELEASE,
        CONF_REGISTER_EFFECT_STUDIO: True,
        CONF_EFFECT_CATEGORIES: ["scenes", "reactive"],
        CONF_PREFIX_EFFECT_NAMES: False,
        CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: True,
    }


async def test_options_flow_persists_prefix_preference(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_MODEL: "H6199"}, unique_id="AA:BB:CC:DD:EE:FF")
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)

    with patch.object(hass.config_entries, "async_reload", new_callable=AsyncMock):
        saved = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD,
                CONF_REGISTER_EFFECT_STUDIO: True,
                "video": True,
                "scenes": True,
                "effects": False,
                "reactive": False,
                "advanced": False,
                CONF_PREFIX_EFFECT_NAMES: True,
                CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: False,
            },
        )

    assert saved["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD,
        CONF_REGISTER_EFFECT_STUDIO: True,
        CONF_EFFECT_CATEGORIES: ["video", "scenes"],
        CONF_PREFIX_EFFECT_NAMES: True,
        CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: False,
    }
