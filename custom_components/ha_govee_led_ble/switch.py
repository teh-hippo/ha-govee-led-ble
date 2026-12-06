"""Registers shown as switches, such as the gradual register: colours blend between sections. And each part's
enable flag, hidden: the part's light shows it."""

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.vocab import Part, Switch, every_part, outcomes
from .runtime.intents import PartPower, SetRegister

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    shown = frozenset().union(*(model.switches for model in outcomes(coordinator.model)))  # every identity's entities
    async_add_entities(
        [
            *(GoveeSwitch(coordinator, switch) for switch in Switch if switch in shown),
            *(GoveePartSwitch(coordinator, part) for part in every_part(coordinator.model).values()),
        ]
    )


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


class GoveePartSwitch(GoveeEntity, SwitchEntity):
    _attr_entity_registry_visible_default = False

    def __init__(self, coordinator: GoveeCoordinator, part: Part) -> None:
        super().__init__(coordinator)
        self._part = part
        self._attr_translation_key = f"{part.key}_enabled"
        self._attr_unique_id = f"{self.addr}_{part.key}_enabled"

    @property
    def available(self) -> bool:
        return super().available and self._part.key in {part.key for part in self.coordinator.resolved.parts}

    @property
    def is_on(self) -> bool | None:
        value = self._value(("part", self._part.enable))
        return value if isinstance(value, bool) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._submit(PartPower(self._part.key, True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(PartPower(self._part.key, False))
