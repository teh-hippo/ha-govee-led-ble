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
from .models.vocab import Control, Part, SwitchSpec, outcomes
from .runtime.intents import PartPower, SetLowBlueLight, SetRegister

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    models = outcomes(coordinator.model)
    async_add_entities(
        [
            *(
                GoveeSwitch(coordinator, control, spec)
                for control in Control
                if (
                    spec := next(
                        (
                            candidate
                            for model in models
                            if control in model.controls
                            and isinstance(candidate := model.control_spec(control), SwitchSpec)
                        ),
                        None,
                    )
                )
                is not None
            ),
            *(
                [GoveeLowBlueLightSwitch(coordinator)]
                if any(Control.LOW_BLUE_LIGHT in model.controls for model in models)
                else []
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
        suffix = "power_off_memory" if control is Control.POWER_ON_BEHAVIOUR else control.value
        self._attr_unique_id = f"{self.addr}_{suffix}"

    @property
    def available(self) -> bool:
        """Only an identity with this switch reads and writes its register."""
        model = self.coordinator.resolved
        return (
            super().available
            and self._control in model.controls
            and isinstance(model.control_spec(self._control), SwitchSpec)
        )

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


class GoveeLowBlueLightSwitch(GoveeEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "low_blue_light"

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self.addr}_low_blue_light"

    @property
    def available(self) -> bool:
        return super().available and Control.LOW_BLUE_LIGHT in self.coordinator.resolved.controls

    @property
    def is_on(self) -> bool | None:
        value = self._value("low_blue_light_enabled")
        return value if isinstance(value, bool) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._submit(SetLowBlueLight(True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(SetLowBlueLight(False))
