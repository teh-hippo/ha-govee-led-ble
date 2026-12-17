"""Installation selects and power-on behaviour."""

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.vocab import Control, SelectSpec, outcomes
from .runtime.intents import SetRegister

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    models = outcomes(coordinator.model)
    async_add_entities(
        GoveeRegisterSelect(coordinator, control, spec)
        for control in Control
        if (
            spec := next(
                (
                    candidate
                    for model in models
                    if control in model.controls and isinstance(candidate := model.control_spec(control), SelectSpec)
                ),
                None,
            )
        )
        is not None
    )


class GoveeRegisterSelect(GoveeEntity, SelectEntity):
    """A register shown as a select, on identities that show it."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, control: Control, spec: SelectSpec) -> None:
        super().__init__(coordinator)
        self._control = control
        self._register = spec.register
        self._to_option = {wire: name for name, wire in spec.options}
        self._to_wire = dict(spec.options)
        self._attr_translation_key = control.value
        self._attr_unique_id = f"{self.addr}_{control.value}"
        self._attr_options = [name for name, _ in spec.options]
        self._attr_entity_registry_visible_default = spec.visible_default
        self._attr_entity_registry_enabled_default = spec.enabled_default

    @property
    def available(self) -> bool:
        model = self.coordinator.resolved
        return (
            super().available
            and self._control in model.controls
            and isinstance(model.control_spec(self._control), SelectSpec)
        )

    @property
    def current_option(self) -> str | None:
        value = self._value(self._register.value)
        return self._to_option.get(value) if isinstance(value, int) else None

    async def async_select_option(self, option: str) -> None:
        await self._submit(SetRegister(self._register, self._to_wire[option]))
