"""Shared base entity: availability, device info and command error translation."""

from bleak.exc import BleakError
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GoveeCoordinator
from .runtime.commands import RejectedError
from .runtime.intents import Intent


class GoveeEntity(CoordinatorEntity[GoveeCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        model = coordinator.model
        identity = coordinator.device.identity
        # No `connections`: the address is private and would merge this device with other integrations'.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.address)},
            name=f"Govee {model.sku}",
            manufacturer="Govee",
            model=f"{model.sku} (Experimental)" if model.experimental else model.sku,
            model_id=model.sku,
            sw_version=identity.fw,
            hw_version=identity.hw,
        )

    @property
    def addr(self) -> str:
        return self.coordinator.address.replace(":", "").lower()

    @property
    def available(self) -> bool:
        return self.coordinator.available and super().available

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
