"""Registers shown as switches, such as the gradual register: colours blend between sections."""

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.vocab import Switch, outcomes
from .runtime.intents import SetRegister

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    shown = frozenset().union(*(model.switches for model in outcomes(coordinator.model)))  # every identity's entities
    async_add_entities(GoveeSwitch(coordinator, switch) for switch in Switch if switch in shown)


class GoveeSwitch(GoveeEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, switch: Switch) -> None:
        super().__init__(coordinator)
        self._switch = switch
        self._attr_translation_key = switch.value
        self._attr_unique_id = f"{self.addr}_{switch.value}"

    @property
    def available(self) -> bool:
        """Only an identity with this switch reads and writes its register."""
        return super().available and self._switch in self.coordinator.resolved.switches

    @property
    def is_on(self) -> bool | None:
        value = self._value(self._switch.register.value)
        return bool(value) if isinstance(value, int) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._submit(SetRegister(self._switch.register, 1))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(SetRegister(self._switch.register, 0))
