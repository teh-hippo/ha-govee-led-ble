"""Diagnostic enum sensors."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.vocab import CONTROL_SPECS, Control, Read, SensorSpec, any_identity
from .runtime.status import CAMERA_UNKNOWN

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    shown = any_identity(coordinator.model).controls  # every identity's entities
    async_add_entities(
        GoveeDiagnosticSensor(coordinator, control, spec)
        for control in Control
        if control in shown and isinstance(spec := CONTROL_SPECS[control], SensorSpec)
    )


class GoveeDiagnosticSensor(GoveeEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, coordinator: GoveeCoordinator, control: Control, spec: SensorSpec) -> None:
        super().__init__(coordinator)
        self._control = control
        self._read = spec.read
        self._attr_translation_key = control.value
        self._attr_unique_id = f"{self.addr}_{control.value}"
        self._attr_options = list(spec.options)

    @property
    def available(self) -> bool:
        return super().available and self._control in self.coordinator.resolved.controls

    @property
    def extra_state_attributes(self) -> dict[str, object] | None:
        if self._read is Read.LOGO and isinstance(value := self._value(self._read.value), tuple):
            return {"rgb_color": value[0], "brightness_pct": value[1]}
        return None

    @property
    def native_value(self) -> str | None:
        """The last reply's status: a poll without one keeps it, as the hardware state has not changed."""
        if self._read is Read.LOGO:
            value = self._value(self._read.value)
            return "custom" if isinstance(value, tuple) else "auto" if value == "auto" else None
        observed = self.coordinator.device.state.field(self._read.value).observed
        if self._read is Read.WHITE_BALANCE_CALIBRATED:
            return ("calibrated" if observed else "not_calibrated") if isinstance(observed, bool) else None
        return observed if isinstance(observed, str) else CAMERA_UNKNOWN
