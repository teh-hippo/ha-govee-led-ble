"""One-shot configuration actions."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.actions import Action
from .models.status import Read
from .runtime.intents import RemotePairing, RunAction
from .runtime.state import REMOTE_WAITING

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    actions = {action.name: action for model in coordinator.model.variants for action in model.actions if action.button}
    async_add_entities([GoveeAction(coordinator, action) for action in actions.values()])
    if remote := next((model.remote for model in coordinator.model.variants if model.remote), None):
        async_add_entities(
            GoveeRemoteButton(coordinator, pair=pair, enabled_default=remote.enabled_default) for pair in (True, False)
        )


class GoveeAction(GoveeEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, action: Action) -> None:
        super().__init__(coordinator)
        self._action = action.name
        self._attr_translation_key = action.name
        self._attr_unique_id = f"{self.addr}_{action.name}"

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


class GoveeRemoteButton(GoveeEntity, ButtonEntity):
    """Pair the lamp's own remote while none is paired, or forget the paired one."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, *, pair: bool, enabled_default: bool) -> None:
        super().__init__(coordinator)
        self._pair = pair
        self._attr_translation_key = "pair_remote" if pair else "unpair_remote"
        self._attr_unique_id = f"{self.addr}_{self._attr_translation_key}"
        self._attr_entity_registry_enabled_default = enabled_default

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.coordinator.resolved.remote is not None
            and self._value(Read.REMOTE_PAIRING) is (not self._pair)
            and self._value(REMOTE_WAITING) is not True
        )

    async def async_press(self) -> None:
        await self._submit(RemotePairing(self._pair))
