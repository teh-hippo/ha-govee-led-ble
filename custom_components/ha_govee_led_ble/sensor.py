"""Diagnostic enum sensors."""

from collections.abc import Mapping

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.vocab import Control, Read, SensorSpec
from .runtime.status import CAMERA_UNKNOWN

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        GoveeDiagnosticSensor(coordinator, control, spec)
        for control, spec in coordinator.model.control_specs(SensorSpec)
    )


class GoveeDiagnosticSensor(GoveeEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, coordinator: GoveeCoordinator, control: Control, spec: SensorSpec) -> None:
        super().__init__(coordinator)
        self._control = control
        self._read, self._spec = spec.read, spec
        self._attr_translation_key = control.value
        self._attr_unique_id = f"{self.addr}_{control.value}"
        self._attr_options = list(spec.options)

    @property
    def available(self) -> bool:
        return super().available and self._control in self.coordinator.resolved.controls

    @property
    def extra_state_attributes(self) -> Mapping[str, object] | None:
        return self._spec.attributes(self._value(self._read.value)) if self._spec.attributes else None

    @property
    def native_value(self) -> str | None:
        """The last reply's status: a poll without one keeps it, as the hardware state has not changed."""
        if self._spec.state:
            return self._spec.state(self._value(self._read.value))
        observed = self.coordinator.device.state.field(self._read.value).observed
        if self._read is Read.WHITE_BALANCE_CALIBRATED:
            return ("calibrated" if observed else "not_calibrated") if isinstance(observed, bool) else None
        return observed if isinstance(observed, str) else CAMERA_UNKNOWN
