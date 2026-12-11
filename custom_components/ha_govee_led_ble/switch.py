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
from .models.vocab import CONTROL_SPECS, Control, Part, SwitchSpec, any_identity
from .runtime.intents import PartPower, SetRegister

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    shown = any_identity(coordinator.model).controls  # every identity's entities
    async_add_entities(
        [
            *(
                GoveeSwitch(coordinator, control, spec)
                for control in Control
                if control in shown and isinstance(spec := CONTROL_SPECS[control], SwitchSpec)
            ),
            *(GoveePartSwitch(coordinator, part) for part in coordinator.parts),
        ]
    )


class GoveeSwitch(GoveeEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, control: Control, spec: SwitchSpec) -> None:
        super().__init__(coordinator)
        self._control = control
        self._register = spec.register
        self._attr_translation_key = control.value
        self._attr_unique_id = f"{self.addr}_{control.value}"

    @property
    def available(self) -> bool:
        """Only an identity with this switch reads and writes its register."""
        return super().available and self._control in self.coordinator.resolved.controls

    @property
    def is_on(self) -> bool | None:
        value = self._value(self._register.value)
        return bool(value) if isinstance(value, int) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._submit(SetRegister(self._register, 1))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(SetRegister(self._register, 0))


class GoveePartSwitch(GoveeEntity, SwitchEntity):
    _attr_entity_registry_visible_default = False

    def __init__(self, coordinator: GoveeCoordinator, part: Part) -> None:
        super().__init__(coordinator)
        self._part = part
        self._attr_translation_key = f"{part.key}_enabled"
        self._attr_unique_id = f"{self.addr}_{part.key}_enabled"

    @property
    def available(self) -> bool:
        return super().available and self._part in self.coordinator.resolved.parts

    @property
    def is_on(self) -> bool | None:
        value = self._value(("part", self._part.enable))
        return value if isinstance(value, bool) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._submit(PartPower(self._part.key, True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(PartPower(self._part.key, False))
