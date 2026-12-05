"""Shared base entity: availability, device info and command error translation."""

from bleak.exc import BleakError
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GoveeCoordinator
from .runtime.commands import RejectedError
from .runtime.intents import Intent
from .runtime.status import FieldKey


class GoveeEntity(CoordinatorEntity[GoveeCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        model = coordinator.model
        identity = coordinator.device.identity
        # The Bluetooth connection links the device into HA's Bluetooth views, as HA's BLE integrations do.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.address)},
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            name=f"Govee {model.sku}",
            manufacturer="Govee",
            model=f"{model.sku} (Experimental)" if coordinator.experimental else model.sku,
            model_id=model.sku,
            sw_version=identity.firmware,
            hw_version=identity.hardware,
        )

    @property
    def addr(self) -> str:
        return self.coordinator.address.replace(":", "").lower()

    @property
    def available(self) -> bool:
        return self.coordinator.available and super().available

    def _value(self, key: FieldKey) -> object:
        """The requested value until confirmed and observed since; a confirmed Kelvin keeps its intent."""
        state = self.coordinator.device.state
        if (item := state.fields.get(key)) is None:
            return None
        if item.requested is not None and (
            not item.confirmed
            or item.observed is None
            or item.stale
            or state.matches(key, item.requested, item.observed)
        ):
            return item.requested
        return item.observed

    async def _submit(self, *intents: Intent | None, invalid: str = "invalid_control_request") -> None:
        """Send intents in order; refused input and device failures become HA errors."""
        for intent in intents:
            if intent is None:
                continue
            try:
                await self.coordinator.submit(intent)
            except ValueError as err:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key=invalid) from err
            except (BleakError, TimeoutError, RejectedError) as err:
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="device_command_failed") from err
