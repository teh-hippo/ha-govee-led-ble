"""Installation selects and power-on behaviour."""

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeAppearanceControl, GoveeEntity, appearance_controls
from .models.appearance import AppearanceControl
from .models.vocab import ControlName, SelectSpec
from .runtime.intents import SetRegister

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(
                GoveeRegisterSelect(coordinator, control, spec)
                for control, spec in coordinator.model.control_specs(SelectSpec)
            ),
            *(
                GoveeAppearanceSelect(coordinator, name, control, spec)
                for name, control, spec in appearance_controls(coordinator, SelectSpec)
            ),
        ]
    )


class GoveeRegisterSelect(GoveeEntity, SelectEntity):
    """A register shown as a select, on identities that show it."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, control: ControlName, spec: SelectSpec) -> None:
        super().__init__(coordinator)
        self._control = control
        self._register = spec.register
        self._to_option = {wire: name for name, wire in spec.options}
        self._to_wire = dict(spec.options)
        self._attr_translation_key = spec.title
        self._attr_unique_id = f"{self.addr}_{control}"
        self._unlisted = spec.unlisted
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
    def options(self) -> list[str]:
        current = self.current_option
        return [*self._to_wire, *([current] if current and current not in self._to_wire else [])]

    @property
    def current_option(self) -> str | None:
        value = self._value(self._register)
        if not isinstance(value, int):
            return None
        return self._to_option.get(value) or (self._unlisted(value) if self._unlisted else None)

    async def async_select_option(self, option: str) -> None:
        if option in self._to_wire:  # otherwise it is the unlisted value the lamp already has
            await self._submit(SetRegister(self._register, self._to_wire[option]))


class GoveeAppearanceSelect(GoveeAppearanceControl, SelectEntity):
    def __init__(self, coordinator: GoveeCoordinator, name: str, control: AppearanceControl, spec: SelectSpec) -> None:
        super().__init__(coordinator, name, control)
        self._attr_translation_key = spec.title
        self._to_option = {wire: option for option, wire in spec.options}
        self._to_wire = dict(spec.options)
        self._attr_options = [option for option, _ in spec.options]

    @property
    def current_option(self) -> str | None:
        value = self._value(self._name)
        return self._to_option.get(value) if isinstance(value, int) else None

    async def async_select_option(self, option: str) -> None:
        await self._edit(self._to_wire[option])
