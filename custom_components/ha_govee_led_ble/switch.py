"""Registers shown as switches, such as the gradual register: colours blend between sections. And each part's
enable flag, hidden: the part's light shows it."""

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData, RestoredExtraData, RestoreEntity

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import (
    GoveeActionOption,
    GoveeAppearanceControl,
    GoveeEntity,
    action_options,
    appearance_controls,
)
from .models.product import Part
from .models.vocab import ControlName, LevelSwitchSpec, SwitchSpec
from .runtime.intents import PartPower, SetOwn, SetRegister

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(GoveeSwitch(coordinator, control, spec) for control, spec in coordinator.model.control_specs(SwitchSpec)),
            *(
                GoveeLevelSwitch(coordinator, control, spec)
                for control, spec in coordinator.model.control_specs(LevelSwitchSpec)
            ),
            *(GoveePartSwitch(coordinator, part) for part in coordinator.parts),
            *(
                GoveeAppearanceSwitch(coordinator, name, control)
                for name, control, _ in appearance_controls(coordinator, SwitchSpec)
            ),
            *(GoveeOptionSwitch(coordinator, option) for option in action_options(coordinator, switches=True)),
        ]
    )


class GoveeSwitch(GoveeEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, control: ControlName, spec: SwitchSpec) -> None:
        super().__init__(coordinator)
        self._control = control
        self._register = spec.register
        self._attr_translation_key = control
        self._attr_entity_registry_visible_default = spec.visible_default
        self._attr_unique_id = f"{self.addr}_{spec.registered_as or control}"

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
        value = self._value(self._register)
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
        self._attr_translation_key = f"{part.title}_enabled"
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


class GoveeLevelSwitch(GoveeEntity, SwitchEntity):
    """The switch of a setting that also has a level."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, control: ControlName, spec: LevelSwitchSpec) -> None:
        super().__init__(coordinator)
        self._control, self._spec = control, spec
        self._attr_translation_key = control
        self._attr_unique_id = f"{self.addr}_{control}"

    @property
    def available(self) -> bool:
        return super().available and self._control in self.coordinator.resolved.controls

    @property
    def is_on(self) -> bool | None:
        value = self._value(self._spec.enabled_field)
        return value if isinstance(value, bool) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._submit(SetOwn(self._control, {"enabled": True}))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(SetOwn(self._control, {"enabled": False}))


class GoveeAppearanceSwitch(GoveeAppearanceControl, SwitchEntity):
    @property
    def is_on(self) -> bool | None:
        value = self._value(self._name)
        return value if isinstance(value, bool) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._edit(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._edit(0)


class GoveeOptionSwitch(GoveeActionOption, RestoreEntity, SwitchEntity):
    @property
    def extra_restore_state_data(self) -> ExtraStoredData:
        return RestoredExtraData({"value": self._chosen})  # the state itself reads unavailable without the lamp

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        extra = await self.async_get_last_extra_data()
        if extra is not None and type(value := extra.as_dict().get("value")) is int:
            self.coordinator.chosen[self._option.name] = value

    @property
    def is_on(self) -> bool:
        return bool(self._chosen)

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._keep(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._keep(0)
