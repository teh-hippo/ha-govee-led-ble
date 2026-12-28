"""One-shot configuration actions."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.actions import Action
from .runtime.intents import RunAction

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    actions = {action.name: action for model in coordinator.model.variants for action in model.actions if action.button}
    async_add_entities([GoveeAction(coordinator, action) for action in actions.values()])


class GoveeAction(GoveeEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, action: Action) -> None:
        super().__init__(coordinator)
        self._action = action.name
        self._attr_translation_key = action.name
        self._attr_unique_id = f"{self.addr}_{action.name}"
        self._attr_entity_registry_visible_default = action.offered

    @property
    def available(self) -> bool:
        action = self.coordinator.resolved.action(self._action)
        return (
            super().available
            and action is not None
            and (action.while_reported is None or bool(self._value(action.while_reported)))
        )

    async def async_press(self) -> None:
        await self._submit(RunAction(self._action, dict(self.coordinator.chosen)))
