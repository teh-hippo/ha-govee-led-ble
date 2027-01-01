"""Diagnostic enum sensors."""

from collections.abc import Mapping

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.status import Read
from .models.vocab import ControlName, SensorSpec
from .runtime.state import REMOTE_WAITING

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        GoveeDiagnosticSensor(coordinator, control, spec)
        for control, spec in coordinator.model.control_specs(SensorSpec)
    )
    if remote := next((model.remote for model in coordinator.model.variants if model.remote), None):
        async_add_entities([GoveeRemoteSensor(coordinator, enabled_default=remote.enabled_default)])


class GoveeDiagnosticSensor(GoveeEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: GoveeCoordinator, control: ControlName, spec: SensorSpec) -> None:
        super().__init__(coordinator)
        self._control = control
        self._read, self._spec = spec.read, spec
        self._attr_translation_key = control
        self._attr_unique_id = f"{self.addr}_{control}"
        self._attr_entity_registry_enabled_default = spec.enabled_default
        if spec.options:  # a name the lamp reports is free text
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(spec.options)

    @property
    def available(self) -> bool:
        return super().available and self._control in self.coordinator.resolved.controls

    @property
    def extra_state_attributes(self) -> Mapping[str, object] | None:
        return self._spec.attributes(self._value(self._read)) if self._spec.attributes else None

    @property
    def native_value(self) -> str | None:
        """The last reply's status: a poll without one keeps it, as the hardware state has not changed."""
        if self._spec.state:
            return self._spec.state(self._value(self._read), *map(self._value, self._spec.held))
        observed = self.coordinator.device.state.field(self._read).observed
        return observed if isinstance(observed, str) else self._spec.unread


class GoveeRemoteSensor(GoveeEntity, SensorEntity):
    """Whether the lamp has a remote of its own paired, or is waiting for one."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_translation_key = "remote_pairing"

    def __init__(self, coordinator: GoveeCoordinator, *, enabled_default: bool) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self.addr}_remote_pairing"
        self._attr_options = ["not_paired", "waiting", "paired"]
        self._attr_entity_registry_enabled_default = enabled_default

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.resolved.remote is not None

    @property
    def native_value(self) -> str | None:
        if self._value(REMOTE_WAITING) is True:
            return "waiting"
        paired = self._value(Read.REMOTE_PAIRING)
        return None if paired is None else "paired" if paired else "not_paired"
