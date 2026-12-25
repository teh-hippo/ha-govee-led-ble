"""Shared base entity: availability, device info and command error translation."""

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .command_errors import command_error_key
from .const import DOMAIN, address_id
from .coordinator import GoveeCoordinator
from .runtime.commands import CompiledSubmission, DeviceCommandError
from .runtime.intents import Intent, SegmentBrightness, SegmentColour, SegmentColourTemp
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
            model=model.sku,
            model_id=model.sku,
            sw_version=identity.firmware,
            hw_version=identity.hardware,
        )

    @property
    def addr(self) -> str:
        return address_id(self.coordinator.address)

    @property
    def available(self) -> bool:
        return self.coordinator.available and super().available

    def _value(self, key: FieldKey) -> object:
        return self.coordinator.device.state.value(key)

    async def _submit_segments(self, *intents: Intent | None) -> None:
        """Bind part numbering across reconnects, but let installed lengths resolve live."""
        resolved = self.coordinator.resolved
        if resolved.status.kelvin_bars and not any(
            isinstance(step, SegmentColour | SegmentColourTemp) for step in intents
        ):
            for step in intents:
                if isinstance(step, SegmentBrightness) and any(
                    not set(step.segments).isdisjoint(bar) for bar, _ in self.coordinator.device.state.white_bars()
                ):
                    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="white_bar_brightness")
        submission = CompiledSubmission(resolved) if resolved.parts else None
        await self._submit(*intents, invalid="invalid_segments", submission=submission)

    async def _submit(
        self,
        *intents: Intent | None,
        invalid: str = "invalid_control_request",
        submission: CompiledSubmission | None = None,
        more: bool = False,
    ) -> None:
        """Send intents in order, once every one of them is built, so a refused one sends nothing; refused input and
        device failures become HA errors. `more` says the caller has further commands for the same action."""
        sent = [intent for intent in intents if intent is not None]
        try:
            if len(sent) > 1:
                for intent in sent:
                    self.coordinator.device.check(intent)
            for intent in sent:
                await self.coordinator.submit(intent, submission=submission, more=more or intent is not sent[-1])
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key=invalid) from err
        except DeviceCommandError as err:
            raise command_error(err) from err


def command_error(err: DeviceCommandError, fallback: str = "device_command_failed") -> HomeAssistantError:
    return HomeAssistantError(translation_domain=DOMAIN, translation_key=command_error_key(err, fallback))
