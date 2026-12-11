"""Installation numbers, such as the light count of a cuttable strip."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.vocab import CONTROL_SPECS, Control, NumberSpec, any_identity, outcomes
from .runtime.intents import SetLightCount

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    shown = any_identity(coordinator.model).controls
    async_add_entities(
        GoveeNumber(coordinator, control, spec)
        for control in Control
        if control in shown and isinstance(spec := CONTROL_SPECS[control], NumberSpec)
    )


class GoveeNumber(GoveeEntity, NumberEntity):
    """A numeric installation control, on identities that show it."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1.0
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = None

    def __init__(self, coordinator: GoveeCoordinator, control: Control, spec: NumberSpec) -> None:
        super().__init__(coordinator)
        self._control = control
        self._read = spec.read
        self._attr_translation_key = control.value
        self._attr_unique_id = f"{self.addr}_{control.value}"
        self._attr_entity_registry_visible_default = spec.visible_default
        self._attr_entity_registry_enabled_default = spec.enabled_default

    @property
    def native_max_value(self) -> float:
        capacity = self.coordinator.resolved.light_capacity
        if capacity is None:
            capacity = max(m.light_capacity for m in outcomes(self.coordinator.model) if m.light_capacity is not None)
        return float(capacity)

    @property
    def available(self) -> bool:
        return super().available and self._control in self.coordinator.resolved.controls

    @property
    def native_value(self) -> float | None:
        value = self._value(self._read.value)
        if isinstance(value, int) and not isinstance(value, bool):
            return float(value)
        count = self.coordinator.device.identity.physical_ic_count
        return float(count) if count is not None else None

    async def async_set_native_value(self, value: float) -> None:
        await self._submit(SetLightCount(round(value)))
