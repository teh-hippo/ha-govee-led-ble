"""Home Assistant entity action for saved custom effects."""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import replace
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.ha_govee_led_ble.const import DOMAIN, get_profile
from custom_components.ha_govee_led_ble.control_arbiter import ControlIntent
from custom_components.ha_govee_led_ble.effect_backend import EffectBackend
from custom_components.ha_govee_led_ble.effect_catalogue import WORKSHOP_PROTOCOL_FIXTURES
from custom_components.ha_govee_led_ble.effect_domain import LibraryItem, StaticRgbComposition, TypedSingleDiyEffect
from custom_components.ha_govee_led_ble.effect_services import (
    APPLY_CUSTOM_EFFECT_SCHEMA,
    ATTR_DIY_CODE,
    SERVICE_APPLY_CUSTOM_EFFECT,
    async_register_effect_services,
)
from custom_components.ha_govee_led_ble.effect_storage import LibrarySnapshot
from custom_components.ha_govee_led_ble.h6102_capabilities import resolve_h6102_capabilities
from custom_components.ha_govee_led_ble.light import GoveeBLELight


def test_service_registration_uses_home_assistant_entity_targeting(
    hass: HomeAssistant,
) -> None:
    with patch("custom_components.ha_govee_led_ble.effect_services.register_device_light_service") as register:
        async_register_effect_services(hass)

    register.assert_called_once()
    assert register.call_args.args[:3] == (
        hass,
        DOMAIN,
        SERVICE_APPLY_CUSTOM_EFFECT,
    )
    assert register.call_args.kwargs["entity_domain"] is Platform.LIGHT
    assert register.call_args.kwargs["func"] == "async_apply_custom_effect"
    assert register.call_args.kwargs["supports_response"] is SupportsResponse.OPTIONAL
    assert vol.Schema(APPLY_CUSTOM_EFFECT_SCHEMA)({ATTR_DIY_CODE: 0x1234}) == {ATTR_DIY_CODE: 0x1234}


@pytest.mark.parametrize("reference", ["name", "id"])
@pytest.mark.parametrize("static", [False, True])
async def test_entity_action_applies_saved_effect_and_returns_deployment(
    mock_coordinator,
    reference: str,
    static: bool,
) -> None:
    mock_coordinator.model = "H617A" if static else "H6179"
    mock_coordinator.profile = get_profile(mock_coordinator.model)
    mock_coordinator.effect_categories = frozenset({"effects"})
    if static:
        mock_coordinator.profile = replace(mock_coordinator.profile, supports_custom_effects=False)
        mock_coordinator.async_admit_effect_selection = AsyncMock(
            side_effect=AssertionError("Static RGB is not an effect")
        )
    item = LibraryItem.new(
        "Paint",
        StaticRgbComposition(((255, 0, 0),) * mock_coordinator.profile.segment_count)
        if static
        else TypedSingleDiyEffect("H6179", 0, 0, 50, ((255, 0, 0),)),
    )
    deployment = SimpleNamespace(
        to_public_dict=MagicMock(
            return_value={
                "operation_id": "11111111-1111-1111-1111-111111111111",
                "phase": "confirmed",
            }
        )
    )
    application = SimpleNamespace(
        library_snapshot=MagicMock(return_value=LibrarySnapshot((item,))),
        get_saved_effect=MagicMock(return_value=item),
    )

    @asynccontextmanager
    async def saved_effect_for_apply(*_args, **_kwargs):
        yield item

    application.saved_effect_for_apply = saved_effect_for_apply
    apply_saved = AsyncMock(return_value=deployment)
    preview = SimpleNamespace(async_supersede_device=AsyncMock())
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=application,
            engine=SimpleNamespace(async_apply_saved=apply_saved),
            preview=preview,
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )

    from custom_components.ha_govee_led_ble.effect_diy_destination import (
        async_prepare_diy_destination_consent as prepare_consent,
    )

    async def require_owned_preparation(*args, **kwargs):
        assert mock_coordinator._control_arbiter.current_task_intent is ControlIntent.USER
        return await prepare_consent(*args, **kwargs)

    with patch(
        "custom_components.ha_govee_led_ble.effect_diy_destination.async_prepare_diy_destination_consent",
        side_effect=require_owned_preparation,
    ) as prepare:
        response = await entity.async_apply_custom_effect(
            effect=item.name if reference == "name" else None,
            effect_id=str(item.id) if reference == "id" else None,
            diy_destination=None if static else 0x1234,
            overwrite_confirmed=not static,
        )

    assert response["phase"] == "confirmed"
    preview.async_supersede_device.assert_awaited_once_with(
        "entry-a",
        reason="home_assistant_control",
    )
    apply_saved.assert_awaited_once()
    assert apply_saved.await_args is not None
    assert apply_saved.await_args.kwargs["operation_id"] is not None
    assert apply_saved.await_args.kwargs.get("diy_code") == (None if static else 0x1234)
    if not static:
        assert apply_saved.await_args.kwargs["destination_consent"].destination == 0x1234
        prepare.assert_awaited_once()
    else:
        prepare.assert_not_awaited()


async def test_entity_action_logs_failure_origin_without_private_text(mock_coordinator, caplog) -> None:
    mock_coordinator.effect_categories = frozenset({"effects"})
    mock_coordinator.profile = replace(mock_coordinator.profile, supports_custom_effects=False)
    item = LibraryItem.new("Paint", StaticRgbComposition(((255, 0, 0),) * mock_coordinator.profile.segment_count))

    @asynccontextmanager
    async def saved_effect_for_apply(*_args, **_kwargs):
        yield item

    application = SimpleNamespace(
        library_snapshot=MagicMock(return_value=LibrarySnapshot((item,))),
        get_saved_effect=MagicMock(return_value=item),
        saved_effect_for_apply=saved_effect_for_apply,
    )
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=application,
            engine=SimpleNamespace(async_apply_saved=AsyncMock(side_effect=ValueError("private arbitrary error text"))),
            preview=SimpleNamespace(async_supersede_device=AsyncMock()),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    entity = GoveeBLELight(mock_coordinator, config_entry_id="entry-a", effect_backend=backend)
    caplog.clear()

    with pytest.raises(HomeAssistantError) as error:
        await entity.async_apply_custom_effect(effect=item.name)

    assert error.value.translation_key == "effect_apply_failed"
    assert f"Saved effect apply failed model={mock_coordinator.model} failure=ValueError at light.py:" in caplog.text
    assert "private arbitrary error text" not in caplog.text and mock_coordinator.address not in caplog.text


@pytest.mark.parametrize(
    ("effect", "effect_id"),
    [(None, None), ("Paint", "11111111-1111-1111-1111-111111111111")],
)
async def test_entity_action_requires_one_effect_reference(
    mock_coordinator,
    effect: str | None,
    effect_id: str | None,
) -> None:
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot(())),
            ),
            preview=SimpleNamespace(async_supersede_device=AsyncMock()),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )

    with pytest.raises(ServiceValidationError) as error:
        await entity.async_apply_custom_effect(
            effect=effect,
            effect_id=effect_id,
        )

    assert error.value.translation_key == "invalid_custom_effect"


@pytest.mark.parametrize("reference", ["name", "id"])
async def test_h6102_custom_effect_action_fails_before_preview_or_deployment(
    mock_coordinator,
    reference,
) -> None:
    resolution = resolve_h6102_capabilities("1.03.01", "configured")
    mock_coordinator.model = "H6102"
    mock_coordinator.profile = resolution.profile
    item = LibraryItem.new(
        "Saved H6102 Workshop",
        replace(WORKSHOP_PROTOCOL_FIXTURES[0].content("H617A"), model="H6102"),
    )
    application = SimpleNamespace(
        library_snapshot=MagicMock(return_value=LibrarySnapshot((item,))),
        get_saved_effect=MagicMock(return_value=item),
    )
    apply_saved = AsyncMock()
    preview = SimpleNamespace(async_supersede_device=AsyncMock())
    diagnostics = SimpleNamespace(record=MagicMock())
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=application,
            engine=SimpleNamespace(async_apply_saved=apply_saved),
            preview=preview,
            diagnostics=diagnostics,
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )

    with pytest.raises(ServiceValidationError) as error:
        await entity.async_apply_custom_effect(
            effect=item.name if reference == "name" else None,
            effect_id=str(item.id) if reference == "id" else None,
        )

    assert error.value.translation_key == "unsupported_model"
    assert error.value.translation_placeholders == {
        "service": "apply_custom_effect",
        "model": "H6102",
    }
    application.get_saved_effect.assert_not_called()
    preview.async_supersede_device.assert_not_awaited()
    apply_saved.assert_not_awaited()
    diagnostics.record.assert_not_called()
    mock_coordinator.send_command.assert_not_awaited()
